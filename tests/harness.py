"""
harness.py - the machinery behind tests/run: build the test binaries, run
each case under the emulator, read what it printed, compare it with the
references in tests/golden/, and collect the metrics.

The cases themselves are in cases.py; read tests/README.md first.
"""
import dataclasses
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import png
import wadpatch

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
ENGINE = ROOT / "build/doomgeneric/doomgeneric"
WORK = ROOT / "build/test"
OUT = WORK / "out"
WADS = WORK / "wads"
GOLDEN = TESTS / "golden"
FRAMES = GOLDEN / "frames"
IMAGE = "pager-test"

# The shareware IWAD, version 1.9. Every reference was made with this file.
IWAD = ROOT / "doom1.wad"
IWAD_SHA256 = "1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771"

# Other IWADs, if they happen to be there (wads/ is not in the repository).
# Cases that need one are skipped without it.
EXTRA_WADS = {
    "doom": ROOT / "wads/doom.wad",
    "doom2": ROOT / "wads/doom2.wad",
    "tnt": ROOT / "wads/tnt.wad",
    "plutonia": ROOT / "wads/plutonia.wad",
    # (for sndlab, which only looks lumps up: the music of a PWAD)
    "sigil": ROOT / "wads/sigil.wad",
    "sigil2": ROOT / "wads/sigil2.wad",
}

# name -> (binary in build/test/bin, make arguments, what it is)
BUILDS = {
    "hl": ("doom-hl", ["HEADLESS=1"], "test backend, 480x222 (the default build)"),
    "lo": ("doom-lo", ["HEADLESS=1", "HIRES=0"], "test backend, 320x200 stretched"),
    "dev": ("doom-dev", [], "the device build: has to compile and link; its size is tracked"),
    # not for the Pager: the same source built for this machine with the
    # address sanitizer, every zone block a malloc of its own (--asan)
    # (-fsanitize-recover: report and go on, so that one run lists everything)
    "asan": ("doom-asan", ["HEADLESS=1", "HOST=1", "SANITIZE=address",
                           "EXTRA_CFLAGS=-fsanitize-recover=address"],
             "test backend, for this host, under the address sanitizer"),
}
NATIVE = {"asan"}

# The builds that get the profile of tools/pgo-profile.sh, as ./build.sh
# build does: the device binary and its twin with the test backend, so that
# what is tested is the code that ships. (lo is another configuration and
# would want a profile of its own; the sanitizer build is not for speed.)
# PGO=0 in the environment builds them without.
PGO_BUILDS = {"hl", "dev"}
PGO_SCRIPT = ROOT / "tools/pgo-profile.sh"
# functions the profile is known not to fit, per build (see the script)
PGO_MISFITS = {"hl": [], "dev": ["W_CacheLumpNum"]}


def pgo():
    return os.environ.get("PGO", "1") != "0"

# build name -> a binary to run in its place (tests/run --binary hl=PATH)
OVERRIDE = {}


def binary(build):
    return Path(OVERRIDE.get(build) or WORK / "bin" / BUILDS[build][0])

# What the sanitizer is known to report and why it is left alone: (kind,
# function) -> reason. Anything else it reports fails the case.
KNOWN_FINDINGS = {
    # The original game keeps plain pointers to other things and does not
    # clear them when the thing is removed. With the zone allocator the old
    # block is still readable, and the game goes on as it always has.
    ("heap-use-after-free", "P_ZMovement"):
        "vanilla: a floating monster steers by a target that has been removed",
    ("heap-use-after-free", "P_DeathThink"):
        "vanilla: a dead player turns to face an attacker that has been removed",
}

# Rough conversion of the emulator's counts into time on the Pager, for the
# "about N ms" column only. A model, not a measurement: see tests/README.md.
CPU_HZ = 580e6
CYCLES_PER_INSN = 1.25
CYCLES_PER_MISS = 60


# --------------------------------------------------------------------------
# Cases and what a run of one leaves behind
# --------------------------------------------------------------------------

@dataclasses.dataclass
class Case:
    name: str
    group: str
    args: str = ""              # the game's options; {out} is the run's folder
    doc: str = ""
    build: str = "hl"
    wad: str = "doom1"          # doom1, a recipe in cases.WAD_RECIPES, or an EXTRA_WADS name
    end: str = "frames"         # how the run has to end: frames, demo or quit
    tics: int = 0               # for end="frames": stop at this game tic
    hash: int = 35              # print checksums every N tics; 0 = none
    keyframes: tuple = ()       # game tics whose frame is kept as a reference picture
    shots: tuple = ()           # the same by frame number (screen wipes)
    stats: bool = True
    perf: str = ""              # "insn": count instructions; "cache": and model the caches
    env: dict = dataclasses.field(default_factory=dict)     # {out} as in args
    setup: object = None        # called with the run's folder before the run
    check: object = None        # called with the Run; returns a list of complaints
    same_sim: str = ""          # the game must go exactly as in this other case
    same_pix: str = ""          # ... and look exactly like it
    same_sound: str = ""        # sndlab: the file must be the one this other case wrote
    sound: bool = False         # the game's sound code runs (the case gives it -sndtrace)
    slow: bool = False          # only with --full, or when asked for by name
    timeout: int = 300
    program: str = "doom"       # or "sndlab", or "script": args is a bash command line, run here
    golden: bool = True         # has references of its own (the --asan twins have not)
    twin: bool = False          # sndlab: with --asan, also on the sanitizer build
    needs: tuple = ()           # other files, from the repository's top; skipped without them


@dataclasses.dataclass
class Run:
    case: Case
    dir: Path
    rc: int = 0
    wall: float = 0.0
    out: str = ""
    err: str = ""
    ending: str = ""            # frames, demo, quit, error, crash, timeout
    error: str = ""
    end_tic: int = 0
    frames: int = 0
    hashes: list = dataclasses.field(default_factory=list)      # "tic sim pix"
    stats: dict = dataclasses.field(default_factory=dict)
    levels: list = dataclasses.field(default_factory=list)
    finales: list = dataclasses.field(default_factory=list)
    about: list = dataclasses.field(default_factory=list)       # what each level was given
    tallies: list = dataclasses.field(default_factory=list)     # each tally: par time, next map
    sectors: dict = dataclasses.field(default_factory=dict)     # -sector N: its heights at the end
    things: dict = dataclasses.field(default_factory=dict)      # -thing N: the hit points it is given
    flags: dict = dataclasses.field(default_factory=dict)       # -thing N: its flags
    states: dict = dataclasses.field(default_factory=dict)      # -state N: whether it has an action
    player: dict = dataclasses.field(default_factory=dict)      # -thing N: what the player had at the end
    trace: list = dataclasses.field(default_factory=list)       # (frame, tic, ms, angle, x, y, z)
    pictures: dict = dataclasses.field(default_factory=dict)    # key -> ppm path
    metrics: dict = dataclasses.field(default_factory=dict)
    findings: list = dataclasses.field(default_factory=list)    # (kind, function, file:line)
    skipped: str = ""

    def at(self, tic):
        """The last traced frame at or before a tic: (x, y, z) in map units."""
        best = None
        for t in self.trace:
            if t[1] > tic:
                break
            best = t
        if best is None:
            raise LookupError(f"no frame traced by tic {tic}")
        return best[4] / 65536.0, best[5] / 65536.0, best[6] / 65536.0


# --------------------------------------------------------------------------
# Building
# --------------------------------------------------------------------------

def sh(cmd, **kw):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, **kw)


def podman(argv, cwd=ROOT, **kw):
    cmd = ["podman", "run", "--rm", "--init", "--ulimit", "core=0",
           "-v", f"{ROOT}:{ROOT}:z", "-w", str(cwd), IMAGE] + [str(a) for a in argv]
    return subprocess.run(cmd, **kw)


def preflight():
    """What has to be there before anything can run; returns complaints."""
    bad = []
    if subprocess.run(["podman", "image", "exists", IMAGE]).returncode != 0:
        bad.append(f"the podman image '{IMAGE}' is missing: run tests/setup.sh")
    if not IWAD.exists():
        bad.append(f"{IWAD} is missing (the shareware IWAD, version 1.9)")
    elif hashlib.sha256(IWAD.read_bytes()).hexdigest() != IWAD_SHA256:
        bad.append(f"{IWAD} is not the shareware IWAD version 1.9 the references were made with")
    if not (ENGINE / "Makefile.mipsel").exists():
        bad.append(f"no engine source in {ENGINE}")
    return bad


def build(names):
    """Build the named binaries side by side; returns {name: log path} of failures."""
    (WORK / "bin").mkdir(parents=True, exist_ok=True)
    (WORK / "obj").mkdir(exist_ok=True)

    profiled = pgo() and sorted(set(names) & PGO_BUILDS)
    if profiled:
        # made once, ahead of the builds that share it (some minutes when
        # the engine's sources have changed; it says so)
        log = WORK / "build-pgo.log"
        if subprocess.run([str(PGO_SCRIPT)], stdout=subprocess.DEVNULL).returncode != 0:
            log.write_text("tools/pgo-profile.sh failed: what it said is above, and its build's log is "
                           "build/pgo/build.log\n(PGO=0 tests builds without a profile)\n")
            return {"pgo": log}

    def one(name):
        binary, flags, _ = BUILDS[name]
        log = WORK / f"build-{name}.log"
        objdir = WORK / "obj" / name
        where = [f"OBJDIR={objdir}", f"OUTPUT={WORK}/bin/{binary}"]
        with open(log, "w") as f:
            if name in NATIVE:      # this machine's own compiler, from the test image
                rc = podman(["make", "-f", "Makefile.mipsel", "-j8", *where, *flags],
                            cwd=ENGINE, stdout=f, stderr=subprocess.STDOUT).returncode
                return name, rc, log
            if profiled and name in PGO_BUILDS:
                use = subprocess.run([str(PGO_SCRIPT), "--into", str(objdir)], stdout=subprocess.PIPE,
                                     stderr=f, text=True)
                if use.returncode != 0:
                    return name, use.returncode, log
                flags = [*flags, "EXTRA_CFLAGS=" + use.stdout.strip()]
            elif name in PGO_BUILDS:
                (objdir / ".pgo").unlink(missing_ok=True)
            rc = subprocess.run([str(ROOT / "tools/pager-make"), *where, *flags],
                                stdout=f, stderr=subprocess.STDOUT).returncode
            if rc == 0 and profiled and name in PGO_BUILDS:
                f.flush()
                rc = subprocess.run([str(PGO_SCRIPT), "--check", str(log), *PGO_MISFITS[name]],
                                    stdout=f, stderr=subprocess.STDOUT).returncode
        return name, rc, log

    failed = {}
    with ThreadPoolExecutor(len(names) or 1) as pool:
        for name, rc, log in pool.map(one, names):
            if rc != 0 or not (WORK / "bin" / BUILDS[name][0]).exists():
                failed[name] = log
    return failed


def build_plugin():
    src, so = TESTS / "emu/insncount.c", WORK / "insncount.so"
    if so.exists() and so.stat().st_mtime >= src.stat().st_mtime:
        return None
    r = podman(["gcc", "-O2", "-Wall", "-Wextra", "-shared", "-fPIC", "-o", so, src],
               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return r.stdout if r.returncode != 0 else None


def sndlab(build):
    return ROOT / "build/sndlab" / ("sndlab-asan" if build in NATIVE else "sndlab")


def build_sndlab(build="hl"):
    r = sh([str(ROOT / "tools/build-sndlab.sh"), "asan" if build in NATIVE else "pager"])
    return r.stdout if r.returncode != 0 else None


def warnings_in(log, files):
    """Compiler warnings a build log holds for the named source files."""
    found = []
    pattern = re.compile(r"^(%s):\d+:\d+: warning: " % "|".join(map(re.escape, files)))
    for line in Path(log).read_text(errors="replace").splitlines():
        if pattern.match(line):
            found.append(line)
    return found


def elf_sizes(path):
    """A static MIPS executable -> bytes loaded from the file, and zeroed memory."""
    data = Path(path).read_bytes()
    if data[:5] != b"\x7fELF\x01":
        raise ValueError(f"{path}: not a 32-bit ELF file")
    phoff, = struct.unpack_from("<I", data, 28)
    phentsize, phnum = struct.unpack_from("<HH", data, 42)
    loaded = zeroed = 0
    for i in range(phnum):
        kind, _, _, _, filesz, memsz = struct.unpack_from("<IIIIII", data, phoff + i * phentsize)
        if kind == 1:                       # PT_LOAD
            loaded += filesz
            zeroed += memsz - filesz
    return {"file": len(data), "loaded": loaded, "zeroed": zeroed}


# --------------------------------------------------------------------------
# Running
# --------------------------------------------------------------------------

def wad_path(case, recipes):
    if case.wad == "doom1":
        return IWAD
    if case.wad in EXTRA_WADS:
        return EXTRA_WADS[case.wad]
    return WADS / f"{case.wad}.wad"


def make_wads(cases, recipes):
    WADS.mkdir(parents=True, exist_ok=True)
    for name in sorted({c.wad for c in cases if c.wad in recipes}):
        wad = wadpatch.Wad(IWAD)
        recipes[name](wad)
        wad.save(WADS / f"{name}.wad")


def command(case, out, recipes):
    fmt = {"out": str(out), "root": str(ROOT)}
    argv = ["timeout", "-s", "KILL", str(case.timeout)]
    if case.build in NATIVE and case.program == "sndlab":
        # (the sound code gives back what it takes: leaks count here)
        argv += ["env", "ASAN_OPTIONS=detect_leaks=1:halt_on_error=0",
                 "UBSAN_OPTIONS=print_summary=1:halt_on_error=0"]
    elif case.build in NATIVE:
        # (leaks: the game never frees what it holds when it exits)
        argv += ["env", "ASAN_OPTIONS=detect_leaks=0:halt_on_error=0"]
        argv += [f"{k}={v.format(**fmt)}" for k, v in case.env.items()]
    else:
        argv += ["qemu-mipsel", "-cpu", "24KEc"]
        for k, v in case.env.items():
            argv += ["-E", f"{k}={v.format(**fmt)}"]
    if case.perf:
        argv += ["-plugin", f"{WORK}/insncount.so,out={out}/insn.txt"
                 + (",cache=1" if case.perf == "cache" else "")]
    args = shlex.split(case.args.format(**fmt))
    if case.program == "sndlab":
        return argv + [str(sndlab(case.build)), "-wad", str(wad_path(case, recipes)),
                       "-wav", f"{out}/out.wav"] + args
    argv += [str(binary(case.build)), "-iwad", str(wad_path(case, recipes))]
    argv += args
    # (the game takes the first of each option it finds: the case's own win)
    if not case.sound:
        argv += ["-nosound"]
    argv += ["-frames", str(case.tics if case.end == "frames" else 0)]
    if case.hash:
        argv += ["-hash", str(case.hash)]
    if case.stats:
        argv += ["-stats"]
    if case.perf:
        argv += ["-marks"]
    if case.keyframes:
        argv += ["-dump", ",".join(map(str, case.keyframes))]
    if case.shots:
        argv += ["-dumpframes", ",".join(map(str, case.shots))]
    return argv


def played_before(args, tics, then=None):
    """
    A setup: a game played and left in the run's folder before the case's own
    run, which finds what it saved. then(out) looks at it or adds to it.
    """
    def setup(out):
        first = Case("before", "play", args, tics=tics, hash=0, stats=False)
        with open(out / "before.txt", "wb") as log:
            rc = podman(command(first, out, {}), cwd=out, stdout=log, stderr=log,
                        stdin=subprocess.DEVNULL).returncode
        if rc:
            raise RuntimeError(f"the game played first ended with {rc}: {out}/before.txt")
        if then:
            then(out)
    return setup


def run_case(case, recipes):
    out = OUT / case.name
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    run = Run(case, out)
    if case.wad in EXTRA_WADS and not EXTRA_WADS[case.wad].exists():
        run.skipped = f"no {EXTRA_WADS[case.wad].relative_to(ROOT)}"
        return run
    for need in case.needs:
        if not (ROOT / need).exists():
            run.skipped = f"no {need}"
            return run
    if case.setup:
        case.setup(out)
    if case.program == "script":
        return run_script(run)
    argv = command(case, out, recipes)
    (out / "command.txt").write_text(" ".join(shlex.quote(a) for a in argv) + "\n")
    started = time.time()
    with open(out / "out.txt", "wb") as o, open(out / "err.txt", "wb") as e:
        run.rc = podman(argv, cwd=out, stdout=o, stderr=e, stdin=subprocess.DEVNULL).returncode
    run.wall = time.time() - started
    run.out = (out / "out.txt").read_text(errors="replace")
    run.err = (out / "err.txt").read_text(errors="replace")
    if case.program == "sndlab":
        read_sndlab(run)
    else:
        read_game(run)
    if case.perf:
        read_counts(run)
    return run


def run_script(run):
    """
    A shell script of the repository, run on this machine with nothing in
    its PATH but the system's tools and what the case's setup put in the
    run's bin folder. What it did is in the files it leaves: the case's
    check reads them.
    """
    case, out = run.case, run.dir
    fmt = {"out": str(out), "root": str(ROOT)}
    env = {"PATH": f"{out}/bin:/usr/bin:/bin", "HOME": str(out), "TMPDIR": str(out)}
    env.update({k: v.format(**fmt) for k, v in case.env.items()})
    argv = ["timeout", "-s", "KILL", str(case.timeout), "bash"] + shlex.split(case.args.format(**fmt))
    (out / "command.txt").write_text(" ".join(shlex.quote(a) for a in argv) + "\n")
    started = time.time()
    with open(out / "out.txt", "wb") as o, open(out / "err.txt", "wb") as e:
        run.rc = subprocess.run(argv, cwd=out, env=env, stdout=o, stderr=e,
                                stdin=subprocess.DEVNULL).returncode
    run.wall = time.time() - started
    run.out = (out / "out.txt").read_text(errors="replace")
    run.err = (out / "err.txt").read_text(errors="replace")
    run.ending = "timeout" if run.rc == 137 else "quit"
    return run


def read_game(run):
    case = run.case
    for line in run.out.splitlines():
        f = line.split()
        if not f:
            continue
        if f[0] == "hash" and len(f) == 4:
            run.hashes.append(" ".join(f[1:]))
        elif f[0] == "stat" and len(f) >= 3:
            if f[1] == "frames":            # stat frames N tics N same_tic N skipped_tics N
                for k, v in zip(f[1::2], f[2::2]):
                    run.stats[k] = int(v)
            else:                           # stat NAME VALUE at TIC [of LIMIT]
                run.stats[f[1]] = int(f[2])
                if "of" in f:
                    run.stats[f[1] + "_limit"] = int(f[f.index("of") + 1])
        elif f[0] == "level" and len(f) == 7:   # level E M tic T zone_free N
            run.levels.append({"episode": int(f[1]), "map": int(f[2]),
                               "tic": int(f[4]), "zone_free": int(f[6])})
        elif f[0] == "finale" and len(f) == 7:  # finale E M tic T stage S
            run.finales.append({"episode": int(f[1]), "map": int(f[2]),
                                "tic": int(f[4]), "stage": int(f[6])})
        elif f[0] == "about" and len(f) >= 8:   # about E M sky S music L title ...
            run.about.append({"episode": int(f[1]), "map": int(f[2]), "sky": f[4],
                              "music": f[6], "title": " ".join(f[8:])})
        elif f[0] == "tally" and len(f) == 10:  # tally E M tic T par P next E M
            run.tallies.append({"episode": int(f[1]), "map": int(f[2]), "tic": int(f[4]),
                                "par": int(f[6]), "next": (int(f[8]), int(f[9]))})
        elif f[0] == "sector" and len(f) == 6:  # sector N floor F ceiling C
            run.sectors[int(f[1])] = {"floor": int(f[3]), "ceiling": int(f[5])}
        elif f[0] == "thing" and len(f) == 6:   # thing N health H flags F
            run.things[int(f[1])] = int(f[3])
            run.flags[int(f[1])] = int(f[5], 16)
        elif f[0] == "state" and len(f) == 4:   # state N action A
            run.states[int(f[1])] = bool(int(f[3]))
        elif f[0] == "player" and len(f) == 5:  # player health H bullets B
            run.player = {"health": int(f[2]), "bullets": int(f[4])}
        elif f[0] == "trace" and len(f) == 8:
            run.trace.append(tuple(int(v) for v in f[1:]))
    m = re.search(r"headless: end at tic (\d+) after (\d+) frames", run.out)
    if m:
        run.end_tic, run.frames = int(m.group(1)), int(m.group(2))
    timed = re.search(r"timed (\d+) gametics", run.err)
    read_findings(run)
    if run.rc == 137:
        run.ending, run.error = "timeout", f"still running after {case.timeout} s"
    elif "headless: done at tic" in run.out:
        run.ending = "frames"
    elif timed and m:
        run.ending = "demo"
    elif m and run.rc == 0:
        run.ending = "quit"
    elif m:
        run.ending, run.error = "error", last_words(run.err)
    else:
        run.ending, run.error = "crash", last_words(run.err) or f"exit status {run.rc}"
    for tic in case.keyframes:
        run.pictures[f"{tic:05d}"] = run.dir / f"frame_{tic:05d}.ppm"
    for n in case.shots:
        run.pictures[f"shot{n:05d}"] = run.dir / f"shot_{n:05d}.ppm"


def last_words(err):
    """What the game said as it went down: the tail of its error output."""
    lines = [l.strip() for l in err.splitlines() if l.strip()]
    for l in reversed(lines):
        if "qemu:" in l or "Error" in l or "error" in l:
            return l[-300:]
    return lines[-1][-300:] if lines else ""


def read_findings(run):
    # SUMMARY: AddressSanitizer: heap-use-after-free /path/p_user.c:195 in P_DeathThink
    for kind, rest in re.findall(r"^SUMMARY: \w+Sanitizer: (\S+) (.*)$", run.err, re.M):
        where, _, function = rest.rpartition(" in ")
        finding = (kind, function or rest, where.replace(str(ENGINE) + "/", ""))
        if finding not in run.findings:
            run.findings.append(finding)


def read_sndlab(run):
    wav = run.dir / "out.wav"
    read_findings(run)
    if run.rc == 137:
        run.ending, run.error = "timeout", f"still running after {run.case.timeout} s"
    elif run.rc != 0 or not wav.exists():
        run.ending = "crash" if run.rc > 128 else "error"
        run.error = last_words(run.err + "\n" + run.out) or f"exit status {run.rc}"
    else:
        run.ending = "quit"
        data = wav.read_bytes()
        rate, = struct.unpack_from("<I", data, 24)
        channels, = struct.unpack_from("<H", data, 22)
        bits, = struct.unpack_from("<H", data, 34)
        run.stats["seconds"] = round((len(data) - 44) / (rate * channels * bits // 8), 3)
        run.hashes = [hashlib.sha256(data).hexdigest()]


def read_counts(run):
    """Turn the plugin's markers into per-frame costs."""
    path = run.dir / "insn.txt"
    if not path.exists():
        return
    marks, total = [], None
    for line in path.read_text().splitlines():
        f = line.split()
        if f[0] == "m":
            marks.append([int(v) for v in f[1:]])
        elif f[0] == "total":
            total = [int(v) for v in f[1:]]
    if total is None:
        return
    m = run.metrics
    cached = len(total) == 3
    if run.case.program == "sndlab":
        seconds = run.stats.get("seconds")
        if seconds:
            m["insn_per_second"] = round(total[0] / seconds)
        return
    starts = [x for x in marks if x[0] == 1]
    ends = [x for x in marks if x[0] == 2]
    if not ends:                            # -nodraw: no frames, only the total
        init = next((x[2] for x in marks if x[0] == 0), 0)
        if run.end_tic:
            m["insn_tic"] = round((total[0] - init) / run.end_tic)
        return
    # A frame's cost runs from the end of the one before to its own end:
    # the tics played, the drawing, the blit. Frames that show a tic already
    # shown are a screen wipe; the first frames carry the loading of a level.
    costs, blits, dmiss, imiss = [], [], [], []
    for i in range(1, len(ends)):
        if ends[i][1] == ends[i - 1][1]:
            continue
        costs.append((ends[i][2] - ends[i - 1][2], ends[i][1]))
        blits.append(ends[i][2] - starts[i][2])
        if cached:
            dmiss.append(ends[i][3] - ends[i - 1][3])
            imiss.append(ends[i][4] - ends[i - 1][4])
    skip = min(3, len(costs) - 1)
    costs, blits, dmiss, imiss = costs[skip:], blits[skip:], dmiss[skip:], imiss[skip:]
    if not costs:
        return
    ordered = sorted(c for c, _ in costs)
    mean = sum(ordered) / len(ordered)
    worst = max(costs)
    m["frames"] = len(costs)
    m["insn_frame"] = round(mean)
    m["insn_frame_p95"] = ordered[int(len(ordered) * 0.95)]
    m["insn_frame_max"] = worst[0]
    m["insn_frame_max_tic"] = worst[1]
    m["insn_blit"] = round(sum(blits) / len(blits))
    m["insn_start"] = ends[0][2]
    if cached:
        m["dmiss_frame"] = round(sum(dmiss) / len(dmiss))
        m["imiss_frame"] = round(sum(imiss) / len(imiss))
        cycles = mean * CYCLES_PER_INSN + (m["dmiss_frame"] + m["imiss_frame"]) * CYCLES_PER_MISS
        m["model_ms"] = round(cycles / CPU_HZ * 1000, 3)


# --------------------------------------------------------------------------
# Judging
# --------------------------------------------------------------------------

def golden_path(name):
    return GOLDEN / f"{name}.json"


def load_golden(name):
    p = golden_path(name)
    return json.loads(p.read_text()) if p.exists() else None


def picture_sha(path):
    w, h, rgb = png.read_ppm(path)
    return hashlib.sha256(b"%d %d " % (w, h) + rgb).hexdigest()


def definition(case):
    """What a reference depends on, apart from the game itself."""
    return f"{case.build} {case.wad} {case.args} end={case.end} tics={case.tics} hash={case.hash}"


def column(hashes, n):
    return [(h.split()[0], h.split()[n]) for h in hashes]


def first_difference(mine, theirs, what):
    """Compare two (tic, checksum) lists; None, or a sentence about the first difference."""
    before = "the start"
    for a, b in zip(mine, theirs):
        if a[0] != b[0]:
            return f"{what}: checkpoints at different tics ({a[0]} against {b[0]}) after {before}"
        if a[1] != b[1]:
            return f"{what} differs: first between {before} and tic {a[0]}"
        before = f"tic {a[0]}"
    if len(mine) != len(theirs):
        return f"{what}: {len(mine)} checkpoints against {len(theirs)} (same up to {before})"
    return None


def judge(run, runs, bless):
    """-> (status, complaints, remarks). Status: PASS, FAIL, NEW, BLESSED, SKIP."""
    case = run.case
    if run.skipped:
        return "SKIP", [], [run.skipped]
    bad, notes = [], []

    # 1. things that have to hold whatever the references say
    if run.ending != case.end:
        how = {"frames": "reached its last tic", "demo": "played the demo to its end",
               "quit": "quit by itself", "error": "stopped with an error",
               "crash": "crashed", "timeout": "was killed"}
        if run.end_tic:
            when = f"at tic {run.end_tic}"
        elif run.hashes:            # it went down without a last word
            when = f"after tic {run.hashes[-1].split()[0]}"
        else:
            when = "before the first checkpoint"
        bad.append(f"{how[run.ending]} {when} instead of having "
                   f"{how[case.end]}" + (f": {run.error}" if run.error else ""))
        bad += [f"sanitizer: {kind} in {function}, {where}" for kind, function, where in run.findings]
        return "FAIL", bad, notes
    if case.check:
        try:
            bad += case.check(run) or []
        except (LookupError, ValueError, OSError) as e:
            bad.append(f"check could not be made: {e}")
    for key, path in run.pictures.items():
        if not path.exists():
            bad.append(f"no frame was written for {key}")
    for kind, function, where in run.findings:
        known = KNOWN_FINDINGS.get((kind, function))
        if not known:
            bad.append(f"sanitizer: {kind} in {function}, {where}")
        elif (note := f"sanitizer, known: {kind} in {function} ({known})") not in notes:
            notes.append(note)
    for other, n, what in ((case.same_sim, 1, "the game"), (case.same_pix, 2, "the picture")):
        if not other or not case.hash:
            continue
        ran = runs.get(other)
        if ran and not ran.skipped and ran.ending == ran.case.end:
            theirs = ran.hashes
        else:                       # not run this time, or it did not get to its end
            theirs = (load_golden(other) or {}).get("hash")
        if theirs is None:
            notes.append(f"nothing to compare with: {other} has no run and no reference")
        else:
            d = first_difference(column(run.hashes, n), column(theirs, n),
                                 f"{what} (against {other})")
            if d:
                bad.append(d)
    if case.same_sound:
        ran = runs.get(case.same_sound)
        if ran and not ran.skipped and ran.ending == ran.case.end:
            theirs = ran.hashes
        else:
            theirs = (load_golden(case.same_sound) or {}).get("hash")
        if theirs is None:
            notes.append(f"nothing to compare with: {case.same_sound} has no run and no reference")
        elif theirs != run.hashes:
            bad.append(f"the sound is not the one of {case.same_sound}")
    limits(run, notes)
    if bad:
        return "FAIL", bad, notes

    # 2. the references
    if not case.golden or (case.program == "doom" and not case.hash and not run.pictures):
        return "PASS", [], notes        # a twin or a measurement: no references of its own
    gold = load_golden(case.name)
    now = {"definition": definition(case), "end_tic": run.end_tic,
           "hash": run.hashes, "stats": run.stats,
           "frames": {k: picture_sha(p) for k, p in run.pictures.items()}}
    if bless:
        changed = gold != now
        if changed:
            golden_path(case.name).write_text(json.dumps(now, indent=1) + "\n")
        FRAMES.mkdir(parents=True, exist_ok=True)
        for key, path in run.pictures.items():
            target = FRAMES / f"{case.name}-{key}.png"
            if not target.exists() or gold is None or gold["frames"].get(key) != now["frames"][key]:
                png.write(target, *png.read_ppm(path))
                changed = True
        for stale in FRAMES.glob(f"{case.name}-*.png"):
            if stale.stem[len(case.name) + 1:] not in run.pictures:
                stale.unlink()
        return ("BLESSED" if changed else "PASS"), [], notes
    if gold is None:
        return "NEW", ["no reference yet: look at what it produced, then --bless"], notes
    if gold.get("definition") != now["definition"]:
        return "FAIL", ["the case was changed after its reference was made: --bless it again"], notes
    if case.program == "sndlab":
        if gold["hash"] != now["hash"]:
            bad.append("the sound it renders has changed")
        return ("FAIL" if bad else "PASS"), bad, notes
    if gold["end_tic"] != now["end_tic"]:
        bad.append(f"ended at tic {now['end_tic']}, the reference at {gold['end_tic']}")
    for n, what in ((1, "the game's state"), (2, "the picture")):
        d = first_difference(column(now["hash"], n), column(gold["hash"], n), what)
        if d:
            bad.append(d)
    for key, sha in now["frames"].items():
        if gold["frames"].get(key) == sha:
            continue
        ref = FRAMES / f"{case.name}-{key}.png"
        if key not in gold["frames"] or not ref.exists():
            bad.append(f"frame {key}: no reference picture")
            continue
        w, h, mine = png.read_ppm(run.pictures[key])
        rw, rh, theirs = png.read(ref)
        if (w, h) != (rw, rh):
            bad.append(f"frame {key}: {w}x{h}, the reference is {rw}x{rh}")
            continue
        count, picture = png.diff(theirs, mine)
        png.write(run.dir / f"{key}-actual.png", w, h, mine)
        png.write(run.dir / f"{key}-diff.png", w, h, picture)
        shutil.copy(ref, run.dir / f"{key}-expected.png")
        bad.append(f"frame {key}: {count} of {w * h} pixels differ "
                   f"(see {(run.dir / f'{key}-diff.png').relative_to(ROOT)})")
    for k in sorted(set(now["stats"]) | set(gold.get("stats", {}))):
        a, b = gold.get("stats", {}).get(k), now["stats"].get(k)
        if a != b and not k.endswith("_limit"):
            notes.append(f"{k}: {a} -> {b}")
    return ("FAIL" if bad else "PASS"), bad, notes


def limits(run, notes):
    """Remark on a renderer table that came close to full."""
    s = run.stats
    for name in ("drawsegs", "vissprites", "visplanes"):
        if name in s and name + "_limit" in s and s[name] >= 0.9 * s[name + "_limit"]:
            notes.append(f"{name}: {s[name]} of {s[name + '_limit']} used"
                         + (" (the game stops when none is left)" if name == "visplanes" else ""))
    if "openings_left" in s and s["openings_left"] < 4096:
        notes.append(f"openings: only {s['openings_left']} left")


# --------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------

METRICS = GOLDEN / "metrics.json"
HISTORY = WORK / "history.jsonl"


def load_metrics():
    return json.loads(METRICS.read_text()) if METRICS.exists() else {}


def save_metrics(values):
    METRICS.write_text(json.dumps(dict(sorted(values.items())), indent=1) + "\n")


def revision(repo):
    """'abc1234' or 'abc1234+5e0f' when there are uncommitted changes."""
    head = sh(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"]).stdout.strip()
    diff = subprocess.run(["git", "-C", str(repo), "diff", "HEAD"],
                          stdout=subprocess.PIPE).stdout
    return head + ("+" + hashlib.sha1(diff).hexdigest()[:4] if diff else "")


def select(cases, patterns, full):
    if not patterns:
        return [c for c in cases if full or not c.slow]
    groups = {c.group for c in cases}
    chosen = []
    for c in cases:
        for p in patterns:
            if p in groups:
                # a group's name does not bring its slow cases along
                hit = p == c.group and (full or not c.slow)
            elif any(ch in p for ch in "*?["):
                hit = fnmatch.fnmatch(c.name, p)
            else:
                hit = p in c.name
            if hit:
                chosen.append(c)
                break
    return chosen


def jobs_default():
    return max(2, (os.cpu_count() or 4) - 2)


def asan_twin(case):
    """
    The same case on the sanitizer build, or None where that makes no sense.
    It has no references of its own: the game has to go, and look, exactly
    as on the Pager build - a different processor, compiler and allocator.
    """
    if case.program == "sndlab":
        # The sound code as this machine's compiler makes it must write the
        # very file the Pager's does (twin=False leaves a case out).
        if not case.twin:
            return None
        return dataclasses.replace(case, name=f"asan-{case.name}", group="asan", build="asan",
                                   perf="", golden=False, same_sound=case.name)
    if case.program != "doom" or case.perf or case.build != "hl":
        return None
    return dataclasses.replace(case, name=f"asan-{case.name}", group="asan", build="asan",
                               golden=False, same_sim=case.name, same_pix=case.name)
