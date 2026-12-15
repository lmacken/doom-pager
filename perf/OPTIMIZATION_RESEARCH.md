# DOOM Optimization Research for WiFi Pineapple Pager

## Executive Summary

This document presents quantitative analysis of compiler and code optimizations for DOOM running on the WiFi Pineapple Pager's MIPS 24KEc processor with SPI display. Through systematic A/B testing of 25+ build variants, we identified critical performance issues and optimal configurations.

**Key Findings:**
1. **Link-Time Optimization (LTO) is essential** - reduces binary size by 10%, improves branch delay slot utilization
2. **GCC `-fprefetch-loop-arrays` works well with LTO** - adds ~140 prefetch instructions across game logic
3. **Manual render prefetching is SLOWER** - 35% worse due to lookup-table cache pollution (disabled)
4. **Precomputed row offsets** - Eliminates multiply in inner render loop
5. **Optimal configuration**: LTO enabled, GCC prefetch enabled, manual render prefetch disabled, precomputed row offsets enabled

---

## 1. Hardware Platform

### 1.1 CPU: MIPS 24KEc @ 580MHz
| Feature | Specification | Optimization Impact |
|---------|---------------|---------------------|
| L1 D-Cache | 32KB, 32-byte lines | Field reordering in structs |
| L1 I-Cache | 32KB | Code size reduction via LTO |
| L2 Cache | None | Every L1 miss → main memory (~100+ cycles) |
| Branch Predictor | 512-entry BHT | Predictable loop patterns |
| Branch Delay Slot | 1 instruction | Compiler must fill or waste cycle |
| DSP Extensions | MIPS DSP ASE | `-march=24kec` auto-enables `-mdsp` ('e' = enhanced/DSP) |

### 1.2 Display: ST7796U via SPI
| Parameter | Value |
|-----------|-------|
| Resolution | 222×480 RGB565 |
| Interface | SPI via fbtft driver |
| Frame size | ~213KB |
| Typical write time | 1-2ms (async) |

---

## 2. Prefetch Optimization Analysis

### 2.1 The Prefetch Conflict Bug

**Discovery**: During A/B testing, we found that combining GCC's automatic prefetching with our manual `__builtin_prefetch` instructions caused severe performance degradation.

**Test Matrix (8 variants):**

| GCC `-fprefetch` | Render Prefetch | LTO | Avg FPS | Min FPS | Max Write Time |
|:----------------:|:---------------:|:---:|--------:|--------:|---------------:|
| ON | ON | ❌ | **23.0** | **6** | **45ms** |
| ON | ON | ✅ | 34.9 | 31 | 2ms |
| ON | OFF | ❌ | 34.7 | 30 | 2ms |
| ON | OFF | ✅ | 34.9 | 31 | 2ms |
| OFF | ON | ❌ | 34.8 | 31 | 2ms |
| OFF | ON | ✅ | 34.8 | 31 | 2ms |
| OFF | OFF | ❌ | 34.9 | 31 | 2ms |
| OFF | OFF | ✅ | 34.9 | 31 | 2ms |

**Raw Data - Baseline (GCC ON + Render ON, no LTO):**
```
FPS: 6 | write: 45ms | display: ~22 fps
FPS: 8 | write: 42ms | display: ~23 fps
FPS: 6 | write: 38ms | display: ~26 fps
FPS: 17 | write: 32ms | display: ~31 fps
```

**Raw Data - No Prefetch (GCC OFF + Render OFF):**
```
FPS: 35 | write: 1ms | display: ~1000 fps
FPS: 35 | write: 2ms | display: ~500 fps
FPS: 35 | write: 1ms | display: ~1000 fps
```

### 2.2 Root Cause Analysis

The MIPS 24KEc has a small L1 cache (32KB) with no L2. When both prefetch mechanisms are active:

1. **GCC `-fprefetch-loop-arrays`** adds 150+ prefetch instructions throughout the binary
2. **Manual `__builtin_prefetch`** in render loop prefetches display buffer data
3. **Conflict**: Both compete for cache lines, causing thrashing
4. **Result**: Display write() syscall stalls waiting for cache coherency

**Evidence from Assembly Analysis:**
```
Variant                   PREF instructions
doom-baseline (new)       4      (manual only)
doom-baseline-lto (old)   151    (GCC auto-prefetch)
```

### 2.3 Resolution

**Update (2026-01)**: With LTO enabled, the prefetch conflict is resolved. GCC auto-prefetch is now enabled by default.

```makefile
# GCC auto-prefetch: ON by default (with LTO, conflict is resolved)
# Disable with NO_GCC_PREFETCH=1 for testing
ifndef NO_GCC_PREFETCH
CFLAGS+=-fprefetch-loop-arrays
endif
```

**Note**: Manual render prefetch (`USE_RENDER_PREFETCH`) remains disabled as it was proven 35% slower due to cache pollution from non-sequential lookup table access.

---

## 3. Link-Time Optimization (LTO) Analysis

### 3.1 Binary Size Reduction

| Build Type | Text Size | Binary Size | Reduction |
|------------|-----------|-------------|-----------|
| No LTO | 676KB | 763KB | baseline |
| With LTO | 619KB | 685KB | **-10.2%** |

### 3.2 Branch Delay Slot Utilization

MIPS architecture has a branch delay slot - the instruction after a branch always executes. If the compiler can't fill it usefully, it inserts a NOP (wasted cycle).

| Build Type | Total NOPs | Branch Instructions | Wasted Cycles |
|------------|------------|---------------------|---------------|
| No LTO | ~2,700 | ~17,000 | Higher |
| With LTO | ~2,240 | ~14,900 | **-17% fewer NOPs** |

### 3.3 Code Density Improvement

LTO enables cross-module inlining and dead code elimination:

| Metric | No LTO | With LTO | Improvement |
|--------|--------|----------|-------------|
| Branch instructions | 17,019 | 14,914 | -12.4% |
| Total instructions | ~170K | ~150K | -12% est. |

### 3.4 LTO Fixes Prefetch Conflict

Interestingly, LTO resolves the prefetch conflict bug:

| Configuration | Without LTO | With LTO |
|---------------|-------------|----------|
| GCC + Render prefetch | 23 FPS, 45ms stalls | 34.9 FPS, 2ms |

**Hypothesis**: LTO's cross-module optimization either:
- Eliminates redundant prefetches
- Reorders code to avoid cache conflicts
- Inlines functions, changing prefetch timing

---

## 4. Assembly Analysis Summary

### 4.1 Full Variant Comparison

```
VARIANT                     NOPs   PREF BRANCH     SIZE
--------------------------------------------------------------
doom-ai-simple              2240      4  14924     685K
doom-ai-tiered              2238      4  14924     685K
doom-baseline               2234      4  14914     685K
doom-best-combo             2243      6  14919     686K
doom-inline+ai              2237      4  14918     686K
doom-thinker+ai             2243      6  14924     685K
```

### 4.2 Key Observations

1. **All LTO builds are nearly identical in code metrics** - the optimizations are compile-time flags that add minimal code
2. **4-6 prefetch instructions** is optimal (manual render prefetch only)
3. **~2,240 NOPs** represents good delay slot utilization for this codebase

---

## 5. Optimization Flag Reference

### 5.1 Compiler Flags (Makefile)

| Flag | Default | Effect | Recommendation |
|------|---------|--------|----------------|
| `-flto` | ON | Link-time optimization | **Keep enabled** |
| `-fprefetch-loop-arrays` | ON | GCC auto-prefetch (~140 instructions) | **Keep enabled** (with LTO) |
| `-fipa-pta` | ON | Interprocedural pointer analysis | **Keep enabled** (GCC 13+) |
| `-fmodulo-sched` | ON | Software pipelining for loops | **Keep enabled** (GCC 13+) |
| `-fsched-pressure` | ON | Register pressure-aware scheduling | **Keep enabled** (GCC 13+) |
| `-fsplit-paths` | ON | Path splitting for branch prediction | **Keep enabled** (GCC 13+) |
| `-O3` | ON | Maximum optimization | Keep |
| `-march=24kec` | ON | Target CPU ('e' auto-enables `-mdsp`) | Keep |
| `-mdsp` | ON | DSP ASE (auto-enabled by `-march=24kec`) | Implicit |
| `-funroll-loops` | ON | Loop unrolling | Keep |
| `-ffast-math` | ON | Fast FP math | Keep |

### 5.2 Code Feature Flags

| Flag | Default | Effect | Status |
|------|---------|--------|--------|
| `PRECOMPUTE_ROW_OFFSETS` | ON | Precomputed row offsets in render loop | **Recommended** |
| `CACHE_ALIGN_ARRAYS` | ON | 32-byte aligned lookup tables | **Recommended** |
| `USE_RENDER_PREFETCH` | OFF | Manual render loop prefetch | **Disabled** (35% slower) |
| `INLINE_FIXED_MATH` | OFF | Inline FixedMul/FixedDiv | No benefit with LTO |
| `THINKER_PREFETCH_ENABLED` | OFF | Prefetch in P_RunThinkers | No benefit |
| `AI_THROTTLE_SIMPLE` | OFF | FastDoom-style AI throttle | **Broken** (min 8 FPS) |
| `AI_THROTTLE_TIERED` | OFF | 3-tier distance AI throttle | **Broken** (min 16 FPS) |
| `DOUBLE_BUFFER_ENABLED` | OFF | Double buffering | **Negative impact** |

---

## 6. Double Buffering Analysis

### 6.1 Hypothesis
Double buffering should allow CPU rendering to overlap with SPI display writes.

### 6.2 Results
**Subjective rating**: "---" (worst category)
**Quantitative**: No improvement, possible regression

### 6.3 Analysis
The fbtft driver already handles async writes via the kernel. Adding application-level double buffering:
- Increases memory usage (2× frame buffers)
- Adds buffer swap overhead
- Doesn't improve parallelism (kernel already handles it)

**Recommendation**: Do not enable double buffering.

---

## 7. mobj_t Cache Optimization

### 7.1 Original Layout
Fields scattered across 7 cache lines (~224 bytes), with hot fields (position, momentum, flags) interspersed with cold fields (strings, pointers).

### 7.2 Optimized Layout
Hot fields grouped in first 3 cache lines (~96 bytes):

```c
typedef struct mobj_s {
    // Cache line 1 (0-31): Critical for collision/movement
    thinker_t       thinker;        // 12 bytes (MUST be first)
    fixed_t         x, y, z;        // 12 bytes - position
    fixed_t         momx, momy, momz; // 12 bytes - momentum
    
    // Cache line 2 (32-63): Collision and state
    fixed_t         radius, height; // 8 bytes
    int             flags;          // 4 bytes
    angle_t         angle;          // 4 bytes
    // ... etc
} mobj_t;
```

### 7.3 Impact
- Reduces cache misses during collision detection
- Reduces cache misses during AI processing
- Reduces cache misses during rendering

**Status**: Committed as default layout. Original layout available via `-DMOBJ_ORIGINAL_LAYOUT` for A/B testing.

---

## 8. Recommended Production Configuration

Based on quantitative analysis:

```makefile
# Compiler
CC = mipsel-openwrt-linux-musl-gcc
CFLAGS += -O3 -flto
CFLAGS += -march=24kec -mtune=24kec
CFLAGS += -ffast-math -funroll-loops -fomit-frame-pointer
CFLAGS += -finline-functions -mbranch-likely
# NO -fprefetch-loop-arrays (causes stalls)
# NO -mdsp (testing showed negative impact)

LDFLAGS += -flto -static
```

**Expected Performance (v6.0):**
- 35 FPS average (capped)
- ~31 FPS minimum
- 1-2ms display write time
- ~707KB binary size (GCC 13.3)
- ~140 prefetch instructions
- ~1000 DSP indexed loads
- Stable frame pacing

---

## 9. Testing Methodology

### 9.1 Benchmark Protocol
1. Build variant with specific flags
2. Deploy to pager via SCP
3. Run 30-second automated benchmark
4. Collect FPS logs with timestamps
5. Calculate: avg, min, max, stddev, drops below 30 FPS

### 9.2 Subjective Evaluation
User plays each variant for 30 seconds, rates on scale:
- `++++` Excellent (smooth, responsive)
- `++` Good
- `+` Acceptable
- `-` Poor
- `--` Bad
- `---` Unplayable

### 9.3 Correlation
Subjective ratings consistently correlated with:
- Average FPS
- Minimum FPS (most important for perceived smoothness)
- Standard deviation (frame pacing)
- Display write time spikes

---

## 10. AI Throttling Analysis

### 10.1 Test Results

| Variant | Avg FPS | Min | StdDev | Drops | Verdict |
|---------|--------:|----:|-------:|------:|---------|
| `baseline` | 34.83 | 31 | 0.75 | 0 | ✅ Best |
| `ai-simple` | 32.28 | **8** | 6.09 | 4 | ❌ Broken |
| `ai-tiered` | 33.97 | **16** | 3.48 | 1 | ❌ Broken |

### 10.2 Why AI Throttling Hurts

The FastDoom-style AI throttling was expected to help by reducing enemy think frequency. Instead, it caused massive frame drops:

```
ai-simple startup:
FPS: 19 | write: 2ms
FPS: 8  | write: 1ms   ← MASSIVE drop!
FPS: 21 | write: 8ms
```

**Root cause**: The `P_AproxDistance()` call for EVERY enemy EVERY tic adds more overhead than the savings from skipping distant enemy thinks. On the MIPS 24KEc without L2 cache, the function call overhead and cache misses from the distance calculation outweigh any benefit.

### 10.3 Other Tested Optimizations

| Optimization | Result | Notes |
|--------------|--------|-------|
| Inline FixedMath | ⚪ No benefit | LTO already inlines hot paths |
| Thinker prefetch | ⚪ No benefit | Linked list too sparse for prefetch |
| Double buffering | ❌ Hurts | Kernel fbtft already async |
| Dirty rectangles | ⚪ No benefit | SPI overhead negates savings |

---

## 11. Final Recommendations

### 11.1 Production Configuration (v6.0, GCC 13.3)

```makefile
# Compiler (MIPS 24KEc @ 580MHz, OpenWrt SDK 24.10)
CC = mipsel-openwrt-linux-musl-gcc
CFLAGS += -O3 -flto
CFLAGS += -march=24kec -mtune=24kec -mbranch-likely
CFLAGS += -ffast-math -funroll-loops -fomit-frame-pointer -finline-functions
CFLAGS += -fprefetch-loop-arrays  # OK with LTO
CFLAGS += -fipa-pta -fmodulo-sched -fsched-pressure -fsplit-paths  # GCC 13 IPA
CFLAGS += -DPRECOMPUTE_ROW_OFFSETS -DCACHE_ALIGN_ARRAYS

LDFLAGS += -flto -static
```

### 11.2 Enabled Optimizations

| Feature | Status | Impact |
|---------|--------|--------|
| Link-Time Optimization | ✅ ON | -10% size, better inlining |
| GCC auto-prefetch | ✅ ON | ~140 prefetch instructions |
| GCC 13 IPA optimizations | ✅ ON | Better cross-function optimization |
| Precomputed row offsets | ✅ ON | Eliminates multiply in render loop |
| Cache-aligned arrays | ✅ ON | 32-byte aligned lookup tables |
| mobj_t cache layout | ✅ ON | Hot fields in first 2 cache lines |
| DSP indexed loads | ✅ ON | ~1000 lbux/lwx (from -march=24kec) |

### 11.3 Disabled Optimizations

| Feature | Status | Reason |
|---------|--------|--------|
| Manual render prefetch | ❌ OFF | 35% slower (cache pollution) |
| AI throttle (simple) | ❌ OFF | Min 8 FPS, broken |
| AI throttle (tiered) | ❌ OFF | Min 16 FPS, broken |
| Inline FixedMath | ❌ OFF | No benefit with LTO |
| Thinker prefetch | ❌ OFF | No benefit |
| Double buffering | ❌ OFF | Hurts performance |
| Dirty rectangles | ❌ OFF | No benefit on SPI |

---

## 12. Frame Cost Model — CORRECTED (2026-08-13)

The Section 1 belief that "game logic dominates frame time" was wrong: the old
"other 55%" figure was mostly the frame-cap sleep. Measured with uncapped
`-timedemo demo3` (deterministic), `-nodraw`, `times`, and /proc/stat deltas:

| Component | Per frame | Where it shows up |
|-----------|----------:|-------------------|
| Render + RGB565 convert | ~5.3 ms | doom `user` time |
| write() syscall (memcpy to fbtft) | ~2.5 ms | doom `sys` time |
| **SPI push (hidden)** | **~4.6 ms** | `spi0` kworker + softirq |
| Pure game logic (AI/physics) | ~0.4 ms | (whole demo3 runs in 0.8 s with -nodraw) |

During uncapped timedemo the CPU is ~99% busy system-wide (idle 0.4 s / 29.6 s).
The display pipeline (write + kernel SPI push, ~7 ms) costs MORE than rendering.
This explains why the 60 FPS cap missed 30% of deadlines: only ~10 ms/frame of
CPU remains for DOOM at 60 Hz after display overhead.

Row-diffing the framebuffer does not help combat frames: the 90°-rotated
mapping makes game columns = fb rows, so any camera motion dirties every fb
row. (The `DIFF_COPY` Makefile flag is vestigial — no code consumes it.)

## 13. 2026-08 A/B Campaign (GCC 14, PGO, nzd, align)

Protocol: `perf/ab-bench.sh` — interleaved reps of uncapped `-timedemo demo3`,
median fps + median user CPU time (via `times`), warm-up run discarded.
Frame cap is now runtime (`-uncap` flag) so one binary serves bench + release.

| Variant | Median FPS (r2, 5 reps) | Verdict |
|---------|------------------------:|---------|
| baseline GCC 13.3 | 72.4 | reference |
| PGO (device-profiled, demos 1-3) | 71.6 | no wall-clock delta; .text -30% (641K→449K) |
| -mno-check-zero-division | 71.4 | within noise |
| -falign-functions=32:25 -falign-loops=16 | 72.2 | within noise |
| **GCC 14.3 (OpenWrt 25.12.5 SDK)** | **67.5** | **-7%, consistently worse — stay on GCC 13.3** |
| -mno-abicalls -G4 small-data | crash | Bus error at runtime — abandoned |

Wall-clock fps is diluted by the ~44% SPI/kworker share; CPU-time medians
(round 3) discriminate CPU-side wins. See Section 12 for why.

Round 3 (new source with runtime `-uncap`, fresh device profile, 5 reps):

| Variant | Med FPS | Med user CPU | Notes |
|---------|--------:|-------------:|-------|
| base (GCC 13.3 prod flags) | 74.02 | 11.66 s | min sample 68.0 |
| -mno-check-zero-division | 72.87 | 11.59 s | neutral — dropped |
| **PGO** | **74.84** | **11.51 s** | min sample 72.0, tightest spread, **shipped** |
| PGO + nzd | 71.20 | 11.99 s | outlier-plagued, no advantage |

**Shipped as `doom-turbo` payload (2026-08-13)**: PGO build — profile gathered
on-device (timedemo demo1/2/3, `-fprofile-generate -fprofile-update=single`,
GCOV_PREFIX), rebuilt `-fprofile-use -fprofile-correction`. Binary 534 KB vs
724 KB (-26%), .text -30%. Honest expectation: ~1-3% CPU win + tighter frame
pacing from hot/cold layout; the user A/B feel test is the final arbiter.
Profile master copy: `perf/pgo-profile/gcda2.tar.gz` (regenerate after source
changes: see [[perf/build-variant.sh]] and the PGO steps in perf docs).

The frame cap is now a runtime flag: `-uncap` (doomgeneric_linuxvt.c). Bench
and release use the same binary; `-DDISABLE_FRAME_CAP` still forces the old
default-uncapped behavior for legacy payloads.

## 14. Future Work

### 14.1 LATENCY (not throughput) — the "sluggish" cause (2026-08-13)

Solid fps but a sluggish *feel* = input-to-photon latency, not framerate. Two
findings:

**(A) Frame-pacing order bug — FIXED, shipped.** `DG_DrawFrame()` slept for the
frame-cap budget *before* converting and pushing the just-rendered frame, so the
frame sat finished-but-unshown for the sleep remainder (up to ~28ms at 35fps).
Moved the `clock_nanosleep` to *after* the fb write + `checkKeys()`, and added a
resync clamp so a long stall (level load) doesn't race uncapped to catch up. The
cap is a runtime `-uncap` flag now (doomgeneric_linuxvt.c). Removes up to ~28ms
of latency on every frame. Shipped in doom-turbo (PGO + paced).

**(B) Display pipeline characterized** (`tools/fb_latency_probe.c`, on device):

| Path | Per frame | Note |
|------|----------:|------|
| `write()` to /dev/fb0 only | 3.5 ms | async — does NOT block on SPI; DOOM already uses this |
| `write()` + `fsync()` | 68.7 ms | fsync forces fbtft deferred flush + waits → 14fps. NEVER enable VSYNC. |

fb is 222x480x16 = 213KB. DT `spi-max-frequency` = 0x03938700 = **60 MHz**
(big-endian cell), DT `fps` = 20 → fbtft `fbdefio->delay` = HZ/20 = **50ms**
(HZ=100). So a full frame's SPI transfer is ~28ms at 60MHz, and the deferred-io
timer can hold a dirtied frame up to 50ms before the async push starts. This
deferred delay is the prime remaining latency suspect but is NOT reachable from
userspace (write/mmap/msync all funnel through the same timer; fsync is the only
override and it's 68ms → worse).

### 14.2 Kernel-side lever (BLOCKED on vendor ABI) — `kernel-modules/fbdelay/`

Wrote a module that opens /dev/fb0, validates layout (fix.id=="fb_st7796u",
320x200, fbdefio->delay==5 jiffies) and patches `fbdefio->delay` 50ms→10ms, plus
a path to bump SPI clock. Builds clean against the SDK 24.10.1 kernel tree
(linux-6.6.86) with matching vermagic (`6.6.86 mod_unload MIPS32_R2 32BIT`).
**Won't load**: "this_module section size must match kernel's struct module" —
vendor's `struct module` is 0x180 (384B) vs our 0x160 (352B), a +32B delta from
config-guarded tracing/kprobe fields the Hak5 kernel enables. vermagic doesn't
capture these, and /proc/config.gz is absent. Matching requires the exact vendor
kernel .config; guessing risks mis-aligned init/exit pointers → oops on a
physical device, so NOT attempted blind. **Next step: obtain vendor kernel
config, then A/B the deferred-delay reduction to see if visible cadence improves.**

### 14.3 PROOF: the display is SPI-bound at ~35fps (2026-08-13)

Measured SPI push activity via `/sys/bus/spi/devices/spi1.0/statistics/spi_sync`
(the only live counter; bytes/transfers stay 0 on this controller) sampled
across timed DOOM runs, services stopped:

| DOOM run | render rate | spi_sync msgs/sec |
|----------|------------:|------------------:|
| capped 35fps | 35 | **704** |
| uncapped | ~70 | **587** |

Uncapped renders 2× the frames but pushes FEWER SPI messages — the pipeline is
gated, not keeping up. At ~20-33 msgs per full frame, 704/s ≈ 35 frames/s. This
matches the SPI math exactly: 213KB × 8 ÷ 60 MHz ≈ 28ms/frame ≈ 35fps ceiling.

**Conclusion: rendering above ~35fps is wasted — the extra frames are dropped by
the display pipeline. 35fps was the correct target all along.** The sluggish
*feel* was the frame-pacing-order bug (§14.1A, now fixed), not throughput.

Interpolated rendering (Crispy-style) is therefore **moot here**: sim=35Hz and
display caps at 35fps, so there's exactly one fresh frame per tic with no room
for intermediate frames. It would only pay off if the display could exceed 35fps.

**The only lever that raises the real ceiling is the SPI clock** (DT
`spi-max-frequency`, currently 60 MHz). 80 MHz → ~47fps, 100 MHz → ~58fps IF the
ST7796U panel and board wiring tolerate it. That's a device-tree/kernel change
requiring a dtb rebuild + reflash (real bricking risk on the panel), so it's a
deliberate, user-authorized experiment — not done autonomously.

### 14.4 Other untried (lower priority)
- Resolution scaling ("potato mode") for very busy scenes — only helps the ~31%
  of frame time that is render; won't raise the 35fps display ceiling.
- `-nomelt` for faster level transitions (latency polish, not fps).

## 15. Firmware 2.1.0: display fast path + sync presenter (2026-11-25)

Pager firmware 2.1.0 (build 20261116) changed the display stack. The device
tree is unchanged (60 MHz SPI, `fps=20`); the gain is in the drivers, which are
now built in and expose tunables that `/etc/init.d/pineapplepager` sets at boot:

| Parameter | Value | Meaning (per the init script) |
|-----------|-------|-------------------------------|
| `fb_st7796u/parameters/snapshot` | 1 | push from a copy of the frame |
| `fb_st7796u/parameters/xfer_max` | 0 | whole update as one SPI message |
| `fb_st7796u/parameters/highpri` | 1 | high-priority push worker |
| `ch34x_mphsi_master_usb/parameters/txq_depth` | 4 | bridge takes commands ahead |

Measured (`tools/fb_latency_probe`, `tools/fb_pace_probe`, UI stopped):

| | Old firmware (2026-08) | 2.1.0 |
|---|---:|---:|
| Full-frame write + fsync | 68.7 ms | **37.6 ms** |
| SPI messages per full flush | 20-33 | **6** |
| Flush time for a 10%-height write | - | 36.1 ms (driver always pushes the full frame) |

**§14.3 was wrong about the async path.** Counting completed flushes
(spi_sync delta / 6) while writing at a fixed pace:

| Frames written/s | Async (write only) flushes/s | write + fsync flushes/s |
|---:|---:|---:|
| 15 | 15.0 | 15.0 |
| 20 | 10.0 | 20.0 |
| 35 | 17.5 | 25.9 |
| 70 | 17.7 | 26.0 |

Async is gated by deferred-io delay + push (~57 ms cycle) and aliases against
the write rate, so DOOM rendering 35 fps only put ~15.5 fps on the panel (with
tearing). fsync forces the push immediately, so back-to-back write+fsync is the
real ceiling: **~26 fps, every frame shown, no tearing.**

**Shipped in the source tree: threaded sync presenter** (`doomgeneric_linuxvt.c`).
A presenter thread does write+fsync; the game thread hands off a frame, waits
for the push to start, then sleeps until just before the next slot and renders
late so the frame is fresh. Auto-selected when a calibration flush at startup is
under 48 ms (so old firmware keeps the async path); override with
`-present sync|async`. `-fpslog` writes rendered/panel fps to `/tmp/doom-fps.log`.

Realtime `-playdemo demo3`, same binary:

| Mode | Rendered fps | On the panel |
|------|-------------:|-------------:|
| `-present async` | 35.0 | 15.5 |
| `-present sync` | 25.7 | **25.7** |
| sync + sound | ~25 | ~25 |

Uncapped `-timedemo demo3` (render throughput, GCC 12 test build - not
comparable with the GCC 13.3 numbers above): async 91-100, sync 102-104,
sync + sound 82-90 fps.

Untried: raising `txq_depth`, and whether `snapshot=0` shortens the flush now
that the presenter never writes mid-push. Remaining gap to the 28 ms wire time
is ~9 ms/frame.

### 15.1 Judder, driver tunables and partial pushes (2026-11-25, later)

**Driver tunables are already optimal.** write+fsync ms/frame: baseline 38.8;
`txq_depth` 1/2/8/16/32 = 46.3/38.9/38.7/38.5/38.7; `snapshot=0` 48.3;
`highpri=0` 38.8; `xfer_max` 4096/32768/65536 = 51.0/40.0/39.6.

**mmap pushes only the touched rows, linearly** (`tools/fb_mmap_probe`):
100% 37.5 ms, 84% 31.8, 75% 29.3, 50% 20.2, 25% 10.9, 10% 5.2. The write()
path always pushes the full frame. fb rows = game columns (90-degree rotation),
so this buys fps for a narrower image, not for static regions like the
status bar.

**Full-screen sync presentation judders.** 35 tics/s shown at ~25.5 fps means
frames advance 1 tic (61%) or 2 tics (39%) irregularly. `-fpslog` now prints
the tics-per-frame histogram. `-rows N` (gameplay image N of 480 rows, centred)
with the presenter copying only that band through mmap:

| Rows | Panel fps | 1-tic frames | 2-tic frames |
|-----:|----------:|-------------:|-------------:|
| 480 | 25.1-25.5 | 61-63% | 37-39% |
| 400 | 29.2 | 80% | 20% |
| 355 (320:200 shape) | 32.0 | 91% | 9% |
| 344 | 34.5 | 98% | 2% |
| 320 | 35.6 | ~99% | <1% |

Push time under DOOM load runs ~1.5 ms above the idle probe (28.8 ms at
336-344 rows), so ~328 rows is the safe size for tic-locked 35 fps.
Feel-test payloads: `doom-feel-a` (full, 26 fps), `-b` (`-rows 328`),
`-c` (`-present async`), `-d` (full screen + interpolation).

User feel test (2026-11-25): A clearly better than C; B not dramatically
better than A. Play logs: A 25.2 fps on panel (worst second 25.0), B 35.7,
C 15.9; render+logic never above 9 ms.

**Frame interpolation (ported from Crispy Doom / [AM]):** player view, mobjs
and the weapon sprite are drawn at the frame's fractional position within the
tic (`mobj_t.oldx/oldy/oldz/oldangle/interp`, `player_t.oldviewz`,
`fractionaltic`). On by default, `-nointerp` disables, off in `-timedemo`.
No fps cost (work stays ~8 ms); timedemo demo3 still 2134 gametics. Moving
sectors (doors, lifts) are not interpolated yet. NOTE: these struct changes
need a clean build - Makefile.mipsel has no header dependencies and a stale
object segfaults at startup.

**Early copy (game thread writes the next frame into the fb during the
previous push) is a dead end:** 24.2 vs 25.2 fps. fb deferred-io holds its
lock for the whole push, so the copy's page faults block until it ends. The
`-earlycopy` option was removed in the 2026-11-27 cleanup. Full screen is therefore fixed at ~25 fps (39.5 ms =
37.5 ms push + ~2 ms copy/faults).

**Toolchain:** OpenWrt 24.10.8 is the newest 24.10 SDK and still ships GCC
13.3.0 (what we use, and what the firmware's kernel was built with); 25.12.x
moves to GCC 14, measured 7% slower in section 13. Render + game logic is
~8 ms of a 28.6-39 ms frame, so compiler work cannot raise displayed fps.

## 16. Sound: buzzer ALSA PCM (2026-11-25)

2.1.0 adds card `pager-pcm` (`/dev/snd/pcmC0D0p`): U8/S16_LE, 1-2 ch,
8-48 kHz, RW_INTERLEAVED only, period 16+ frames, `Master Playback Volume`
0..100. No libasound on the device - use raw ioctls (`tools/alsa_probe.c`,
`tools/alsa_ctl_probe.c`).

`i_pagersound.c` is a `sound_module_t`: 16-channel software mixer thread,
11025 Hz S16 mono, 128-frame periods / 384-frame buffer (~35 ms), stream only
open while something is audible. One-pole high-pass (800 Hz) and static gain
into a soft clipper. Build flag `FEATURE_PAGER_SOUND` (on by default,
`NO_PAGER_SOUND=1` to drop); runtime `-sndgain`, `-sndhpf`, `-sndrate`,
`-sndlog`, and the stock `-nosound`/`-nosfx`.

- 0 underruns across realtime and uncapped demo runs.
- Level: DOOM effects average about -27 dBFS after the high-pass; at 200%
  gain nothing was audible. Default is now 1200% (not yet ear-tested).
- Full-scale 1 kHz and 2.7 kHz test tones are both clearly audible.
- No music yet (SFX only).

### Building on aarch64 without qemu-user binfmt

`tools/pager-cc` runs Debian's `mipsel-linux-gnu-gcc` 12.2 in a rootless podman
container against the SDK's musl soft-float sysroot. Good for tools and
functional builds; release/benchmark builds still want the SDK's GCC 13.3 + PGO.

---

## 17. Native-resolution rendering and the DOOM Lab variants (2026-11-26)

**Status: correctness verified under emulation; frame rate and cost measured
on the Pager (17.7); judged by eye there, and native wide chosen.** The
source is on branch `fps-rendering` of doomgeneric-pager (eight commits on top
of `pager`, see 17.10; `build.sh` still builds `pager`). Native is the
default build there; `HIRES=0` gives 320x200. The sound and music code of section 16 is not on that branch.

*2026-12-07: all of it, with the sound code and what sections 18 to 20
describe, is on `pager` since v7.0, and `fps-rendering` is gone. The commit
list in 17.10 is the branch as it was on 2026-11-27.*

The Pager dropped off USB during the
first on-device benchmark and was not reachable again that night (the host
log shows the same USB error twice earlier, with nothing of ours running, so
power or the cable is the more likely cause - unconfirmed). After a restart,
on a different USB port, the same benchmark ran to the end with no link
errors.

### 17.1 What was wrong

- The game was drawn at 320x200 and stretched to the 480x222 panel by
  nearest neighbour: 1.5x across (columns alternately one and two panel
  pixels wide) and 1.11x down.
- The Makefile's `-DFIELDOFVIEW=2765` ("widen FOV to compensate for the
  stretch") never did anything: `r_main.c` defined `FIELDOFVIEW 2048`
  itself, which replaces a command-line macro. The view was always DOOM's
  90 degrees, so everything was drawn about 1.6x too wide
  ((480/320) / (222/240)).

### 17.2 `HIRES=1`: the game buffer is the panel

`SCREENWIDTH x SCREENHEIGHT` becomes 480x222 (`PAGER_HIRES`, `i_video.h`);
the blit only rotates.

- **2D art** (status bar, HUD text, menus, title/intermission/finale) is
  still positioned in 320x200 coordinates (`ORIGWIDTH/ORIGHEIGHT`) and scaled
  as it is drawn, through two tables in `v_video.c` (`v_xmap`, `v_ymap`).
  They reproduce the old blit's nearest-neighbour mapping exactly, so 2D
  screens are pixel-identical to before. Two layouts: `STRETCH` (gameplay)
  and `ASPECT` (non-level screens: 355 columns between black bars, as the
  blit used to do).
- **3D view**: one rendered sample per panel pixel. The projection is split
  in two (`r_main.c`): `projection` is the vertical scale, always what a
  320x200 frame stretched to full height would give (so the vertical field
  of view is DOOM's); `projectionx` is the horizontal one and follows
  `fieldofview`. Walls, flats (`basexscale`, `yslope`), sprites, the weapon
  and the sky each use the right one. Light tables are rescaled so
  brightness at a given distance is unchanged (`MAXLIGHTSCALE` 48 -> 54).
- **Field of view** is now runtime: `-fov <degrees>` (60-125). The HIRES
  default is the angle at which proportions are DOOM's on square pixels
  (`R_AspectFOV`, 117 degrees here - what widescreen source ports do);
  `-fov 90` gives the old framing. The 320x200 build keeps 90.
- Limits raised for the wider view: `MAXSEGS` 32 -> `SCREENWIDTH/2+1`,
  openings x2 with a bounds check (vanilla overruns silently), zone heap
  6 -> 8 MiB in HIRES.
- The automap is drawn natively too (thinner lines, undistorted).

Verified under emulation: 2D screens identical to the 320x200 build;
3D geometry at `-fov 90` matches it (same framing, mean brightness within
1%); all six built-in demos of DOOM and DOOM II run to their exact tic
counts in both builds; LTO and non-LTO builds render identical frames.
Render cost by emulated run time: about 1.35x the 320x200 render (device
figures in 17.7).

### 17.3 Other changes in the same tree

| Change | Flag | Default | Notes |
|---|---|---|---|
| Doors, lifts, crushers and scrolling walls interpolated | `-nosectorinterp` to disable | on | Port of Crispy Doom / [AM] |
| Interpolation fraction measured from the tic the game state stands at | - | on | **Bug fix.** The clock's phase within a tic wraps when the clock crosses a tic between game logic and drawing; the frame was then drawn almost a tic in the past (a backwards hitch). Trace before: per-frame turn 5.04, 5.04, 1.53, 8.56; after: sd 0.03 deg. Single player; net games keep the old method |
| Turn the view every frame while a turn key is held | `-fastturn` | removed 2026-11-27 | The ticcmd is handed what the view already showed. Single player, no demo. Honest expectation: saves about half a tic (14 ms) on an ~80 ms pipeline |
| Finer light levels | `-smoothlight` | removed 2026-11-27 | Crispy's paletted mode: 32 sector light levels, 8x finer floor distance steps. Still 32 colormaps, so the effect is subtle |
| Blended stretch (320x200 build, or `-rows`) | `-smoothscale` | off | 3-level bilinear in RGB565 |
| Ordered dither to RGB565 | `-dither` | off | 2x2 Bayer, four palette copies, no per-pixel cost |
| Frame blending | `-motionblur` | removed 2026-11-27 | Experiment; expected to look smeary |
| Demo name kept in a `static` | - | - | **Bug fix (old, from doomgeneric).** `D_DoomMain` returns here, so the local buffer `G_DeferedPlayDemo`/`G_TimeDemo` pointed at was dead by the time the demo ended: `-playdemo` to completion died in `W_GetNumForName: not found` and a recursive `I_Error`. `-timedemo` reads the same pointer at start and only worked by luck of stack layout |

The blit moved out of `doomgeneric_linuxvt.c` into `pager_blit.c`, shared
with the test backend. The old compile-time blit switches
(`NO_PRECOMPUTE_OFFSETS`, `USE_RENDER_PREFETCH`) are gone.

### 17.4 Testing without the Pager

- `make ... HEADLESS=1` swaps the framebuffer backend for
  `doomgeneric_headless.c`: virtual clock, scripted keys, per-frame trace
  (`-trace`), and PPM dumps of the 222x480 panel image turned upright
  (`-dump <tics>`), produced by the same `pager_blit.c`.
- `tools/pager-emu <binary> ...` runs a MIPS binary under qemu-user
  (`-cpu 24KEc`) in the `pager-qemu` podman image. `tools/pager-make`
  builds with the SDK compiler in `pager-xgcc`.
- Dumps are keyed on game tics, not frame counts: with `-timedemo` the same
  tic is the same game state in every build, so frames can be compared
  byte for byte.

### 17.5 DOOM Lab payloads

`tools/make-lab-payloads.sh` generated nine payloads at this point (10-11,
the status bar, 12-14, the sky, and 15, the extras, came later: 17.8, 17.11,
17.13), sharing two binaries
(`doom-320`, `doom-native`, also in `perf/variants-native/`, with the PGO
build and the headless test builds);
`tools/install-lab-payloads.sh` copies them over (files only).

| Lab | Binary | Flags | Judging |
|---|---|---|---|
| 1 Old | 320 | `-nosectorinterp` | baseline |
| 2 Old smooth | 320 | `-nosectorinterp -smoothscale` | blended stretch |
| 3 Native 90 | native | `-fov 90 -nosectorinterp` | sharpness alone |
| 4 Native wide | native | `-nosectorinterp` | proportions / field of view |
| 5 Doors | native | (defaults) | door and lift interpolation |
| 6 Light | native | `-smoothlight` | vs 5 (dropped 2026-11-27) |
| 7 Turn | native | `-fastturn` | vs 5 (dropped 2026-11-27) |
| 8 Dither | native | `-dither` | vs 5 |
| 9 Blur | native | `-motionblur` | vs 5 (dropped 2026-11-27) |

All start on E1M2 at skill 2 with sound off and leave
`/tmp/doom-fps-labN.log`. Since the HUD and the linear sky became the
defaults, these variants pass `-sbar stretch -sky vanilla`, to stay what
they were when they were compared.

### 17.6 Not done

- Judging the variants by eye on the panel, and choosing defaults for the
  main `doom` payload.
- 2D art is still nearest-scaled 1.5x; a blended or 1:1 status bar is open.
- `-rows N` in the native build shrinks the 480-wide image instead of
  rendering narrower. A native 328-column view would be the way to get the
  35 fps of 17.7 without a squeezed picture.
- The PGO build (`doom-native-pgo`, 607 KB against 829 KB) is profiled under
  emulation (`tools/build-pgo-emu.sh`: the six built-in demos at 40 ms
  frames with interpolation on, plus two timedemos). It renders identical
  frames. Emulated run time put it about 9% ahead; the device result is in
  17.7.
- `-fastturn` credits turn time from the frame a key is first seen held,
  not from the key event's timestamp. Not benchmarked: it only differs
  while a turn key is held.

### 17.7 Measured on the Pager (2026-11-26, firmware 2.1.0)

`tools/bench-lab.sh`: `-playdemo demo3` (shareware E1M7) for 16 s per
variant, first four seconds dropped, 11 one-second samples each, sound off,
Pager UI and pineapd stopped. One run per variant, no repeats, so read
differences of a few tenths of a millisecond as noise. Raw logs:
`perf/results/lab-2026-11-26/`.

| Variant | Panel fps (min) | Push ms | Work ms/frame | Frames showing 1 tic / 2 tics |
|---|---|---|---|---|
| 1 Old (320x200 stretched) | 25.2 (25.1) | 39.5 | 8.5 | 61.5% / 38.5% |
| 2 Old smooth | 25.1 (25.0) | 39.5 | 13.3 | 61.2% / 38.8% |
| 3 Native 90 | 25.1 (24.9) | 39.6 | 10.8 | 60.8% / 39.2% |
| 4 Native wide | 25.0 (24.6) | 39.6 | 11.2 | 60.5% / 39.5% |
| 5 Doors (native defaults) | 25.0 (24.4) | 39.9 | 11.6 | 60.3% / 39.7% |
| 6 Light | 25.0 (24.7) | 39.8 | 11.3 | 60.3% / 39.7% |
| 8 Dither | 25.1 (24.4) | 39.8 | 11.3 | 60.4% / 39.6% |
| 9 Blur | 25.0 (24.9) | 39.7 | 15.2 | 60.4% / 39.6% |
| 5 with `-rows 328` | 35.4 (34.7) | 28.0 | 10.0 | 96.2% / 1.3% |
| 5, PGO build | 25.2 (25.1) | 39.5 | 9.9 | 61.2% / 38.8% |

Uncapped (`-timedemo demo3 -uncap`, 2134 tics, one run each):

| Binary | fps | ms per frame |
|---|---|---|
| `doom-320` | 95.3 | 10.5 |
| `doom-native` | 85.4 | 11.7 |
| `doom-native -fov 90` | 85.0 | 11.8 |
| `doom-native-pgo` | 89.6 | 11.2 |

Reading:

- The panel push (39.5 ms for all 480 rows) sets the frame rate. Every
  full-screen variant sits at 25 fps whatever it renders.
- Native rendering costs 2.3-3.1 ms more work per frame than the stretched
  build at the 25 fps cap (8.5 -> 10.8-11.6 ms; 1.27x for run 3 against
  run 1, the like-for-like pair), and 12% more per frame uncapped. Why the
  two ratios differ was not investigated. The emulated estimate of 1.35x
  was for rendering alone.
- The wide field of view, door interpolation, finer light and dither are
  within noise of each other. Blended stretch costs about 5 ms and frame
  blending about 4 ms; neither changes the frame rate.
- PGO: 15% less work per frame at the cap (11.6 -> 9.9 ms) and 5% more fps
  uncapped. Invisible while the push is the limit; it is spare CPU for sound
  or networking.
- 328 rows reaches the game's own 35 Hz, with nearly every frame showing
  exactly one tic. In this build the picture is squeezed to get there (see
  17.6).
- Hand play on E1M2 the same evening (Labs 3, 4, 5, 6, 7 and 9, 11-40 s
  each; logs in `perf/results/lab-2026-11-26/play/`): 25.2-25.3 fps in every
  native variant, 9.2-9.6 ms mean work per frame, worst second 12.9 ms.
- **Verdict by eye (user, 2026-11-26): native wide is the one to keep.**
  Frame blending "feels weird" - rejected. Light, Turn and Doors were not
  distinguishable from Native wide in play. Labs 1, 2 and 8 were not
  launched in that session.
- One kernel warning appeared mid-benchmark, from the WiFi driver
  (`WARNING ... mt7921/mac.c:503 mt7921_mac_wtbl_update`, in the mt76 USB
  receive thread). Nothing failed. Its cause, and whether it has anything to
  do with the earlier drop-off, are unknown; that night's kernel log was
  lost with the restart.

### 17.8 Status bar at native size, and an overlay HUD (2026-11-26)

After 17.7 the 3D view was native but the status bar was still the 320x32
art stretched 1.5x across. Two alternatives, selected with `-sbar <mode>`
(`v_video.c`, `st_stuff.c`), both taken from Crispy Doom, which shares this
port's Chocolate ancestry (its widescreen status bar and "Crispy HUD";
Woof has the same ideas behind `hud_anchoring` and `st_solidbackground`):

| Mode | What | View rows |
|---|---|---|
| `stretch` (the default until 2026-11-28, see below) | bar scaled to the full width, as before | 187 |
| `1x` | bar at one art pixel per panel pixel, centred, the border flat and its bottom bevel either side | 190 |
| `hud` | no bar: health and armour bottom left, ammo and keys bottom right, drawn over a full-height view every frame | 222 |

- Mechanism: `V_UseShiftLayout(x, y)` swaps the 2D coordinate tables for a
  1:1 mapping shifted by (x, y) and clamped to the buffer, so the unchanged
  status bar widgets land wherever they are wanted; `st_overlay` skips their
  erase-from-backing-screen step when there is no bar under them.
- HUD numbers carry no labels, so they are told apart by colour: health red,
  armour green or blue by armour type, ammo gold (`V_SetTranslation` moves
  the digits' red ramp, palette 176-191).
- In `hud` mode screen size 10 is the HUD, 11 is a clean full screen, and
  the automap brings the centred bar back.
- Checked under emulation only: default mode byte-identical to the build
  tested in 17.7 (demo frames and a scripted run through automap, screen
  sizes and the menu); both new modes through the same script; demos 1-3 to
  their exact tic counts. In the 320x200 build `1x` is identical to
  `stretch`.
- On the Pager as Lab 10 (`-sbar 1x`) and Lab 11 (`-sbar hud`). Not timed
  there yet; `hud` draws 19% more view rows.
- Not done: menus and messages are still stretched; no translucency; the
  PGO binary predates this and has no `-sbar`.
- **2026-11-28: `hud` is now the default** (`v_barmode` in `v_video.c`), in
  both builds; `-sbar stretch` and `-sbar 1x` bring the bar back. It had
  been an option only, so every payload that did not pass it (the sound
  test ones among them) still showed the stretched bar. Checked headless:
  the default's frames are those of `-sbar hud` in the native and the
  320x200 build, and DEMO1 plays as before. Uncommitted. The lab payloads'
  descriptions ("Lab 5 + ...") describe their own older binaries.


### 17.9 Wall precision fixes: ported, measured, left out (2026-11-26)

Tried and removed again; the code is kept as
`perf/results/lab-2026-11-26/wallfix-not-adopted.patch` (applies on top of
the status bar work of 17.8). `-wallfix` turned on three fixes ported from Crispy Doom
(which credits PrBoom+ and MBF): the "WiggleHack" wall-edge rescaler
(`R_FixWiggle`, `r_segs.c`), wall distance and texture offset taken from
coordinates instead of table angles ("long wall wobble", `R_StoreWallRange`),
and slime-trail removal on rendering-only vertex positions
(`P_RemoveSlimeTrails`, `p_setup.c`). With the switch off, 218 native frames
and 3 at 320x200 are byte-identical to the build tested in 17.7; with it on,
demos 1-3 still reach their exact tic counts.

**It changes nothing a person can see at 480x222.**

- Stills, 218 frames across the three shareware demos: every frame differs
  in 2-9% of its pixels, all of it wall texture shifted by about a texel.
  No slime trail appeared in any of them.
- Motion, measured with a temporary instrumented build
  (`perf/results/lab-2026-11-26/wallstats-instrumentation.patch`): for each
  wall drawn, vanilla's texture offset minus the exact one, and how far that
  error jumps between consecutive tics - the wobble - converted to screen
  pixels with the wall's largest scale (an upper estimate).

| Demos | Frames | Wobble, median | 99% | Frames with a jump >= 1 px | >= 2 px |
|---|---:|---:|---:|---:|---:|
| DOOM shareware 1-3 | 10,987 | 0.18 px | 0.41-0.68 | 0.2-0.6% | <= 0.1% |
| DOOM II 1-3 | 7,668 | 0.18-0.19 px | 0.33-0.38 | <= 0.1% | 0% |
| Plutonia 1-3 | 16,539 | 0.19-0.22 px | 0.46-0.49 | 0.1-0.4% | <= 0.1% |

- A wall reaches vanilla's scale limit (the case the WiggleHack is for) in
  about 2% of shareware demo frames (73/5026, 91/3836, 44/2134); the frames
  where it does differ by a few pixels of wall texture, no more.

These errors are fractions of a map unit and grow with resolution, which is
why ports that render at 1080 rows and more need the fixes. At 222 rows they
stay under a pixel. Comparison images in `screenshots/wallfix/`. The user
decided to leave the fixes out (2026-11-26); Lab 12, which had them, is
gone from the Pager.


### 17.10 Branch cleanup (2026-11-27)

`fps-rendering` was rebuilt as eight commits on `pager`, each of which builds
in every configuration that exists at that point (the old two-commit state
is kept as `fps-rendering-before-cleanup`):

1. fix: the demo name outlives `D_DoomMain`
2. presenter thread and partial pushes; blit moved to `pager_blit.c`
3. headless test backend
4. interpolation between tics
5. native 480x222 rendering (`HIRES=1`)
6. `-sbar 1x|hud`
7. the Makefile rebuilds when the configuration or a header changes
8. native becomes the default build (`HIRES=0` for 320x200); the binaries
   are byte-identical to commit 6's with the flag the other way round

Removed, because they were rejected or made no visible difference:
`-motionblur`, `-earlycopy`, `-smoothlight` and `-fastturn` (which also had
a bug: with the automap open the view is not drawn, nothing accumulated the
turn, and the turn keys did nothing).

Fixed while reviewing:

- **The 320x200 build no longer drew what it used to.** Vanilla projects
  sprites and flats with `centerxfrac` and wall columns with `focallength`,
  which the tangent table's half-step offset makes 0.08% shorter. The split
  projection used `focallength` for all three, so at 320x200 the weapon and
  things could sit a pixel off and flat textures shifted. `projectionx` now
  keeps vanilla's relationship at any field of view (it is `centerxfrac`
  itself at 90 degrees), the weapon's and the sky's vertical step is the
  exact inverse again (`pspriteyiscale`), and the scale light table uses
  vanilla's expression at 200 rows. Checked: the 320x200 build renders
  byte-identical frames before and after the native-resolution commit
  across the three demos, playback with interpolation, reduced screen
  sizes, low detail, the automap and the menu.
  In the native build this moves sprites and flat textures by a fraction
  of a pixel compared with the binary tested in 17.7 (median 137 of 106,560
  pixels per frame in demo1; the status bar is identical).
- Savegames stored a scrolling wall's interpolated offset, which could be
  a texel ahead of the tic's; they store `basetextureoffset` now.
- The automap's centre dot, which the native build drew on the left edge
  (found while making the screenshots).
- Whitespace-only hunks and trailing whitespace on added lines.

An independent review of the series (a second reader, read-only) found the
branch memory-safe and game state, demos and savegames untouched, and four
visual defects, all fixed in the commits they belong to:

- **Weapon sprite.** The Crispy code interpolates it from the last frame
  drawn, which assumes a frame per tic. Here about 40% of frames span two
  tics, and on those the weapon was drawn from two tics back: bob and
  raise/lower lagged and caught up. It is now interpolated from its
  position a tic ago (`pspdef_t.oldsx/oldsy`, snapshotted in
  `P_PlayerThink`), like everything else.
- `-sbar 1x`: the strips beside the bar kept the wrong bevel when the screen
  size crossed 10/9. A size change now redraws the bar in the native-size
  modes. (Not for the stretched bar: a refresh it does not need only brings
  forward vanilla's quirk of redrawing the ARMS digits over the wrong
  background, and the 320x200 build would no longer match its old frames.)
- Net games: a respawn drew one frame from the wrong height, because the
  view height is zeroed and not worked out again until later in the tic.
  `P_SpawnPlayer` now suppresses interpolation for that tic.
- The old-firmware frame cap resynchronised whenever "now" and the next
  frame time straddled a second boundary.

A second pass by the same reviewer, over the fixes, confirmed them and
added two points, both fixed:

- Net games: a player who leaves stops thinking, but their body was still
  treated as player-handled, so its interpolation state froze and it would
  sweep from where the player quit to where it is, once a tic, if it moved
  afterwards. `P_MobjThinker` now handles it as an ordinary thing, and the
  view height and weapon are not interpolated for a departed player being
  watched. (The `leveltime > 1` guard in `R_SetupFrame` had become
  redundant and is gone.)
- Build: switching `HIRES` (or any setting) in the same `OBJDIR` reused the
  other configuration's objects, and could link 320x200 and 480x222 objects
  into one binary. `$(OBJDIR)/.config` now records compiler, flags and
  object list and forces a rebuild when they change, and `-MMD -MP` tracks
  headers - the "delete the OBJDIR after changing a header" rule is no
  longer needed. Checked: an unchanged build recompiles nothing, `HIRES=0`
  in the same directory recompiles all 95 files and yields a 320x200
  binary, touching `st_stuff.h` recompiles the six files that include it.

Note: `HIRES ?= 1` takes a value from the environment, as make variables
do; an exported `HIRES=0` selects 320x200. `build.sh` and the older
`perf/` and `tools/` scripts that call make directly build native on this
branch where they used to build 320x200.

Also checked on the final tree: six demos of DOOM and DOOM II to their
exact tic counts in both builds, a save/load round trip, every `-sbar`
mode with `-fov 90` and `-dither`.

### 17.11 The sky stretches when turning: `-sky linear|cyl` (2026-11-28)

Reported from play: "when spinning in a circle in place in certain areas,
the far-away background can look stretchy". Two things do that at a
117 degree view, and only one can be fixed.

**The sky.** `R_DrawPlanes` finds a column's sky column through
`xtoviewangle[]`, the walls' perspective, and draws it at a fixed height.
A pixel at the edge of the view covers cos^2 of its angle as much angle as
one in the middle, so the sky is pulled out sideways towards the edges and
not vertically: 2x at DOOM's 90 degrees, **3.7x** at the Pager's 117. A
demo that turns on the spot in front of E1M5's big window
(`tools/make-sky-compare.py`, picture in `screenshots/compare-sky.png`)
shows the same mountain about twice as wide near the edge of the view as
in the middle, at the same height (the window does not reach the very
edge, where it would be 3.7 times).

Other ports (their `r_plane.c` / `r_main.c`, read 2026-11-28):

| Port | Option | Modes |
|---|---|---|
| Woof | `sky_projection` | vanilla, linear, cylindrical |
| Doom Retro | `r_skyprojection` | vanilla, linear, cylindrical |
| International Doom | `vis_linear_sky` | off, linear, cylindrical |
| DSDA-Doom | `render_linearsky` | off, linear |
| Crispy Doom (master, 2026-01) | none | |

Their linear table is credited to ZDoom's `r_linearsky`. All default to
the vanilla projection.

Ported as `-sky <mode>` (`r_sky.h`, `r_main.c`, `r_plane.c`). **`linear`
is the default since the user compared the three on the Pager** (Labs
12-14, E1M1: "linear looks the best I think", 2026-11-28); `-sky vanilla`
draws frames byte-identical to before the option existed:

- `linear`: one scale all the way across, 90 degrees of sky over the
  width DOOM's own 90 degree view would take, so tan(fov/2) x 90 = 147
  degrees over the 480 columns (3.3 pixels a degree; the other ports'
  scale). Nothing stretches. The price: the sky no longer turns at the
  walls' rate (they move 2.6 pixels a degree in the middle of the view and
  9.4 at its edge), so it slides a little against a window frame.
- `cyl`: the vanilla columns, each scaled up vertically by 1/cos of its
  angle, which is what the perspective does to a wall at that angle. The
  sky still grows towards the edges, as everything else does, but in both
  directions (1.9x taller where it is 3.7x wider) and stays put against
  the walls.

On the Pager as DOOM Lab 12 (`-sky linear`), 13 (`-sky cyl`) and 14 (the
sky as it is), all three on E1M1: the labs' usual map, E1M2, shows no sky
near its start, and the window room of E1M1 is where the stretch was
noticed. Installing them replaced `doom-native`, so every native
lab now runs the current engine and shows the HUD unless it says
otherwise. Not run on the device yet; not timed (one table lookup the
same, one multiply a sky column more for `cyl`).

**The walls.** A flat projection of 117 degrees stretches everything
towards the edges the same way (a wall panel at the edge is drawn 3.7
times as wide as the same panel in the middle; 2 times at 90 degrees).
That is the wide view itself, not a defect, and no port changes it in a
column renderer: walls and floors are drawn as straight runs that only a
flat projection keeps straight. The only remedy is a narrower view
(`-fov`, Lab 3 is 90 degrees), which gives up the extra width.

### 17.12 What other ports have that this one does not (2026-11-28)

From their option lists (Crispy's `m_crispy.h`, Woof's
`mn_options_data.c` and `i_rumble.c`, Doom Retro's `c_cmds.c`,
International Doom's `id_vars.c`, FastDoom's README), against this tree.
The first five rows and the lights are built: 17.13.

| Feature | In | Why it might matter here |
|---|---|---|
| Always run | all five | The Pager's buttons cannot run at all: `key_speed` is Shift, which only a USB keyboard has. Running also doubles the turn rate |
| Rumble on damage, firing, pickups, barrels | Woof, Doom Retro | The Pager's motor is a GPIO the game can switch itself (`/sys/class/gpio/vibrator`, active low); the UI's `VIBRATE` goes through a service the payload stops. Four RGB D-pad LEDs and two button LEDs are in `/sys/class/leds` |
| Automatic use of doors and switches | Doom Retro (`autouse`) | Use is a two-button combination here |
| Autosave at level start; reload on death | Woof, Doom Retro, International Doom | Saving is a combination too |
| Crosshair, by health or lighting up on a target | Crispy, Woof, Doom Retro, International Doom | Aiming on a small panel |
| "Secret revealed" message; kills/items/secrets and time | Crispy, Woof, Doom Retro, International Doom, FastDoom | Information the HUD has no room for otherwise |
| Automap rotated, as an overlay, or a minimap | Crispy, Woof, Doom Retro, International Doom | The map is a combination away |
| Brightmaps, translucency, swirling liquids, coloured blood, mirrored corpses, centred weapon | Crispy, Woof, Doom Retro, International Doom | Looks only; translucency and swirl cost CPU |

Not worth porting: FastDoom's speed options (untextured floors, flat sky,
"potato" detail), because the panel and not the renderer sets the frame
rate here (17.7); the wall precision fixes and finer light levels, tried
and dropped (17.3, 17.9); freelook, gyro and mouse features.

### 17.13 "Pager extras": seven switchable conveniences (2026-11-28)

Asked for after 17.12: always run, vibration, automatic use, autosave with
reload on death, a secret message, the D-pad lights flashing on damage,
and a crosshair to try, "all of these configurable so we can test them
all". New file `pager_extras.c`; hooks in `g_game.c`, `p_map.c`,
`p_inter.c`, `p_pspr.c`, `p_spec.c`, `d_main.c`, `m_menu.c` and the
Pager backend's signal handler.

**How they are switched.** Options has a new last row, "Pager extras ...",
a page with one row a setting (left/right or select changes it; a help
line underneath). The same settings as options. Defaults since the first
play on the Pager (below): vibration on "all" and the lights on, the rest
off.

| Option | Menu | What |
|---|---|---|
| `-alwaysrun <0\|1>` [0] | Always run | Run without a run key; a run key, where there is one, then walks. In 40 tics: 254 map units walking, 512 running (and turning is twice as fast) |
| `-autouse <0\|1>` [0] | Auto use | Presses Use when a hand-operated door is shut and at rest in front of the player, or a switch is (once, until he looks away). Never an exit, never without the key, and not at all while an exit switch is within twice the reach of Use |
| `-autosave <0\|1>` [0] | Autosave | Saves at the start of every level to `doomsav9.dsg` (the menu shows slots 0-5). Dying then loads the last save made or loaded in that level, not a pistol start. Not if he lived for under two seconds after that load |
| `-secrets <0\|1>` [0] | Secret message | "A SECRET IS REVEALED!" and the item-respawn sound |
| `-crosshair <0-2>` [0] | Crosshair | 1: four white bars round the middle of the view; 2: red while the game's own aiming finds a target (single player only: in net games and demos the cross stays white) |
| `-vibrate <0-2>` [2] | Vibration | 1: when hurt (100-400 ms by damage); 2: also each shot of the player's own weapon (30-250 ms) and pickups |
| `-leds <0\|1>` [1] | D-pad lights | Dark while playing, red for 150-700 ms when hurt; as found again at exit |
| `-features <file>` | | Remembers what the menu changes. The file wins over the options above, which are then what a first start begins with |
| `-fxlog <file>` | | Every switch of the motor and the lights, with a timestamp |

**Why they are safe for demos and net games.** Running and using are done
where the player's input is built (`G_BuildTiccmd`), so they are recorded
and sent like any key press; the door check looks without changing
anything. Autosave and reload are off in demos and net games. The
crosshair's target check calls `P_AimLineAttack` between tics; it draws no
random numbers, the one thing it leaves behind that the game reads before
setting again (`attackrange`, by which a puff of smoke tells a punch from
a shot) is put back, and it is left out altogether in net games and
demos. Checked: DEMO1 draws byte-identical frames with every extra off
and with all but the crosshair on, and writes no save.

What the look-then-press of auto use cannot avoid: the game runs the
press a tic or two after the look that decided on it (up to eight in a
net game). A player who dies in between gets the press as the one that
brings him back, and one who turns away in between may press the line
next door: hence nothing at all near an exit switch. Two net players at
one door would each open it and each shut it on the other; each waits a
different time (10 tics plus 9 a player number) before trying again.

**The motor and the lights** are files: `/sys/class/gpio/vibrator/value`
(active low is handled by the kernel: 1 is on) and
`/sys/class/leds/{up,down,left,right}-led-{red,green,blue}/brightness`
(0 or 1). The Pager's own `VIBRATE` goes through the UI service, which a
payload stops. A small thread switches them off on time, also while the
game is busy. `atexit` resets them when the game quits; when it is killed
or crashes, the backend's signal handler does (`PGX_Reset`, plain writes),
and the lab payloads do so once more from their exit trap.
`PAGER_VIBRATOR` and `PAGER_LEDS` point the game at other files, which is
how this is tested off the device.

**Tested under emulation** with scripted keys (`-keys`, `-trace`), on the
build as audited (section 19):

- Menu: the page opens from Options, toggles, wraps, and writes the file.
- Always run: the distances above.
- Auto use: E1M3, whose first door (type 31) is 144 units straight ahead
  of the start: shut without the option, open and walked through with it.
  With the wall beside that door turned into an exit switch (a patched
  copy of the WAD), auto use leaves the door alone, and Use by hand still
  opens it. (The first doors of E1M2 and E1M9 are not hand-operated: Use
  does nothing there either.)
- Autosave and reload: E1M5, into the nukage 144 units ahead, dead, Use:
  back at the start, twice in a row, with
  `G_DoReborn: back to ./.savegame/doomsav9.dsg` in the log each time.
- Across a level change (E1M1, `idclev15`, into the nukage): back at the
  start of E1M5, from the autosave made there. With autosave switched off
  in the menu before the change and on again after it, so that the only
  save is E1M1's: the level starts again from scratch, as without the
  option, instead of loading that.
- The secret message: on a copy of the WAD in which every sector of E1M1
  is a secret, it is on screen at tic 20, and not without the option.
- Motor and lights, against stand-in files: dark at start, motor and red
  on damage, motor on a pistol shot, both reset at exit.
- The 320x200 build compiles and shows the page and the crosshair.

**On the Pager.** DOOM Lab 15 "Extras" (2026-11-29): E1M1, effects-only
sound as in "DOOM Snd 1 FX Middle", choices kept in
`doom-lab-1/extras.cfg`. It first had every extra on (crosshair in target
mode, vibration on all). The verdicts:

- "Always Run seems too fast, so let's turn that off by default, also
  disable the crosshair by default." Both stay in the menu; Lab 15 no
  longer switches them on.
- "the vibration and lights were a great touch": on by default in the
  engine since (vibration on "all", which is what was played).
- Nothing was said about auto use, autosave and the secret message. They
  stay off by default and on in Lab 15.

Seen on the device after that play: `doom-lab-1/.savegame/doomsav9.dsg`
written by the autosave, the motor off and the D-pad lights back to how
they were found (red and blue on).

**Not tested on the Pager:** the build with the fixes of section 19 (it
was made after that play), in particular the reset from the signal
handler, which the emulated backend does not have. The lengths of the
vibration pulses were not commented on and are as first guessed.

---

## 18. Sound, second round: driver internals, OPL music, Sound Lab (2026-11-28)

Section 16 got digital effects out of the buzzer. This round looked at what
is underneath, at what else could be played through it, and built a way to
choose between the options by ear. The defaults are unchanged, and
everything new is behind an option, until a setup has been picked: 18.8,
18.10 and 18.11 are the listening rounds so far.

### 18.1 What the `pager_pcm` driver does

No source is public (Hak5's kernel repository predates 2.1.0), so this is
from disassembling `/lib/modules/6.6.86/pager-pcm.ko` (7.6 kB):

- It drives the MT7628's PWM channel 0 directly (`mediatek,mt7628-pwm`,
  registers mapped with `of_iomap`), the same output the `pwm-leds` buzzer
  and `RINGTONE` use. It saves four PWM registers when a stream is prepared
  and restores them when it is released.
- PWM period = 40 MHz / `carrier` counts. `carrier` is a module parameter
  (`/sys/module/pager_pcm/parameters/carrier`, writable, read at prepare
  time), 40000 by default: **1000 duty steps, just under 10 bits**, whatever
  sample format is written. The period must be 64..8191 counts, so the
  carrier can be 4.9..625 kHz; 20 kHz would give 11 bits and an audible
  whine, 80 kHz gives 9 bits. 40 kHz is the right place.
- **One hrtimer interrupt per sample.** The timer period is 1e9 / rate ns;
  each expiry reads one frame from the ALSA buffer (U8 or S16, stereo
  averaged), applies `Master Playback Volume` (0..100, currently 100) and
  writes `duty = (sample + 32768) * period >> 16`. `snd_pcm_period_elapsed`
  runs from the high-priority workqueue. So the sample rate is a CPU cost
  in interrupts, independent of what the mixer costs (18.5).
- The duty is multiplied by a ramp that goes 0..1 over 30 ms when the stream
  starts and back when it stops: the output glides between "off" and
  mid-scale, which is why opening and closing the stream does not pop.

### 18.2 What others do with the buzzer

- `pwmplay` (stock, closed): MP3 to 16 kHz, high-pass 1000 Hz, +12 dB one
  octave wide at 2700 Hz ("the buzzer's resonance"), AGC up to x16, gain
  200% into a soft clip, nice -20 or SCHED_FIFO. `i_pagersound.c` already
  follows it.
- PagerRTTY (community, the only third-party user of `pager-pcm` found):
  U8 16 kHz from awk into `aplay`. Its author reports the loudest spot at
  **about 4 kHz** (2.1-2.3 kHz tones "too faint", pure tones under 1.5-2 kHz
  not coming out at all, square waves audible through their harmonics).
  Hak5's device tree also defaults the buzzer to a 4 kHz period.
- So the resonance is either 2.7 kHz (Hak5's player) or about 4 kHz
  (community, device tree). Measured since (18.9): **about 4.2 kHz**. The
  community and the device tree were right; `pwmplay`'s default is not, at
  least for this unit.
- No part number, teardown or response curve is public.

### 18.3 What was added to the sound code

All in the `doomgeneric` tree, behind options (defaults in brackets, as
they were at this point; the header of `i_pagersound.c` has them as they
are):

| Option | What |
|---|---|
| `-sndfx sat\|split\|clean` [sat] | `sat`: everything into one clipper (as before). `split`: lows and highs (crossover `-sndsplit` [1200] Hz) into a clipper each, lows scaled by `-sndlow`; a loud thump no longer holds the output against the rail while the highs try to play. `clean`: no clipper, pair with `-sndagc`. |
| `-sndpitch N` [100] | Play effects faster and higher: moves their energy towards the band the buzzer has. |
| `-sndpc 0\|1\|2` [0] | PC speaker effects from the WAD's `DP*` lumps (a tone number per 1/140 s; all 55 effects in `doom1.wad` have one), as band-limited square waves: 1 = instead of the digital effects, 2 = on top. `-sndpcgain`, `-sndpcoct`. The six effects DOOM never played on the speaker are skipped, as in Chocolate Doom. |
| `-mussynth pulse\|opl` [pulse] | `opl`: the Sound Blaster rendition. Chocolate Doom's DMX-compatible player (`i_oplmusic.c`, `midifile.c`, `opl_queue.c`, from commit 5e162ed7, the last before Nuked OPL3) on DOSBox's DBOPL in OPL2 mode, with a new back end `opl_pager.c` that renders on demand in the mixer thread and runs the player's callbacks at the sample they are due. MUS and MIDI lumps (the pulse synth only takes MUS). `-musos 2` runs the chip at twice the output rate. |
| `-mustranspose N` | Now also for OPL (melodic patches only) [pulse 24, opl 0]. |
| `-musdrive N` | A clipper for the music [pulse 100 = off, opl 400]. |
| `-musduck N` [100] | Music level while effects play: down in 8 ms, back over about 100 ms. |
| `-sndtrace FILE` | Plays nothing; writes every request the game makes, by tic. |

FM music is far quieter than square waves for the same peak: E1M1 at the
default music volume measures 26 dB below the pulse synth in the 2-5 kHz
band. The OPL path therefore has a x4 make-up gain and a default
`-musdrive 400`, which clips only the top few dB of the loudest passages
and lands within 2 dB of the pulse synth.

With no new option given, the reworked module's output is **byte-identical**
to the old one's (single effects, 12 s of a firefight over pulse music, and
the session scene below, rendered by both and compared).

A scripted "session" scene (`torture.txt`: title music that ends, song
changes, pause and resume, volume steps, a song started while paused) found
one bug in the new OPL wrapper: the game starts songs while paused (pause,
then load a game) without resuming first, and the OPL player then stayed
paused for good. The wrapper now resumes before it plays. Volume changes
take effect within 100 ms in both synths.

### 18.4 Tools

- `tools/sndlab.c` (`tools/build-sndlab.sh`): links the game's sound code
  against stubs and plays a scripted scene, live on the Pager or into a WAV
  file anywhere. Scenes are text: `ms sfx chan name vol`, `ms music LUMP`...
  Also raw test signals (`-tone`, `-steps`, `-silence`) and CPU accounting
  (`-stats`).
- `tools/sndtrace2script.py`: makes a scene out of a `-sndtrace` file.
  The scenes in `tools/sound-scenes/` are the first 9-12 s of DEMO1
  (`combat`, `mix`), single effects (`solo`), E1M1 (`music-e1m1`) and
  the session scene of 18.3 (`torture`).
  Tracing does not disturb the game: all three demos still end on their
  exact tics.
- `tools/sndlab-render.sh`, `tools/sndlab-stats.sh`: render a scene through
  a list of option sets on the build host (the MIPS binary under
  qemu-user) and print levels.
- `tools/pagersnd_test.c`, the one-off player from section 16, is retired
  and not kept; `sndlab` does what it did.
- `tools/measure-buzzer.sh`, `tools/buzzer-response.py`: the buzzer's
  frequency response through the laptop microphone (results in 18.9).
- `tools/record-buzzer.sh`, `tools/buzzer-compare.sh`: record the
  microphone while the Pager plays a scene through each of a list of option
  sets, and print how loud each arrived (EBU R128 loudness above 1 kHz, and
  levels in and below the resonance band).
- `tools/buzzer-model.sh`: the same figures predicted for a rendered WAV,
  without the Pager or the microphone (18.10).

### 18.5 CPU cost (indicative)

The only thing run on the device so far: a smoke test, each scene for 2.5 s
with `-sndgain 0` (a silent stream), Pager UI running. CPU time of the mixer
thread:

| Setup | Mixer thread | Share of the CPU |
|---|---|---|
| Firefight, `sat`, 16 kHz (the default) | 42 ms | 1.7% |
| Firefight, `split` | 55 ms | 2.2% |
| Firefight, with PC speaker layer | 50 ms | 2.0% |
| Firefight at 11025 Hz | 29 ms | 1.2% |
| Firefight at 22050 Hz | 56 ms | 2.2% |
| Pulse music | 38 ms | 1.5% |
| OPL music | 72 ms | 2.9% |
| OPL music, chip at 2x | 95 ms | 3.8% |
| Firefight + OPL music + ducking | 87 ms | 3.5% |

No underruns in any run, and the player stops cleanly on a signal, which
is how the Sound Lab switches clips. Starting the OPL player costs about 0.2 s once
(DBOPL builds its tables in soft float). The driver's per-sample interrupt
is not in these figures; whole-system interrupt time read 1-4% and was too
noisy over 2.5 s to rank the rates. The frame-rate cost in the game is not
measured yet: the DOOM Snd payloads log it.

### 18.6 Sound Lab payloads

`tools/make-sound-lab.sh`, `tools/install-sound-lab.sh`:

- **DOOM Sound Lab** (`doom-sound-lab/`): ten blind rounds. Each plays one
  clip through 2-5 setups, numbered in random order; LEFT/RIGHT switch, UP
  repeats, A picks (and reveals what it was), DOWN means no difference, B
  stops (it resumes at the same round). Each pick is carried into the later
  rounds. The Pager UI stays up; DOOM does not run. Rounds: effects
  character, drive, pitch, boost frequency, sample rate, music instrument,
  two instrument-specific rounds, music level, ducking. Picks go to
  `results.txt` and `best.flags` (`tools/install-sound-lab.sh --results`).
- **DOOM Snd 1-5** (`doom-snd-N/`): the game on E1M1 with a fixed setup
  each (pulse music; OPL music; PC speaker effects; split effects with OPL
  and ducking; the Lab's picks), logging frame rate, mixer CPU time and
  underruns to `/tmp/doom-snd-N.log`.

### 18.7 Not done

- Committing any of it: the sound code stays out of the `fps-rendering`
  branch until a setup has been chosen.
- Noise shaping / dither against the 10-bit output: at 16 kHz there is no
  inaudible band to push the noise into.
- Pre-rendered music (mastered offline, played back as ADPCM): the best
  possible quality at almost no CPU, but megabytes per song and nothing for
  PWAD music.

---

### 18.8 First listening: "all of it is pretty quiet" (2026-11-28)

The ten rounds of 18.6 were done (results in `doom-sound-lab/results.txt` on
the device). Picks: PC speaker effects as written, 22050 Hz, OPL music at
its own pitch with `-musdrive 800`, chip at 1x; no audible difference
between music levels or ducking depths. And: everything is quiet.

Why, measured on renders (RMS while sounding, dBFS; the loudest signal the
buzzer can be sent, a full-scale square at its resonance, is about -1 in
the band):

| Clip | As heard | Volume 15 | + `-sndgain 200` | + `-sndgain 400` |
|---|---|---|---|---|
| Firefight, PC speaker effects, 2-5 kHz | -10.8 | -8.5 | -7.1 | -6.4 |
| E1M1, OPL drive 800, 2-5 kHz | -14.2 | -12.5 | -9.5 | -7.8 |
| E1M1, pulse, 2-5 kHz | -17.1 | | -9.5 | -7.6 |

- **The lab had no loudness round, and every clip ran at the game's default
  volume, 8 of 15.** This port never reads a configuration file
  (`LoadDefaultCollection` is under `#if ORIGCODE`), so the game also starts
  at 8 every time, whatever was set in its menu the time before.
- The output stage ran at `-sndgain 100` with no AGC. `pwmplay` runs at 200%
  into its soft clip with AGC up to x16: the stock player sits at the
  ceiling all the time, we did not. (An AGC adds nothing here: after the
  +12 dB boost the peaks are at full scale already, it is the RMS that is
  low. Gain into the clipper is what raises it.)
- The Pager has a system volume (`system.@pager[0].volume`, 100 = maximum,
  and `/sys/class/leds/buzzer/volume`); it is at 100. `pwmplay -g` is its
  only level control. Nothing was turned down anywhere.
- Available: about 4 dB on effects, 6-10 dB on music, which puts both
  within about 6 dB of the loudest tone the buzzer can make. Past that it
  is the buzzer.
- Shaping matters if the buzzer is as narrow as assumed: without the
  high-pass and boost the same loud mix has 7 dB less in the 2-5 kHz band
  (and 1 dB more overall). Where the peak really is (2.7 or 4 kHz) was
  still open at this point and turned out to be worth more than all of the
  above: see 18.9, which supersedes the figures in this table.

Done about it:

- `-gamevol N` in the game (`d_main.c`): start with both sliders at N. The
  default is still 8 until a setup is chosen; on this buzzer it should
  become 15. Same option in `sndlab`, which scales a scene's volumes as the
  game would. Demos unaffected (DEMO1 5026 tics; trace without the option
  identical).
- `sndlab -beeps HZ COUNT MS` (and `-square`): full-scale test beeps.
- The Sound Lab is now a second, short set of rounds on top of the first
  picks (the first set's generator was not kept). After the
  measurements of 18.9 its rounds are: how loud (as before / boost moved to
  4.2 kHz / plus volume 15 / plus 18 dB boost and 2x drive); effects kind
  again (PC speaker / digital / both); music instrument again (OPL / OPL an
  octave up / pulse 2 voices / pulse 3 voices and drums); and, for a fight
  with music, music stays up / drops to a quarter / stops for effects / no
  music.
- DOOM Snd payloads are now: 1 Loud (`-sndres 4200 -gamevol 15`, music
  ducked to 25%), 2 Loud FX (no music), 3 Picks, 4 Before.

On one buzzer, effects and music cannot both be loud at the same moment:
after the output clipper whichever is larger wins and the other is reduced
to a modulation of it. Hence ducking as the candidate fix (music at full
level between effects, out of the way during them), and "no music" as an
honest option in the last round.

### 18.9 The buzzer, measured with a microphone (2026-11-28)

With the Pager lying next to the laptop (one unit, one position, the
laptop's internal microphone; the recordings and tables stayed on that
machine, in the untracked `build/sound-work/buzzer/`).

**Frequency response** (`tools/measure-buzzer.sh`, sine steps straight to
the PCM device):

| Tone | Level, half scale | |
|---|---|---|
| 500-900 Hz | in the room noise | does not come out |
| 1.0-1.2 kHz | -39 .. -41 dB | barely |
| 1.4-1.5 kHz | -31 .. -24 dB | |
| 1.7-3.0 kHz | -19 .. -23 dB | a flat stretch |
| 3.4 kHz | -15 dB | |
| 3.7 kHz | -11 dB | |
| **4.1-4.5 kHz** | **0 .. -3 dB** | the resonance |
| 5.0 kHz | -14 dB | |
| 5.5-6.1 kHz | -17 dB | |
| 7.5 kHz | -28 dB | |

- **The buzzer resonates at about 4.2 kHz, some 20 dB above the stretch
  below it.** At 2.7 kHz, where `pwmplay` and the game put their boost, it
  is 23 dB down.
- The resonance is not linear. A finer sweep at quarter and at full scale:
  away from the peak 12 dB more drive gives 12 dB more sound, at the peak
  (4.1-4.6 kHz) only 3-8 dB, and at full scale the top is flat from 3.7 to
  4.4 kHz. Quarter scale at the resonance is already within about 6 dB of
  everything the buzzer has.
- A stream that is open and silent adds nothing audible in the band.

**Real clips** (`tools/buzzer-compare.sh`, 5 s each, loudness at the
microphone in LUFS; 10 LU is about twice as loud):

| Firefight, PC speaker effects | LUFS |
|---|---|
| As first heard (boost at 2.7 kHz, volume 8) | -48.6 |
| Volume 15, `-sndgain 400`, boost still at 2.7 kHz | -45.4 |
| The same with no shaping at all | -47.9 |
| Boost at 4.2 kHz, volume 8 | -42.1 |
| Boost at 4.2 kHz, volume 15 | -40.0 |
| ... and `-sndgain 200` / `400` | -39.3 / -39.0 |
| ... and `-sndboost 18` / `24` (with `-sndgain 400`) | -37.5 / -37.1 |
| Digital effects: as first heard / 4.2 kHz, loud | -49.5 / -39.6 |

| E1M1 | LUFS |
|---|---|
| OPL as first heard / loud at 2.7 kHz / loud at 4.2 kHz | -55.2 / -45.6 / -40.7 |
| Pulse as first heard / loud at 4.2 kHz | -54.2 / -39.1 |

| Reference | LUFS |
|---|---|
| Steady full-scale tone at 4.2 kHz (the ceiling) | -33.9 |
| The Pager's boot ringtone, through the UI | -43.6 |

- **Moving the boost to the resonance is the fix**: +6.5 LU by itself, +10
  with the volume at 15 for effects, +15 for music. Turning everything up
  with the boost left at 2.7 kHz gave 3.
- With the boost in place, driving the output harder is worth under 1 LU
  (the buzzer saturates there), so the harsh 4x drive is not needed.
- The game then plays about 4 LU louder than the Pager's own boot jingle,
  and within about 6 of a steady tone at the resonance. There is no more.
- In every recording, including the ones as first heard, most of what
  arrived was in the 3.6-4.6 kHz band. At full loudness this buzzer is a
  one-note instrument: what is heard of any sound is its energy near
  4.2 kHz. The alternative, an even response over the flat stretch with the
  resonance notched out, would be tuneful and 20 dB quieter.

Not done yet: `-sndres` still defaults to 2700 in the code (the lab and the
DOOM Snd payloads pass 4200), pending a listen. `pwmplay -e 4200` should
help the stock player the same way; not tried.

### 18.10 Second listening: "pretty rough ... very tinny, distorted in some parts" (2026-11-28)

That was the verdict on "DOOM Snd 1 Loud" in the game (boost at 4.2 kHz,
volume 15, OPL music at `-musdrive 800`); the four-round lab of 18.8/18.9
was not run. Two separate things were wrong with it, and both were mine:

- **Distorted.** `-musdrive 800` was picked in the first lab at volume 8.
  The game's music volume went into the OPL chip, ahead of the music's
  clipper, so raising the volume to 15 drove the clipper 2.8 times harder:
  of the samples of E1M1, 12.7% were clipped in the clip that was picked
  and **51%** in the game (crest factor 2.7 dB: close to a square wave, and
  with several voices that is intermodulation, not timbre).
- **Tinny.** The boost at 4.2 kHz sits on top of a resonance that is
  already 20 dB proud. Measured (18.9), the resonance band stood 15 dB above
  the stretch below it, against 4 dB in the first setup.

**What changed in the code** (`i_pagersound.c`, uncommitted):

- The game's music volume now comes **after** the clipper for OPL (the chip
  always plays at full volume; `music_mix` scales). The slider changes how
  loud the music is, not how hard it clips: 14.0% of E1M1 clipped at volume
  2, 8 and 15 alike. The OPL default `-musdrive` went from 400 to 300,
  which is what the first lab's pick (800 at volume 8) comes to.
- `-mushpf <hz>` (default 0 = off): a high-pass before the music's clipper.
  Most of the level of a song is bass the buzzer cannot play, and it is
  what the clipper was flattening. With it gone, the same predicted
  loudness needs a tenth of the clipping (E1M1, 5 s, boost at 4.2 kHz:
  -44.9 LUFS with 37.8% clipped at `-musdrive 600`; -44.8 with 4.0% at
  `-mushpf 1200 -musdrive 600`). What is lost is the fuzz the clipper made
  of the bass line; whether that is missed is for the ear.
- `-sndlog` reports how much was flattened: `music clipped N% | output
  limited N%`, in `/tmp/doom-snd.log` and at shutdown.
- With no new option the pulse path is still byte-identical to the
  reference module (four scenes).

**A model of the buzzer** (`tools/buzzer-model.sh`), so that setups can be
compared without the Pager: the rendered WAV is passed through the
small-signal response (the quarter-scale sweep of 18.9, joined to the wide
one), and the resonance band is then compressed the way the recordings
showed (its level stops rising about 8 dB above what a firefight at volume
8 reaches). For the 17 clips recorded on 2026-11-28 its predicted loudness
is within 1.2 LU of the measured one. That is a fit to those same clips,
one unit in one position: good for ranking, to be re-checked with the
microphone before anything is quoted as measured. "Shrill" below is the
predicted level of the resonance band minus that of the stretch under it
(predicted within about 3 dB of measured, worse for the loudest clips).

Where the boost sits is the one knob that matters; the stretch below the
resonance is at about the same level in every loud setup, and the boost
decides how much resonance is added on top. Predicted, volume 15, PC
speaker effects, OPL music with `-mushpf 1000 -musdrive 600`:

| Boost (+12 dB at) | Firefight LUFS | E1M1 LUFS | Shrill | |
|---|---|---|---|---|
| 2.7 kHz | -47.7 | -49.1 | 5 | "Full" |
| 3.4 kHz | -44.1 | -46.3 | 10-11 | "Middle" |
| 4.2 kHz | -40.5 | -42.9 | 16-18 | "Loud" |
| (as first heard, measured) | -48.6 | -55.2 | 4 | |
| (Snd 1 of 18.9, predicted) | -40.5 | -43.5 | 18-19 | music 51% clipped |

At equal tone the pulse synth is about 1 LU louder than this OPL setup and
clips nothing; OPL with the old clipper arrangement (`-musdrive 300`, no
high-pass) is 3 LU quieter.

**On the Pager now** (`tools/make-sound-lab.sh`, lab version L4, which
replaces the generator of the second set):

- DOOM Sound Lab, four rounds: tone (the three boosts above), effects kind,
  music (OPL bass filtered / OPL fuzzy bass / pulse 2 voices / pulse 3 +
  drums), music with effects.
- DOOM Snd 1 Middle, 2 Loud, 3 Full (all OPL bass filtered, music ducking
  to 25%), 4 Pulse (middle tone), 5 Picks (the lab's; picks of earlier
  lab versions are ignored, as they were made for the old gain structure).
- A silent run on the device (`-sndgain 0`, 6 s of the fight with music):
  no underruns; mixer 260 ms CPU with OPL, 153 ms with the pulse synth.
  The new game binary itself has only been run in emulation.

Not done: defaults for `-sndres`, the start volume and the music synth
still wait for a pick; the pre-clipper high-pass is not offered for the
digital effects (`-sndfx split` is the nearest thing).

### 18.11 Third listening: "not in love with any of the music solutions" (2026-11-28)

On DOOM Snd 1-4 of 18.10, in the game: pulse "sounds clear, but I can
imagine it gets old fast"; Full "sounds okay but I have to put my ear close
to the pager to really hear it well"; "maybe SFX only is the best
solution?". And a question: does turning the music down in the Options menu
free the CPU it uses?

**It did not.** The game does not pause a song at volume 0, and the module
went on synthesising it and kept the stream open (one driver interrupt per
sample). Now it does free it: with the music volume at 0 (or `-musgain 0`)
`music_mix` does not run the synth, the song waits where it is, and the
mixer sleeps and releases the stream between effects; raising the volume
wakes it. The effects volume never mattered: effects cost only while they
sound.

What music costs, from the user's own runs (`/tmp/doom-snd-N.log`) and
three muted 10 s runs on the device:

| | Mixer thread | Stream open |
|---|---|---|
| OPL music, in the game (32 s) | 5.9% of the CPU | all the time |
| Pulse music, in the game (83 s) | 2.8% | all the time |
| OPL, muted run, volume left up (10 s) | 4.0% | 9 s |
| OPL, the same with 4 s at volume 0 | 2.4% | 5 s, in two streams |
| Effects only, a firefight (10 s) | 1.4% | 6 s, in nine streams |

The open stream adds roughly 2% of interrupt time (read as 1.5-2.0% over
10 s; noisy). Frame rate in the four game runs: 24.3-24.4 fps with OPL,
24.8 with the pulse synth; the panel allows about 25, so effects only can
win half a frame per second at most.

On the Pager now: DOOM Snd 1 FX Middle, 2 FX Loud, 3 FX Digital (middle
tone, DOOM's own samples, not the PC speaker ones), 4 Music (pulse, middle
tone, as the reference), 5 Picks. Predicted loudness of the effects:
-44.1, -40.5, -43.8 LUFS. The lab is unchanged; its "no music" option now
really stops the synth.

---

## 19. Audit before committing (2026-11-29)

Everything since the branch cleanup of 17.10 (the sound module and its
music, the HUD and sky defaults, the Pager extras, and the tools for all
of it) was read once more before it was committed: three independent
reviews (sound module; extras, sky and HUD; scripts), builds with extra
warnings, and the tests below. No review found a crash, a hang, a demo or
net desync, or a change in behaviour with every new option off. What they
did find, and what was done:

**Sound (`i_pagersound.c`, `opl_pager.c`)**

| Found | Done |
|---|---|
| A sound of 65536 samples or more never ended: the 16.16 position wrapped and the first six seconds looped (PWADs only; the longest in the WADs on hand is DSBOSSIT, 57032) | The position now counts from a base that moves up every period. A 100000-sample test sound looped before and ends at 9 s now |
| OPL: a callback ran up to a frame late and timed its follow-up from then, so every event slowed the song a little and the tracks of a multi-track MIDI (Sigil) drifted apart (20-45 ms over one pass of most Sigil songs at 16 kHz, by a reviewer's model of the scheduling; not measured) | Follow-ups are timed from when the callback was due. Measured on E1M1: about 0.1% faster than before (1 ms a second), the lateness it no longer adds up |
| `pow()` in the mixer thread for every note of a pitch-bend sweep (soft float) | A table built at start-up; same values |
| `-mussynth opl` falling back to the pulse synth (no GENMIDI) kept OPL's `-musdrive 300` | Falls back to the pulse default; a GENMIDI lump that is too short also falls back |
| `-nosfx` silenced the music too (the stream belongs to the effects module) | The music module brings the stream up itself in that case |
| A high-pass cutoff at half the rate (`-sndrate 8000 -sndhpf 4000`) passes nothing; automatic gain times `-sndgain` could wrap a sample round; `-sndgain -sndlog` meant gain 0 | Cutoffs are held to 40% of the rate; the product is limited before it is narrowed; a value that is not a number leaves the default and says so |
| A MIDI file with a time division of 0 divides by zero in the player | Refused when it is registered |
| Comments: the resonance figures from before the measurement, a release time that was true at 11025 Hz, which synth has the volume ahead of its clipper | Corrected |

Left as they are: what the mixer times in periods or samples (the pulse
voices' decay, the ducking's recovery, the automatic gain) runs faster as
`-sndrate` goes up, which the file's header now says. And the imported
player's release tails are finished at the start of the next song rather
than during the silence, since the chip is only run while a song plays.

The imported files were compared with Chocolate Doom at commit 5e162ed7:
`dbopl.[ch]`, `opl_queue.[ch]`, `opl.h` and `midifile.h` are identical;
`midifile.c` has six lines of byte swapping and `i_oplmusic.c` fifteen
lines (the driver version enum, the transpose, the sample rate left to
the mixer).

**Extras, sky, HUD**

| Found | Done |
|---|---|
| Reload on death took "the last save made or loaded", which could be one from an earlier level or another game (autosave switched on in mid-level, or an autosave that failed) | The save is forgotten when a level is set up; only one made or loaded in the level counts |
| The two-second guard against a save that cannot be survived measured from the load to the press of Use, not to the death | It measures how long the player lived after the load |
| An autosave that could not be written whole (full card) replaced the good one and would have ended the game on the next death | A save with a write error is dropped ("SAVE FAILED" / "AUTOSAVE FAILED"); this holds for saves from the menu too |
| Auto use: the press lands a tic or two after the look, so a turn in between could put it on the line next door, an exit switch included | Nothing is pressed while an exit switch is within twice the reach of Use (four times in a net game) |
| Auto use: two net players at one door open and shut it on each other for ever | Each waits a different time before trying again |
| Auto use: opening the menu or the map made a repeatable switch be pressed again | Only leaving the level or dying forgets the switch |
| Crosshair in target mode left `attackrange` changed, which a later puff of smoke reads | Put back; and target mode is single player only |
| A game killed or crashed in mid-rumble left the motor on (`_exit` in the signal handler skips the exit handlers) | The signal handler resets motor and lights |
| Function header comments left above the wrong function by the new code | Moved |

Accepted: a player who dies between an auto-use look and its press is
brought back by that press at once.

**Scripts**

| Found | Done |
|---|---|
| `record-buzzer.sh`: under `set -e` a failing `kill` in the exit trap ended it before the microphone volume was put back; it played on the Pager even when the recording had not started | The volume goes back first and nothing in the trap can stop the rest; no recording, no noise. Checked with stand-ins for `pactl`, `pw-record` and `ssh` |
| "Is DOOM running" looked for `./doomgeneric` in a `ps` that cuts lines at 78 columns: it missed the WAD payloads (started by full path) and the DOOM Snd binary | One pattern in `tools/pager-lib.sh`, by binary name and over `ps w`, also finding a lab payload on its opening screen |
| Game payloads restarted the Pager's services only if the script reached its end | An exit trap does it, with the motor and the lights; one block for both generators. Checked in a container with stand-in services: game quits, game crashes, script gets TERM or HUP |
| Installers overwrote `payload.sh` in place (under a payload waiting on its opening screen) and said "files only" while removing dropped variants | Every file is copied under another name and renamed; the header says what is removed, and only folders named as the tool names them are |
| `build-pgo-emu.sh` hid build failures and could pass off an older binary as its result | Stops at the first failure and removes old outputs first; `HIRES=0` gets names of its own |
| `make-sound-lab.sh` and `build-sndlab.sh ref` needed files that only existed in the untracked `build/` | The scenes are in `tools/sound-scenes/`; the reference build takes the old file as an argument |
| `compare-builds.py` called a test "ok" when both builds had crashed after the same frames | Every frame asked for must be there; `--opts` for comparing across a changed default |
| `buzzer-response.py` on a silent recording, `sndtrace2script.py` (a stopped song kept playing in the scene; `--busiest` on a trace without effects), `make-screenshots.py` (pointed at a log it had deleted) | Fixed |
| The display variants (Labs 1-11) had changed look with the new defaults | They pass `-sbar stretch -sky vanilla`, as does the benchmark, which also times the defaults |

**Tests after the fixes**

- The new files compile without a warning under `-Wall -Wextra -Wshadow
  -Wformat=2 -Wstrict-prototypes -Wmissing-prototypes`, and the changed
  files with none they did not have before. The tree also builds with
  `NO_PAGER_SOUND=1` and with `HIRES=0`.
- With `-sbar stretch -sky vanilla`, the tree draws the same frames as the
  last commit before this work: all 132 of `tools/compare-builds.py`
  (three demos, interpolated playback, screen sizes, automap, menu, blit
  options).
- The sound module's default output is byte-identical to the module from
  before the rework on five scenes (`combat`, `solo`, `mix`, `music-e1m1`,
  `torture`).
- The extras: 17.13.

**Not tested:** the fixed build and the regenerated payloads on the Pager.

---

## 20. Regression tests (2026-12-06)

Until now each round of work was checked with what was at hand:
`tools/compare-builds.py`, a one-off script for the audit, the sound
scenes. `tests/run` replaces that with one command that builds the engine
as it is in the working tree and runs it under emulation through 89
situations (157 with `--asan`), in about two minutes of building and half a
minute of running. How to use it, what each case is and how to add one:
`tests/README.md`. What follows is what it measures now and what building
it turned up.

### 20.1 How it works

- The test backend (`HEADLESS=1`) got four options: `-hash` (a checksum of
  the play simulation and one chained over every frame, every 35 tics),
  `-stats` (the fullest the renderer's fixed tables were, the least free
  zone memory, free memory at each level start), `-marks` (a marker system
  call at the start and end of each frame) and `-monkey SEED` (random but
  repeatable input).
- A QEMU plugin (`tests/emu/insncount.c`) counts instructions between the
  markers, and can model the first-level caches. qemu-user 7.2,
  `-cpu 24KEc`, in the podman image `pager-test`.
- References are in `tests/golden/`: per case the checksums, the statistics
  and the sha256 of chosen frames; the frames themselves as PNG (76, 2.4 MB
  with everything else).
- `--asan`: the same source built for the host with the address sanitizer
  and a malloc-backed zone (`make HOST=1 HEADLESS=1 SANITIZE=address`).
  Each case of the default build is run on it too and has to give the same
  game state and the same frames as the MIPS build.

### 20.2 The baseline

Instructions per frame, timedemo, default options (HUD, linear sky, 480x222
unless said):

| | mean | 95th pct | worst |
|---|---|---|---|
| DEMO1 | 2,036,212 | 2,331,059 | 2,840,067 |
| DEMO2 | 2,001,086 | 2,268,599 | 2,543,691 |
| DEMO3 | 2,036,496 | 2,408,055 | 2,862,681 |
| DEMO3, status bar and DOOM's sky | 1,902,491 | 2,257,225 | 2,691,131 |
| DEMO3, 320x200 build | 1,761,558 | 2,062,399 | 2,611,752 |
| DEMO3 played at 25 frames a second, interpolating | 2,062,765 | 2,446,815 | 2,863,857 |

- Of a frame, the conversion to the panel's format is 582,347 instructions
  at 480x222 (29 %) and 726,403 at 320x200 stretched (41 %). The game alone,
  nothing drawn: 59,123 per tic (3 %).
- Cache model on DEMO3 (32 KB data, 64 KB instructions, 4-way, 32-byte
  lines: assumed, not read off the device): 23,041 data misses and 647
  instruction misses per frame.
- From launch to the first frame: 18.4 million instructions.
- The sound module, per second of audio: 3.9 to 6.5 million with the pulse
  music, 14.6 million with the software OPL2.
- Device binary: 930,064 bytes.

These are counts, not times. They say whether a change makes the game do
more or less work; what a frame takes on the Pager also depends on what
kind of instructions they are, on the caches and on the panel driver, none
of which a count sees. The cache model's miss count for instructions moved
by 2 % from a change that added no code that runs in that case (a flush
after a print that the case does not make): layout, which is real on the
device as well but not something this model predicts.

### 20.3 What the address sanitizer found

All four are in the original game; the first three were fixed, the fourth
is two known reports.

| Found | Done |
|---|---|
| `P_RunThinkers` freed a thinker and then read its `next` pointer out of the freed block | The pointer is read first, as in Chocolate Doom. Same game; 0.36 % fewer instructions per tic of game logic |
| `R_RenderSegLoop` indexed `finetangent` with 4096, one past its end, for a wall all but edge-on (found in DEMO1 of plutonia.wad) | The index is wrapped: the table is one period of the tangent. No frame of any demo or random run changed; the instruction count is the same to the instruction |
| The first screen wipe started from the screen buffer before anything was drawn into it | The buffer is cleared when allocated. No change on the Pager, where that memory happened to be zero |
| The column drawers read up to 127 bytes past the end of a patch or composite texture (`(frac>>16)&127` whatever the height; a sprite's first row rounding to -1 gives 127) | Not changed in the game. Test builds put 128 zeroed bytes behind each lump and composite (`LUMP_SLACK`), so that the sanitizer can tell this from a real overrun and test pictures do not depend on the allocator |
| `P_ZMovement` and `P_DeathThink` follow `target` and `attacker` to a thing that has been removed | Left: the game has always done this, and with the zone the old block is still readable. Listed as known in the tests |

The fourth shows on the Pager: with and without the slack, the MIPS test
build of DEMO3 differs in 25 pixels over 9 of its 2134 frames, a run of one
to seven pixels along the top of a small sprite, in whatever colour the
byte behind the lump maps to. A fix in the game (keeping the row inside
the post in `R_DrawMaskedColumn`) would change pictures and has not been
tried.

### 20.4 Does it catch anything?

Six deliberately broken builds, each caught by the part meant for it: a
change in movement (state checksums of every demo, from the first
checkpoint), a change in wall lighting (pictures only, with diff images), a
4 % slowdown (the 2 % gate on instructions per frame), a crash, a 10 KB
leak per level (`levels`: free memory on the third visit against the
second), and a read one element past an array (only the sanitizer build).
The table is in `tests/README.md`.

### 20.5 Not covered

The panel driver, buttons, motor and lights themselves (the device backend
is compiled, never run); sound within the game (the module is tested on its
own through `sndlab`); network play; anything to do with time on the real
CPU; the payload scripts.

### 20.6 The add-on WADs and the renderer's tables (2026-12-06)

`-sweep` in the test backend sets the camera down where each thing of a
level stands and looks eight ways from each. Over all 180 maps that
`install-wads.sh` installs, at 480 columns, the most each set asked for:

| set | visplanes | drawsegs | vissprites | largest save at a level's start |
|---|---|---|---|---|
| DOOM (doom.wad) | 127 | 302 | 168 | 98 KB |
| DOOM II | 99 | 210 | 266 | 98 KB |
| TNT | 203 | 302 | 186 | 147 KB |
| Plutonia | 137 | 291 | 162 | 131 KB |
| Master Levels | 179 | 273 | 293 | 170 KB |
| No Rest for the Living | 388 | 1044 | 169 | 169 KB |
| SIGIL | 591 | 1777 | 132 | 190 KB |
| SIGIL II | 503 | 1235 | 184 | 218 KB |
| the tables before | 512 | 512 | 256 | 180 KB (vanilla's limit) |
| the tables now | 1024 | 4096 | 512 | no limit |

With the old tables SIGIL, SIGIL II and No Rest for the Living lost walls
on 14 maps between them (a wall that finds the drawseg table full is not
drawn), SIGIL's sixth map could run out of visplanes, and a save on three
maps ended the game with "Savegame buffer overrun". The larger tables cost
690 KB of zeroed memory and 0.04 % more instructions a frame.

SIGIL II also needs `-merge` (it adds a flat and patches; with `-file`
the engine crashes loading the first map) and, the engine having no
UMAPINFO, a converted WAD: `tools/make-sigil2-compat.py` puts it in the
place of Episode 1, the one episode whose secret level leads back to map
4 as SIGIL II's does. In the Episode 3 slot the secret level leads on to
map 7 and maps 4 to 6 are skipped. SIGIL II's four own demos play in step
on the converted WAD.

Not solved at that point (it is since: 20.7): No Rest for the Living plays
(title, intermission pictures and level names are its own, and it was played
on the Pager in January), but the engine has no rules for what happens
between its maps:
the secret exit of map 4 starts map 4 again (or leads to map 1 when the
game was started or loaded on map 4), DOOM II's story text follows map 6,
and after map 8 the game goes on to map 9 and DOOM II's map 10. The WAD's
own UMAPINFO says what should happen (`nextsecret`, `next`, `intertext`,
`endcast`); the engine does not read it. Also: level names on the
automap, par times and closing texts of SIGIL and SIGIL II are those of
the episodes they replace; SIGIL II's DEHACKED (the spider mastermind's
9000 hit points) is not read.

### 20.7 SIGIL, SIGIL II and No Rest for the Living as games of their own (2026-12-06)

The question was whether another port had solved what 20.6 leaves open, so
that the solution could be copied. What the ports do (sources read in
`build/refs/`, cloned that day):

| port | No Rest for the Living | SIGIL, SIGIL II |
|---|---|---|
| Chocolate Doom | nothing | nothing (the compat files exist for it) |
| ozkl/doomgeneric, fbDOOM | nothing | nothing |
| Crispy Doom (4556710) | its own mission, `pack_nerve`: rules in the engine | Episodes 5 and 6, `haved1e5` and `haved1e6`: rules in the engine |
| Woof | reads UMAPINFO | reads UMAPINFO (`g_umapinfo.c` and `m_scanner.c`, 2764 lines) |

Crispy Doom's way was taken: it is the same code base and the same licence
(GPL 2 or later), the rules are a few lines each in places this engine
already has, and three WADs do not need a parser of 2764 lines. What the
engine now does, each as Crispy Doom does it unless noted:

- **No Rest for the Living** is known by its file name: MAP01 and MAP09
  both come from a file called `nerve.wad` (any case). Then: the level
  names on the automap, par times (75 to 210 s), music and sky for each
  map, the secret exit of map 4 to map 9 and from there to map 5, no story
  text after map 6, the game's own text and the cast after map 8, no
  "entering" screen after map 8. The WAD's own UMAPINFO says the same,
  entry for entry (compared).
- **SIGIL and SIGIL II** are known by their lumps (`M_EPI5`, `E5M1`,
  `WILV40`; `M_EPI6`, `E6M1`, `WILV50`) on the Ultimate DOOM. Then: one or
  two more entries in the episode menu (SIGIL II alone is the fifth), level
  names, par times, the intermission pictures `SIGILINT` and `SIGILIN2`,
  the skies `SKY5_ZD` and `SKY6_ZD`, music `D_E5Mx` and `D_E6Mx`, the
  secret levels (E5M6 to E5M9 to E5M7, E6M3 to E6M9 to E6M4), no end of
  the level when a boss dies on map 8, the closing texts and the picture
  `SIGILEND`, the level cheat, and the 9000 hit points of the spider
  mastermind in Episode 6. (The par times and those hit points are also
  in the WADs' DEHACKED lumps, which this engine does not read; Crispy
  Doom has both in its code as well.)
- `-savedir`, as in Chocolate Doom, for the payloads (below).

The engine on a Pager may be older than the payloads that run it (they link
to the base payload's). So a payload looks at the engine when it starts:
the new one prints " SIGIL: Episode 5" and " SIGIL II: Episode 6" when it
finds the episodes, and those words are in its file for `grep` (busybox
`grep` takes a zero byte for a line's end, so a text in a binary is found).
`install-wads.sh` puts both forms into the payload, SIGIL as Episode 5 and
the `SIGIL_COMPAT` file for Episode 3, SIGIL II as Episode 6 and the copy
converted for Episode 1, and `deploy` says which the engine on the Pager
will play. A game saved in an episode's own form does not load in the
other (the maps are in other slots), so the own form saves in
`.savegame-episode5` and `.savegame-episode6`.

Tests: staging an exit near each start by patching the map, as the tour
does, kept failing on SIGIL's cramped starts, so the test backend got
`-leave N` (each level ends N tics after it starts; `-leavesecret M` for
the secret exit of map M) and prints a line for each part of a finale.
`wads-nerve-route`, `wads-sigil-e5-route` and `wads-sigil2-e6-route` play
all nine maps in order with the secret one, to the text and the cast or
picture; the sweeps of 20.6 run on both forms of SIGIL and SIGIL II. The
cost: 5.9 KB of file (0.6 %), and no change in instructions a frame
beyond the 0.04 % of 20.6. The suite as a whole: 294 cases.

Crispy Doom also has rules for the Master Levels (`pack_master`); they are
for another file than the one here, see 20.8.
Not on the Pager: all of this needs a new engine binary there.

### 20.8 UMAPINFO: the WADs describe themselves; the Master Levels (2026-12-06)

The question was what Woof does differently, whether that is the better
solution (no rules for single WADs), and the Master Levels were to play
properly.

**What Woof does.** It has no rule for any WAD. A WAD that puts maps into
the places of DOOM's says what is different about them in a text lump,
UMAPINFO (`map MAP05 { levelname = "..." next = "MAP09" ... }`), and Woof
reads that. Every add-on in `wads/` brings one:

| WAD | maps in its lump | what the lump says that DOOM's rules do not |
|---|---|---|
| nerve.wad | 9 | names, skies, music, par times, the secret exit 4 to 9 to 5, the text and the cast after map 8 |
| masterlevels.wad (2024, one file) | 21 | names with labels "Level N", three skies, music, the secret exit 18 to 21 to 19, the boss deaths of maps 19 and 20, no text after maps 6 and 11, the text and the cast after map 20 |
| SIGIL_V1_23.wad | 9 | Episode 5 in the menu, names, sky, music, the secret exit 6 to 9 to 7, the text and a picture after map 8 |
| sigil2.wad | 9 | Episode 6, as SIGIL; par times, no boss rule on map 8 |
| tnt.wad, plutonia.wad | 32 each | their own order and texts again, as the engine has them |

Crispy Doom's `pack_master` could not have been copied for the Master
Levels: its table is for the order of the PSN release (and for the twenty
separate files), not for the one file of 21 maps that the 2024 release
ships, whose order is in its lump and nowhere else.

**What was done.** `u_mapinfo.c` (917 lines, a scanner of its own; the
table of thing names for `bossaction` is Woof's) reads every UMAPINFO lump
in load order, and the game asks it at the places where it used to ask
itself: `G_DoLoadLevel` (sky), `S_Start` (music), `HU_Start` (title),
`G_DoCompleted` (the next map, par time), `G_WorldDone` and `f_finale.c`
(text and ending), `wi_stuff.c` (names and pictures of the tally),
`A_BossDeath` (boss actions), `m_menu.c` (episodes). What an entry means
is as in Woof: a map with an entry is followed by the map of the next
number unless the entry says otherwise or its place is one where DOOM
ends; a secret exit leads where the plain one does unless `nextsecret` is
given; there is a text between maps only where the entry gives one; and
where the entry says nothing about sky, music, par time, title or boss,
the engine's own rules hold, those of 20.7 included. Differences from
Woof, on purpose: an ending without a text of its own takes the text the
engine has for the place, or none (Woof: "The End"); DOOM II's texts wait
for a key and DOOM's for their time, as they always did; the author line
is not shown. `-nomapinfo` leaves the lumps unread.

A boss action (`bossaction = Fatso, 82, 666`, the Master Levels' map 19) is
a line special set off without a line. It goes through a stand-in line and
the game's two ways of setting off a special, the use and the walk-over,
with the restrictions on monsters lifted; teleports and the doors that
open the line's own sector or ask for a key are left out, and the switch
texture of a line that is not in the map is not changed.

**What still is a rule for one WAD, and why.**

| rule | why the lump does not do it |
|---|---|
| SIGIL's par times | not in its UMAPINFO but in its DEHACKED lump (`[PARS]`), and DEHACKED was not read then (it is since 20.9) |
| 9000 hit points for SIGIL II's last boss | DEHACKED as well |
| no boss rule on E5M8 | SIGIL's lump does not say `bossaction = clear` (SIGIL II's does) |
| the 128-row sky for SIGIL and SIGIL II | the lumps name skies of 240 rows (`SKY5`, `SKY6`), drawn for ports in which the player looks up; this renderer shows 128 rows from the top, which is the wrong part of them. Both WADs bring the 128-row picture too (`SKY5_ZD`, `SKY6_ZD`) |
| No Rest for the Living known by its file name | for a nerve.wad without the lump (the older releases) |
| all of 20.7 | for releases without the lump; `-nomapinfo` plays them, and the `-plain` tests do |

With and without the lump, No Rest for the Living is the same game (order,
skies, music, par times; the tests compare). SIGIL and SIGIL II differ in
two things after map 8, where the lump is followed: the tally is shown
(Crispy and vanilla go to the text at once), and the picture after the
text is the one the lump names (`CREDIT`), not `SIGILEND`. The Master
Levels show no par times: the WAD gives none and DOOM II's are for other
maps. The episodes of the menu come in load order, so with both SIGILs
loaded at once SIGIL II is listed first (`-merge` loads before `-file`);
the payloads load one each.

**Found on the way.**

- *Zone memory.* `W_CacheLumpNum(lump, PU_CACHE)` on a lump that other
  code holds with `PU_STATIC` makes the block purgeable for both; the zone
  took it, and the holder's `W_ReleaseLumpNum` crashed, on MIPS only and
  two maps later. The sanitizer build cannot show this (each block is a
  malloc there and nothing is purged). The pictures of the tally are
  loaded by its own load and unload pass.
- *The drawers and whole-program optimization.* After the new code the
  320x200 build needed 5.1 % more instructions a frame, the native build
  none, with the drawers' source untouched. The disassembly showed why:
  the column and span drawers used `dc_colormap[dc_source[...]]` on the
  globals, and since a pixel is written through a `byte *`, the compiler
  has to prove that the write cannot change those pointers before it may
  keep them in registers. Before, it kept one of the two and fetched the
  other again for every pixel; now it fetched both (21 loads for 7 stores
  in `R_DrawColumn`, before 14). What the proof depends on changes with
  code that has nothing to do with drawing. The drawers now copy the
  pointers to locals before the loop, in both resolutions: 2.9 % fewer
  instructions a frame at 320x200 than before any of this (1,761,558 to
  1,711,349), 3.7 to 4.0 % fewer at 480x222 (demo1: 2,036,212 to
  1,961,344), pictures identical. What exactly in the new code changed
  the compiler's mind was not pinned down. (Instruction counts, not
  times: the loads saved were of two words that are always in the cache,
  so the Pager gains less than the percentage.)
- *A build piped into `head`* dies in the link when the pipe closes and
  leaves an empty binary that make takes for current. Build logs go to a
  file.

**Tests.** The shareware maps with a lump of their own (`mapinfo`: label
and name, music, par time, both exits, a text after the secret exit and
none where cleared, the end without a tally, comments and an unknown
property), the same file with `-nomapinfo`, a lump that cannot be read
(said with its line, the game unchanged); the Master Levels' route through
all 21 maps with names, skies and music, the boss actions of maps 19 and
20 (`-massacre N`, `-sector N` in the test backend) and map 19 without the
lump; the routes of 20.7 with and without the lump; the fifth entry of the
episode menu both ways. The suite as a whole: 308 cases, all passing.

**Cost.** 18.2 KB of file (935,952 to 954,128 bytes, 1.9 %), most of it the
table of thing names and the parser. At the start 0.1 to 0.5 % more
instructions (the lumps are read once), per tic 0.11 %; per frame nothing
that can be told from the drawers' gain above. All of this is in the
emulator: nothing was put on the Pager, where it needs a new engine
binary.

### 20.9 DEHACKED lumps (2026-12-07)

20.8 left two rules that a UMAPINFO lump cannot replace because the WADs
say those things in a second lump, DEHACKED: SIGIL's par times and the
9000 hit points of SIGIL II's last boss. The question was whether reading
that lump needs a parser of 3000 lines, and whose to copy, Woof's or
Chocolate Doom's.

**They are one reader.** Woof's files carry Simon Howard's header: it is
Chocolate Doom's reader (15 files, 3,160 lines), extended in 2025 to 21
files and 4,427 lines for what Boom, MBF, MBF21 and DSDHacked added. Most
of what it adds needs an engine that has those things (code pointers this
engine lacks, tables of states and things that grow). Crispy Doom's is
Chocolate Doom's as well, plus the parts of Boom's form of a patch (BEX)
that a vanilla engine can use. And this engine comes from Chocolate Doom:
its text goes through `DEH_String` at 217 places and three of the
reader's headers were in the tree, with the feature switched off and the
`.c` files left out. So nothing had to be written, and Chocolate Doom's is
the one that fits.

**What was taken.**

- Chocolate Doom's reader (a2dfd51), nine of its files unchanged: things,
  frames, pointers, weapons, ammo, sounds, cheats, misc, text, `[STRINGS]`.
  Adapted where this engine is older: `lumpinfo` is an array of structs,
  `fopen`, no directory of patches to load by itself, `DEH_String` returns
  a plain pointer.
- From Crispy Doom (4556710), what BEX patches need: `[PARS]`
  (`deh_bexpars.c`), `[CODEPTR]` (`deh_bexptr.c`, its table cut to the 74
  pointers this engine has), the names of the flags in `Bits =` (as a
  number such a line reads as 0, which makes the thing a ghost), a patch
  without DeHackEd's first line, a section in brackets that goes on after
  an empty line, the names of `[STRINGS]` in any case.
- Every lump named DEHACKED is read, in load order, without being asked
  for (as Crispy Doom and Woof do; Chocolate Doom wants `-dehlump`), with
  long texts and `[STRINGS]` allowed. `-nodehlump` leaves them unread,
  `-deh FILE` reads a file. `DEHACKED=0` builds the engine without any of
  it.
- A par time is taken from UMAPINFO first, then from `[PARS]`, then from
  the engine's tables.

The files in `wads/` that have the lump:

| file | its patch |
|---|---|
| SIGIL_V1_23.wad (Episode 5) | `[PARS]`: nine par times |
| sigil2.wad (Episode 6) | Thing 20, the spider mastermind: 9000 hit points; `[PARS]` |
| sigil.wad (the compat file, Episode 3) | `[CODEPTR] FRAME 631 = NULL`: the spider mastermind's death ends nothing; `[PARS]`; `[STRINGS]`: the nine level names and Episode 3's closing text |
| SIGIL II converted (Episode 1) | as sigil2.wad, with the par times moved by the converter |

**What it does to the two rules.** Less than hoped. SIGIL's par times now
come from its patch, and the table in the engine is the same nine numbers,
for a file without the lump. The 9000 hit points come from the patch too,
but the patch gives them to every spider mastermind, Episode 3's and 4's
included, so the rule stays for the other half of what it does: 3000
outside Episode 6 (Crispy Doom has the same rule beside its reader). On
screen nothing changes for the files that the payloads play with this
engine. What does change is the compat file of SIGIL, should it be played
on this engine: its level names, par times, closing text, and no end of
the level when the spider mastermind dies.

**Not understood**, and said as a warning where it comes up: states and
things beyond DOOM's own (DEHEXTRA, DSDHacked), the code pointers and
flags of MBF and MBF21, the sections `[SPRITES]`, `[SOUNDS]`, `[MUSIC]`
and `[HELPER]`. A sound effect renamed by a text replacement does not
reach the Pager's sound module, which does not ask. A net game is not
told what patches each side has loaded (the checksum is left empty, as
before): both sides have to load the same WADs.

**Tests.** A patch of our own on the shareware game (`dehacked`: a
thing's hit points, the player's start, a text replaced by length,
`[PARS]`, `[STRINGS]`), one in BEX form without the header (`dehacked-bex`:
par times on both sides of an empty line, flags by name, a code pointer
taken away, an unknown field and an unknown pointer warned about), both
with `-nodehlump`, both lumps together (UMAPINFO's par time wins); SIGIL
II's boss in Episodes 6 and 3; the compat SIGIL with and without its
patch. The `-plain` cases of 20.8 now leave both lumps unread. The test
backend prints a thing's hit points and flags, what the player has, and
whether a state has an action (`-thing N`, `-state N`). 318 cases, all
passing; the new ones also in the sanitizer build.

**Cost.** 42.2 KB of file (954,032 bytes without, 996,256 with: 4.4 %),
most of it tables of names, and 4.5 KB of zeroed memory. 0.6 % more
instructions at the start; per frame and per tic within 0.15 % either
way, which is what any change to the layout of the code does. In the
emulator only.

---

## 21. Music as a setting; auto use and autosave on (2026-12-11)

Asked for before the release: "enable autouse by default, as well as
autosave", and for the music, "disable the music by default but add an
option in the pager options to enable the various different experimental
modes we have been testing".

### 21.1 What changed

- `-autouse` and `-autosave` start as 1.
- A setting of the Pager extras, `-music <0-4>`, "MUSIC" on the page:

  | | on the page | what it is | as options |
  |---|---|---|---|
  | 0 | OFF | no song is started (the default) | |
  | 1 | PULSE | two square-wave voices | `-mussynth pulse -mustranspose 24 -mushpf 0 -musdrive 100 -musvoices 2 -musdrums 0` |
  | 2 | PULSE+DRUMS | three, and noise for drums | the same with `-musvoices 3 -musdrums 1` |
  | 3 | OPL | the bass filtered out ahead of the clipper | `-mussynth opl -mustranspose 0 -mushpf 1000 -musdrive 600` |
  | 4 | OPL FUZZ | the bass left to the clipper | `-mussynth opl -mustranspose 0 -mushpf 0 -musdrive 300` |

  These are the four of the lab's music round (18.10), each with
  `-musduck 25`, which is how the DOOM Snd payloads played music in the
  game. An option given on the command line stays as given in every setup.
  (Since 21.6 there are seven, and OPL and OPL FUZZ are 6 and 7.)
- The payloads no longer pass `-nomusic`: with it there is no music module
  for the setting to switch.

### 21.2 How a setup is changed while a song plays

The synth used to be fixed when the game started, and the game's handle
for a song was whatever that synth made of it. Now the handle is a copy of
the lump, and the OPL player's reading of it is made when the song starts
there and dropped when it stops. A change of setup stops the song, sets
the values, and starts the song again from its beginning. The OPL player
is set up the first time it is wanted (0.2 s on the Pager, 18.5) and stays
until the game ends. With no music nothing is synthesised and the stream
closes between effects, as with the volume at 0 (18.11).

The tools are not affected: where `I_PagerSound_SetMusic` is never
called, music plays as the options say. `sndlab` has `-music N` and a
scene line `musicmode N` to do what the game does.

### 21.3 Checked, under emulation

- **Nothing changed for what was there.** Three scenes (effects over music,
  the E1M1 music, the one that pauses and stops), each in six sets of
  options (the default, `-mussynth opl`, and the lab's four): all 18
  files are byte for byte those of the released engine.
- **Each setup is its options.** `-music 1` to `4` give the same file as the
  option sets in the table, and `-music 0` the same as `-musgain 0`, on
  each of the three scenes (15 files).
- **A setup chosen in mid-song sounds as from a start.** From no music,
  each of the four gives, from the moment of the change, exactly the
  samples of a run started in that setup.
- **OPL a second time** is not sample for sample the first (correlation
  0.974). The released engine does the same when a song is stopped and
  started again, with the same figure: it is the state the chip and the
  player keep, not the change of setup.
- **The sanitizers** (address and undefined behaviour, `sndlab` built for
  the host, the scenes above and `music-setups`): nothing in the module.
  Six reports, all in `dbopl.c`, which this change does not touch, and
  all there with `-mussynth opl` alone, where no setup is chosen: two
  table offsets taken off a null pointer, two signed multiplications and
  two shifts that overflow `int`. Not looked into further.
- **Cost of the rework**: nothing per second of sound. (For a few hours
  the pulse voices' tables were computed at the start whichever synth
  played, 2.4 million instructions; see 21.5.)

In the suite: `snd-music-0` to `-4` against `snd-lab-*` (the same file),
`snd-setups` (the scene `music-setups`: every setup from silence and from
the others, under effects, while paused, between songs, with the volume at
0), and in the game `music-menu` (the page's row to the sound code and to
`extras.cfg`) and `music-kept` (a kept setup is what the next start
plays). The door and tour cases say `-autouse 0 -autosave 0` now and have
the results they had; the random-input cases follow the new defaults and
were recorded again.

### 21.4 Not checked

- **By ear, on the buzzer.** The change of setup in the game has not been
  heard on a Pager.
- **How loud it is.** The four setups were listened to in the DOOM Snd
  payloads, which also had the boost at 3.4 kHz, the volume sliders at 15,
  22050 Hz and PC speaker effects (18.10, 18.11). The release plays them
  with the module's defaults: the boost at 2.7 kHz and 16 kHz. That is the
  tone of "Full", of which it was said: "sounds okay but I have to put my
  ear close to the pager to really hear it well". The music slider now
  starts at 15 (21.5); the tone is still to be chosen (18.11).
- The cost figures of 18.11 are for 22050 Hz as well.

---

### 21.5 The music slider at 15; off is off (2026-12-11)

"okay we should crank the music slider then if it's quiet by default,
right? Also, when it's off make sure there is no music code running in
the background using cpu, and make sure when we turn it on then off it is
off still".

**The slider.** `musicVolume` starts at 15 (it was 8, DOOM's default); the
effects slider stays at 8. The volume is applied after the music's
clipper, so it changes how loud the music is and not how it sounds: in the
scene `mix` the music is clipped by 0, 0, 6.5 and 9.5 % in the four setups
at either volume, and the output limiter works on 17.5-17.8 % of samples
at 8 and 17.8-18.9 % at 15 (the effects alone: 18.0 %).

Predicted by `tools/buzzer-model.sh` (the E1M1 music alone, the module's
defaults; a model fitted to recordings of 2026-11-28, not a measurement):

| LUFS | slider at 8 | at 15 |
|---|---|---|
| Pulse | -54.9 | -50.5 |
| Pulse+Drums | -53.8 | -49.7 |
| OPL | -54.4 | -50.9 |
| OPL Fuzz | -59.2 | -54.5 |
| for comparison: a fire fight's effects, slider at 8 | -49.0 | |

So at 15 the music is about as loud as the effects, and steps back to a
quarter under them. It is still the tone that was called quiet: "Full" in
18.10 had music at -49.1 by the same model. More than this needs the boost
moved up towards the resonance, which changes the effects as well and is
the choice still open in 18.11.

**Off.** What the code did already: with no song playing `pulse_render`
and `opl_render` returned at once, the mixer found nothing audible, let
the stream close and slept until woken. Changed now, so that it can be
said without an "almost":

- `music_mix` returns at its first line while no song plays (it cleared a
  buffer of 512 bytes first, in the setups with ducking).
- Neither synth is set up before a song is to play in it. Since the
  rework (21.3) the pulse voices' tables of notes were made at the start,
  before the setting is read: 3.1 million instructions that a start with
  music off no longer spends (the effects-only cases of the suite, which
  have no music either, cost 5 % less for it). The OPL player was set up
  only when wanted from the beginning.
- `-sndlog` counts the periods for which a synth ran, and `sndlab
  -audible FILE` lists when the mixer had anything to do. `-sndtrace` has
  the music volume.

Under emulation, where `sndlab` renders every period whether or not there
is anything in it (instructions, counted by the suite's plugin):

| 8 s of ... | instructions |
|---|---|
| nothing, no song ever | 25,386,821 |
| silence after a pistol shot | 25,771,949 |
| silence after 2 s of OPL music, turned off | 25,774,173 |
| silence after 2 s of pulse music, turned off | 25,773,087 |

After music the mixer does what it does after any sound, to two
instructions a period (the 1.5 % over "nothing" is the output stage
working on its own remains, which the file renderer computes and the
device never does: there the thread sleeps). A song that starts while
music is off costs 107,757 instructions, once: the copy of its lump.

On the Pager, the real mixer thread, `sndlab` live with `-sndgain 0` (no
sound), the Pager's own interface running:

| Scene | Streams | Periods mixed | Synth periods | Mixer thread |
|---|---|---|---|---|
| a song for 12 s, music off | 0 | 0 | 0 | 0 ms |
| OPL on for 2 s, then off for 10 s | 2 | 234 | 230 | 54 ms |
| pulse on for 2 s, then off for 10 s | 1 | 256 | 254 | 32 ms |
| `music-off`, 19 s: see below | 4 | 618 | 482 | 103 ms |

(OPL: 230 periods, not 250, and two streams. My reading: 0.2 s of the 2 s
went to setting the player up, and the pulse voices had a stream for a
moment before that, because this scene starts the song before it chooses
the setup.) The scene `music-off` has a song on from
the start with music off, pauses and resumes it, moves the slider, shoots
a pistol, turns OPL on for 2 s and off, changes and stops songs, shoots
again, turns the pulse voices on for 2 s and off, and goes on like that:
four streams, which are the two shots and the two stretches of music.

In the suite: `snd-off` (that scene: audible in exactly those four
stretches, a synth for exactly 500 periods) and `snd-off-e1m1` (a song
with `-music 0`: nothing audible, no synth); `music-menu` reads the
slider's 120 of 127 from the trace.

Not checked: the game itself on the Pager with these changes.

---

## Appendix A: Test Results Archive

### A.1 Prefetch Matrix Test (2026-01-11)
```
VARIANT                 AVG   MIN   MAX  STDEV DROPS
------------------------------------------------------------
no-pf-both-lto        34.90    31    36  0.803     0
no-render-pf-lto      34.86    31    35  0.730     0
no-pf-both            34.86    31    35  0.730     0
baseline-lto          34.86    31    35  0.730     0
no-gcc-pf-lto         34.83    31    35  0.746     0
no-gcc-pf             34.76    31    35  0.773     0
no-render-pf          34.72    30    35  0.943     0
baseline              23.00     6    35 11.452    16  ← BROKEN
```

### A.2 Assembly Statistics
```
VARIANT                     NOPs   PREF BRANCH     SIZE
--------------------------------------------------------------
doom-ai-simple              2240      4  14924     685K
doom-baseline               2234      4  14914     685K
doom-best-combo             2243      6  14919     686K
doom-no-pf-both-lto         2236      0  14920     685K
```

---

## Appendix B: References

1. [FastDoom](https://github.com/viti95/FastDoom) - DOS optimization techniques
2. [RP2040 Doom](https://kilograham.github.io/rp2040-doom/) - Embedded rendering optimizations
3. [MIPS 24K Programmer's Guide](https://s3-eu-west-1.amazonaws.com/downloads-mips/documents/MD00355-2B-24KPRG-PRG-04.63.pdf)
4. [Game Engine Black Book: DOOM](https://fabiensanglard.net/gebbdoom/)

### 21.6 MIDI on the pulse voices; three drum kits (2026-12-11)

After an evening with the setting on the Pager: "pulse sounds pretty good,
adding drums makes it a bit crunchy but the other settings are really
nasty", and then "let's teach the pulse voices to play MIDI as well, then
we can also teest different drum effects/notes".

**Why MIDI.** The pulse voices read MUS scores and nothing else. DOOM,
DOOM II, TNT, Plutonia and the Master Levels have MUS music; SIGIL and
SIGIL II bring 11 MIDI files each (format 1, 9 to 19 tracks, 120 ticks to
the quarter note, one tempo, status bytes left out where they repeat,
controllers 0, 1, 7, 10, 11, 32 and 55, pitch wheels on up to 6 channels).
So the one setup that was liked, and the one with drums, played nothing
in Episodes 5 and 6.

**The reader** is in `i_pagersound.c` and reads the song's copy of the
lump where it lies: no file, no conversion. `MidiScan` notes where the
tracks are when the game registers the song; each track then has a
pointer, the ticks until its next event and its running status, and the
track that is due plays its event into the same voices as a MUS score.

- Formats 0 and 1; of format 2 the first track. A file that counts time in
  frames of film (SMPTE) is not played.
- Notes on and off (a note of no velocity is a release), volume and
  expression (controllers 7 and 11, multiplied), all sound and all notes
  off (120, 123), reset (121), the pitch wheel with its range (RPN 0, up
  to 24 semitones; a maker's own parameter, 98 and 99, deselects it), and
  the tempo. MIDI's drums are on channel 9, the synth's on 15: the two
  change places.
- Everything else is skipped by its length: system exclusive messages,
  texts, program changes (every instrument is a square wave), pressure,
  the sustain pedal.
- A WAD can hold anything. Every read is checked against the end of its
  track, a track that cannot be read further is at its end, and a looping
  file that lasts less than a tenth of a second is played once, since the
  mixer would otherwise never get out of it.

**Checked, under emulation.**

- E1M1's song turned into a MIDI file event for event (`tests/musmidi.py`:
  70 ticks to the quarter note at MIDI's default tempo are MUS's 140 ticks
  a second) comes out as the very samples of the MUS score, in the scene
  `mix`, with the drums that share the voices and with a kit. So does a
  file with everything a sequencer adds: running status, the second half
  at twice the tempo with its times doubled, the wheel set to 12 semitones
  and its events scaled to that, volume as expression on every other
  channel, releases as notes of no velocity, system exclusive messages,
  texts, program changes, pressure, controllers that mean nothing here.
- The same song as a track for each channel: the same samples on two
  voices. With the drums that share three voices it differs, and has to:
  what falls on the same tick is played track by track, not in the order
  of the score (740 of 5,815 events change places), and where voices are
  taken from each other the order can be heard. It is the very file of a
  one-track MIDI written in that order.
- Notes bent by up to 12 semitones are the samples of the notes they
  become, bent by what is left over.
- Damaged files: 150 in the suite (`snd-midi-damaged`: cut short, lengths
  that lie, bytes at random, a file one tick long, the slowest and the
  fastest tempo), and by hand 2,100 more (three seeds of 700) in each of
  the five pulse setups on a build with the address and undefined
  behaviour sanitizers: no report, no hang, no leak.
- That build of `sndlab` (`tools/build-sndlab.sh asan`, this machine's
  compiler) writes byte for byte the files of the Pager build, for all 33
  sound cases in which the OPL player has no part. The suite now runs them
  on both with `--asan`.
- Ten seconds of SIGIL's and SIGIL II's first songs: something to hear
  from the first period to the last (`snd-sigil`, `snd-sigil2`).
- With music off a MIDI song is as much nothing as a MUS score: no synth
  runs (`snd-off-midi`).
- Cost, instructions per second of audio in the scene `mix`, setup 1: the
  MUS score 5,900,431 (5,898,290 before: +0.04 % for one more voice slot
  to look at), the same song as a five-track MIDI file 5,895,859.

**What two voices make of SIGIL.** Not measured in the engine: a script
that replays each file's notes against the synth's rule (a free voice,
else the oldest), drums left out, the first minute.

| | notes a second | cut short by a newer note | of the written note time, sounds |
|---|---|---|---|
| E1M1 (MUS) | 15.9 | 42 % | 73 % |
| E1M2 (MUS) | 1.9 | 8 % | 64 % |
| intermission (MUS) | 13.2 | 45 % | 69 % |
| SIGIL `D_E3M1` | 19.0 | 27 % | 36 % |
| SIGIL `D_E3M2` | 25.7 | 50 % | 17 % |
| SIGIL `D_E3M5` | 6.8 | 37 % | 33 % |
| SIGIL `D_E3M9` | 15.5 | 40 % | 19 % |
| SIGIL `D_INTER` | 21.3 | 70 % | 26 % |
| SIGIL II `D_E6M1` | 23.4 | 79 % | 42 % |
| SIGIL II `D_E6M3` | 11.5 | 51 % | 43 % |

(SIGIL's as they are in `wads/sigil.wad`, the file whose levels are E3M1
to E3M9.)

DOOM's songs were written for a card with a handful of voices and keep
about two thirds of themselves on two. SIGIL's are written for a band (6
to 11 channels with notes) and keep a fifth to two fifths. They play; how
much of the song is left in what plays is for ears, and if it is too
little the next thing to try is choosing which channels get the voices,
not more voices (two were set by ear: "2 beats 4 on the buzzer", as the
code has it).

**The drum kits.** What "a bit crunchy" was about, as far as the code
says: in PULSE+DRUMS a drum is noise at the full level of a note's attack
(a held note falls to 55 % of that), flat for 22 to 70 ms, on one of
three voices that it takes from the tune, and a hi-hat is the same burst
as anything else. By the buzzer model E1M1's drums alone are at -47.3
LUFS and its tune alone on two voices at -49.4: the drums are louder
than the music.

`-musdrums 2` to `4` are kits on a voice of their own, a ninth slot that
the tune cannot take and that takes nothing from the tune. One drum at a
time; a new one cuts the last one off unless that is a heavier one still
sounding (kick over snare over tom over cymbal over tick). Each fades in a
straight line to nothing over its length.

| | kick (35, 36) | snare (37-40) | toms | cymbals, open hi-hat | the rest (closed hi-hat) |
|---|---|---|---|---|---|
| 1, PULSE+DRUMS | noise, dull, 45 ms, 100 % | 38 and 40: noise, 70 ms, 100 % | odd notes 41-50: noise, 60 ms, 100 % | as the rest | noise, 22 ms, 100 % |
| 2, SOFT DRUMS | noise, dull, 40 ms, 100 % | noise, 60 ms, 85 % | noise, 50 ms, 80 % | noise, 45 ms, 30 % | noise, 12 ms, 30 % |
| 3, BLIP DRUMS | a tone falling from 1400 to 350 Hz, 45 ms, 100 % | noise, 45 ms, 85 % | a tone falling from 1000 to 550 Hz (the floor tom; up to twice that for the high tom), 60 ms, 65 % | noise, 30 ms, 25 % | noise, 8 ms, 25 % |
| 4, KICK+SNARE | as 2 | as 2 | as 2 | none | none |

(Kit 1 is flat; the levels of 2 to 4 are where each drum starts.) The
falling kick starts with its third harmonic on the buzzer's resonance,
4.2 kHz.

Predicted by `tools/buzzer-model.sh` for 20 s of E1M1, music slider at 15
(a model, not a measurement):

| LUFS | the song | its drums alone |
|---|---|---|
| PULSE | -49.4 | |
| PULSE+DRUMS | -48.1 | -47.3 |
| SOFT DRUMS | -49.1 | -54.1 |
| BLIP DRUMS | -49.2 | -55.8 |
| KICK+SNARE | -49.1 | -54.4 |

So the new kits sit 5 to 6 dB under the tune where the first kit sat 2 dB
over it. Whether that is drums or too little to notice is the question
for the Pager. In the scene `mix` they cost 0.1 to 0.3 % more instructions
than PULSE.

**The setting** has seven setups now, the pulse ones next to each other:

| 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|
| OFF | PULSE | PULSE+DRUMS | SOFT DRUMS | BLIP DRUMS | KICK+SNARE | OPL | OPL FUZZ |

OPL and OPL FUZZ were 3 and 4. An `extras.cfg` written by the engine of
21.1 with one of those now means a drum kit. The scenes `music-setups` and
`music-off`, rewritten to the new numbers, render the files they rendered
before.

The reader and the kits are 8,416 bytes of the binary (1,001,680 to
1,010,096).

**Not checked.** None of this has been heard on the buzzer: which kit, if
any, and what SIGIL's songs are like on two voices. Whether OPL and OPL
FUZZ stay on the page ("really nasty") is not decided. Not read at all:
MIDI files in a RIFF wrapper, and time in frames of film.

**Found on the way, and not of this change.** `tests/run --full --asan`
(687 runs) fails four twins, all SIGIL II with the camera at every thing:
on E6M2 and its copy as E1M2 the sanitizer reports reads past the end of a
block in `R_DrawMaskedColumn` and `R_DrawColumn`, further than the slack
of 20.3 covers, and on E6M4 and E1M4 uses of a thing that has been removed
in `A_FaceTarget`, `P_SpawnMissile` and `A_Chase`, the kind of 20.3's
known two. The engine as it was before this section (`e2ab1f8`), built the
same way, reports the same; the Pager build passes all four. Not looked
into further.


## 22. The profile-guided build, measured again and built by default (2026-12-13)

Asked: "it might be worth confirming that PGO is a win for us and then
integrating it into our build + CI process". Section 17.7 had measured a
PGO binary on the Pager in November (15% less work per frame at the 25 fps
cap, 5% more frames uncapped; one run, sound off) and left it unshipped.
This is the same question on the engine as it is now (`dfddf44`), under
emulation only: the Pager was not connected.

### 22.1 The old script no longer built

`tools/build-pgo-emu.sh` failed on the device build: "the control flow of
function 'W_CacheLumpNum' does not match its profile data". The profile
comes from the test build, which since 20.3 pads its lumps (`LUMP_SLACK`),
and the device build does not, so that function has other code than its
counts describe. It is the only one. The build now lets it go without a
profile (`-Wno-error=coverage-mismatch`) and fails on any other.

### 22.2 What a frame costs

Instructions per frame against the plain build, counted with the suite's
plugin on timed demos (no checksums, no statistics). Two profiled builds,
both trained on the shareware IWAD alone (its three demos at 40 ms a frame,
demo3 once as a timedemo): `-fprofile-use` as it is, and with
`-fprofile-partial-training`, which is what the build uses (22.3).

| run | in the training | plain | PGO | PGO, partial training |
|---|---|---|---|---|
| shareware demo1 | yes | 1,959,870 | -4.5% | -4.5% |
| shareware demo2 | yes | 1,918,237 | -4.4% | -4.4% |
| shareware demo3 | yes | 1,955,298 | -4.3% | -4.3% |
| the same at 25 frames a second | yes | 1,981,551 | -4.3% | -4.3% |
| the game alone, per tic | yes | 59,120 | -2.9% | -3.0% |
| DOOM II demo1 | no | 2,102,431 | -5.3% | -5.2% |
| DOOM II demo2 | no | 2,019,622 | -5.3% | -5.3% |
| DOOM II demo3 | no | 2,145,650 | -5.4% | -5.3% |
| TNT demo1 | no | 1,982,703 | -5.0% | -5.0% |
| TNT demo2 | no | 2,111,852 | -5.1% | -5.1% |
| Plutonia demo1 | no | 2,326,113 | -5.8% | -5.7% |
| Plutonia demo2 | no | 2,316,116 | -5.9% | -5.9% |
| Ultimate DOOM demo4 | no | 2,431,721 | -6.3% | -6.2% |

With the cache model of the suite (tests/README.md: its constants are
guesses): 6.654 ms a frame becomes 6.45 (-3.0%) on the shareware demo3 and
6.814 becomes 6.57 (-3.6%) on DOOM II's demo2; instruction-cache misses per
frame fall from 529 to 424 and from 545 to 421 (-20%, -23%). Launch to
first frame is 4.5% more instructions (18.5 to 19.4 million).

The gain does not depend on the training set: it is larger on the IWADs
the profile never saw. It agrees with the uncapped figure from the Pager
in 17.7 (+5% frames). The 15% at the cap there has no counterpart here;
it was one run, and wants repeating on the Pager.

The device binary is 894,816 bytes against 1,010,096 (778,096 without
partial training).

### 22.3 Code the demos do not reach

A profile tells the compiler what is hot; plain `-fprofile-use` also takes
everything the training never ran for cold and shrinks it. The demos never
open a menu or the automap, never load a game, read no DEHACKED, meet none
of DOOM II's monsters, and play with `-nosound`. The suite's 80 quick game
cases, run again with instructions counted and the test backend's own
checksums off:

| | median | best | worst | slower than plain |
|---|---|---|---|---|
| PGO | -4.3% | -6.5% | +9.2% (`monkey-e1m8`) | 10 of 80 |
| PGO, partial training | -4.3% | -6.2% | +1.2% (`mapinfo`) | 7 of 80 |

By group, PGO and then with partial training: demo -4.4 / -4.3, ext
-4.8 / -5.1, play -3.2 / -2.9, render -3.7 / -3.8, stress -0.3 / -3.1. The
random-input runs (`monkey-*`, which die, restart levels and wander into
menus) are 3 to 9% slower with plain PGO and 1 to 3% faster with partial
training, which compiles what was never run as it would be without a
profile. The seven that stay slower with it are short runs that parse a
MAPINFO or DEHACKED lump at the start, by 0.1 to 1.2%.

The sound code is not in the profile at all. Linked from each build's own
objects into `tools/sndlab` and counted on five scenes (millions of
instructions; the files written are identical):

| scene | plain | PGO | PGO, partial training |
|---|---|---|---|
| effects (`combat`) | 39.5 | 39.1 | 39.1 |
| pulse music | 43.1 | 42.7 | 42.7 |
| pulse music, drums | 43.3 | 42.8 | 42.8 |
| OPL music | 133.8 | 136.1 | 133.9 |
| a fight over pulse music | 62.9 | 62.4 | 62.4 |

So sound neither gains nor, with partial training, loses. Training with
sound on would need the test backend to run the mixer; not done.

A trap for whoever measures this again: the suite's ordinary cases print a
checksum of every frame, which is 600,000 instructions a frame of the test
backend's own work, and that code comes out slower in a profiled build by
about what the game gains. Counted with checksums on, PGO looks like no
gain at all. The Pager never runs that code.

### 22.4 The same binary every time

The counts come from emulated runs on a virtual clock, and repeat exactly:
two profiles made from scratch differ in three bytes per `.gcda` file (a
time stamp) and give the same binaries byte for byte. The binary of
`./build.sh build`, the suite's `dev` build and a third build in another
folder, each from a profile of its own, are one file (sha256 `c6bb4508`).
No build path is in the binary. So CI can build what ships, and check it.

The whole quick suite passes on the profiled test build: 134 cases, every
checksum of the game's state and of the picture as recorded. A profile
changes how fast the code is, not what it does.

### 22.5 What was built

- `tools/pgo-profile.sh` makes the profile (instrumented build, four
  runs, six since 22.8, about 3.5 minutes on this laptop) and keeps it in `build/pgo/`
  under a key of what it depends on, so it is made again only when the
  engine's sources, the compiler or the script change. It hands the
  profile to a build (`--into OBJDIR`) and checks the build's log
  afterwards (`--check`).
- `./build.sh build` is profile-guided where the host has the emulator,
  and says so where it has not; `PGO=0` builds plain, `PGO=1` insists.
  `./build.sh status` says which the last build was.
- `tests/run` builds `hl` and `dev` with the same profile (`PGO=0` in the
  environment: without), so the suite and CI test the code that ships.
- The workflow keeps the profile between runs and, as its last step,
  compares the device binary it built with the packaged one: a warning
  when they differ.
- `tools/build-pgo-emu.sh` is now a few lines on top of that, for a
  profiled binary beside the plain one in the Lab payloads.

### 22.6 Measured on the Pager (2026-12-13, evening)

Asked the same day: "build the most efficient PGO binary and deploy it to
the pager". The build with partial training is the one: as fast in play as
plain PGO, and not slower outside it (22.3). It was packaged and deployed
(sha256 `c6bb4508`, the binary the suite had passed on), and then timed
against the plain build with `tools/bench-lab.sh`, both binaries built
that day from the same sources, sound off, one run each. Raw logs:
`perf/results/lab-2026-12-13/`.

| run (`-playdemo demo3`, 11 s) | panel fps (min) | push ms | work ms/frame |
|---|---|---|---|
| 5 Doors, plain | 25.0 (23.3) | 40.0 | 10.1 |
| 5 Doors, PGO | 25.2 (25.0) | 39.6 | 9.5 |
| Default (HUD, sky), plain | 25.2 (25.0) | 39.5 | 10.0 |

Uncapped (`-timedemo demo3 -uncap`): 88.7 fps plain (842 tics of real
time), 92.0 fps PGO (812): 3.7% faster.

Reading:

- Raw speed is up 3.7%, which is what the instruction counts said (4.3% on
  this demo).
- At the cap the difference is smaller than one run can show. Second by
  second PGO is 0.54 ms lower (5%, standard error 0.38 ms), but one second
  of the plain run stood at 14.6 ms against 10 around it (the same second
  the panel dropped to 23.3 fps: something else ran), and without that
  second it is 0.18 ms (2%, standard error 0.13 ms). PGO was the lower in
  7 of the 11 seconds.
- The 15% of 17.7 did not come back. The plain build is faster now than
  it was then (10.1 ms against 11.6), and that figure was one run as well.
- The frame rate is the panel's, as before: 25 fps either way.

One odd figure from the same run, not looked into: uncapped with
`-fov 90` the plain build made 62.5 fps, against 85.0 in 17.7 and 88.7
without the option here. Capped, the same variant was ordinary (9.7 ms).

### 22.7 Not done

- Sound was off in every timed run, on the Pager and under emulation.
- CI's last step, the packaged binary against the one built there, has
  not run on GitHub yet: whether the runner's build is the same file as
  the one made at home is expected and not seen.
- `tests/golden/metrics.json` was recorded again with the build of 24
  (it held the figures of an older, plain build, 19% over for a frame),
  and with it the table limits and free memory that every reference
  notes, which dated from before the larger tables of 20.6.
- The suite builds `lo` (320x200) plain. `./build.sh build HIRES=0` makes
  a profile for that configuration (the key covers the make variables):
  the profile and a build with it were made once with the script and
  passed its check, and nothing was measured on it.


## 23. Where a frame's instructions go, and 12% fewer of them (2026-12-13)

After the Pager's figures for the profiled build (22.6): "even 3-4% matters
on this small device -- so let's keep going with the fastest most
efficient options". Under emulation again; the suite's counts, on the
profiled build of 22 as the base (1,870,990 instructions a frame on the
shareware demo3).

### 23.1 Build options on top of the profile

Each built with its own profile (`build/pgo-work/pgo.sh`, `COMMON=`) and
counted on the fifteen runs of 22.2; the range over them:

| change | instructions a frame | modelled ms |
|---|---|---|
| `-O2` in place of `-O3` | +3.4 to +5.0% | +1.7 to +2.2% |
| `-fno-unroll-loops` | +10.6 to +13.0% | +7.9% |
| `-flto-partition=one` | +0.1 to +1.3% | +0.6% |
| more inlining (`max-inline-insns-single=200`, `-auto=60`, growth 80) | -0.2 to +0.1% | -0.2% |
| `-fno-modulo-sched` | 0 | 0 |
| `NO_GCC_PREFETCH=1` | -0.1 to -0.4% | -0.2% |
| two random-input runs added to the training | -0.1 to -0.7% | 0 |
| unrolling to 16 times, 400 instructions (default 8, 200) | -1.4 to -2.0% | -1.2% |
| unrolling to 32 times, 800 instructions | -1.6 to -2.7% | -1.2% |
| the 16 with `-funroll-all-loops`, or with more peeling | as the 16 | as the 16 |

Taken: unrolling to 16 (in `Makefile.mipsel`; 32 costs code and gains no
modelled time) and the wider training (`tools/pgo-profile.sh`: two maps
with `-monkey`, which is reproducible like the demos). The prefetch option
was decided on the Pager in section 2 and is left alone. The binary
already was non-PIC (7,381 direct `jal`, six loads through `gp`), uses the
DSP extension's indexed loads, `madd`, conditional moves and
branch-likely, and has no stack protector: nothing to fetch there.

### 23.2 A profile by function

`build/pgo-work/prof/hotfn.c` is a second plugin for the emulator: for
every translated block how often it ran and how many data-cache misses its
loads and stores caused (the suite's cache model), from the first frame
marker on. The same build linked without stripping gives the symbols, and
with `-g` (the stripped binary is the tested one, byte for byte, both
times) `addr2line -i` gives the function as written under the inlining.
Demo3, per frame, profiled build of 22:

| function | instructions | share | data-cache misses |
|---|---|---|---|
| `blit_native` (the frame to the panel's format) | 594,828 | 31.4% | 10,501 (45%) |
| `R_DrawColumn` | 495,425 | 26.1% | 4,924 |
| `R_DrawSpan` | 289,092 | 15.2% | 1,728 |
| `R_RenderSegLoop` | 143,963 | 7.6% | 872 |
| `V_DrawPost` (2D patches: the HUD, messages) | 70,051 | 3.7% | 178 |
| `R_MapPlane`, `R_MakeSpans`, `R_DrawPlanes` | 76,905 | 4.1% | 611 |
| `R_DrawMaskedColumn` | 20,755 | 1.1% | 108 |
| `V_UseShiftLayout` | 17,388 | 0.9% | 68 |
| `P_MobjThinker` | 15,913 | 0.8% | 1,286 |
| everything else | 172,037 | 9.1% | 3,057 |

Three loops that touch every pixel are 73% of a frame. The game's own
logic is 3%.

### 23.3 Four changes in the engine

- **The blit, 5 instructions a pixel to 4.** The loop compiled to load
  byte, double, add, load halfword, store. The 24KEc has an indexed
  halfword load (`lhx`), which the compiler does not pick for an unsigned
  table by itself (reading the table as signed is folded away again); asked
  for by name (`__builtin_mips_lhx`, behind a macro that is plain indexing
  for any other compiler) it is load byte, double, `lhx`, store. The
  backend's share falls from 582,347 to 469,069 instructions a frame:
  5.9% of the frame.
- **The HUD's layout tables.** `V_UseShiftLayout` rebuilt two tables of
  522 entries at each of the HUD's four positions, every frame. The last
  eight pairs are kept now.
- **Shifted patches take a direct path.** Under a shift layout a patch
  pixel is one buffer pixel; `V_DrawPost` went through the general scaling
  loops for it. Together with the tables: 2.2% of the frame.
- **The span's texture index as a bit-field insertion.** Two shifts, a
  mask and an or become shift, shift, `ins` (MIPS32r2; the plain
  expression elsewhere): one instruction less a floor or ceiling pixel,
  1.8% of the frame.

All four leave every frame as it was: the suite passes as before.

### 23.4 Together

`./build.sh test --asan` on the lot: 247 cases pass. Shareware demo3:

| build | instructions a frame | modelled ms | device binary |
|---|---|---|---|
| plain, as released | 1,955,298 | 6.654 | 1,010,096 |
| profiled (22; on the Pager since 2026-12-13) | 1,870,990 | 6.454 | 894,816 |
| this section | 1,644,900 | 5.971 | 936,752 |

15.9% fewer instructions than the plain build and 12.1% fewer than the
profiled one; 10.3% and 7.5% by the cache model. The same demo at 25
frames a second: 1,670,362 against 1,896,624. The 320x200 build, which is
not profiled, gains 2.6% from the blit and the span.

### 23.5 On the Pager

Deployed on 2026-12-13 (sha256 `acc2e3ed`) and timed there against the
plain build and the profiled build of 22, all three of the same day:
`build/pgo-work/bench3.sh`, demo3 as shipped (HUD and sky), sound off, each
build twice at the panel's pace and twice uncapped, in turn. Raw logs:
`perf/results/lab-2026-12-13b/`.

| build | work ms/frame at the cap (two runs) | uncapped fps (two runs) |
|---|---|---|
| plain | 10.15 (10.21, 10.08) | 88.4 (88.2, 88.7) |
| profiled (22) | 9.81 (9.78, 9.85) | 91.3 (91.3, 91.3) |
| this section | 9.32 (9.26, 9.37) | 93.5 (92.7, 94.4) |

Second by second over the same demo, 22 seconds a pair: the profile is
0.33 ms less work a frame (3.3%, standard error 0.08 ms), this section
another 0.50 ms (5.0%, standard error 0.07; lower in 21 of the 22
seconds), together 0.83 ms (8.2%; lower in every second). Uncapped: 3.3%
and 5.8% more frames. The panel still shows 25 a second, at 39.5 ms a
push.

The instruction counts said 16%, and the Pager says 8%. The absolute
figures agree: 310,000 instructions less are some 0.7 ms at this clock,
and 0.83 ms is what went. But a frame costs the Pager 10 ms where the
counts and the cache model make it 6.7: about 4 ms of every frame are not
instructions of the game's (memory, the kernel's side of the panel push),
and no compiler option touches those. Percentages from the emulator are
of the smaller figure.

### 23.6 What is left, and the large one

- `V_DrawPost`'s general path (message text, scaled art) is still some
  45,000 instructions a frame while a message shows.
- `R_RenderSegLoop` (7.6%) was not looked at.
- The blit is now at its floor for a lookup per pixel, and is still a
  quarter of the frame (and nearly half its data-cache misses), all of it
  to copy a picture that exists already into another format and
  orientation. Drawing the 3D view straight into the panel's buffer, 16
  bits a pixel, turned as the panel is, would cost one instruction more a
  pixel drawn (some 110,000 a frame) and save the pass (469,000): about a
  fifth of what a frame costs now. It means 16-bit light tables rebuilt at
  a palette change, the 2D layer composited over the view, the spectre
  effect done on colours instead of palette indices (not pixel-identical),
  and the 320x200 build keeping the old path. Put off until after the
  release ("let's back-burner the panel drawing optimization for after
  this release").


## 24. Sound for the release: what the ears chose (2026-12-13)

Asked on 2026-12-12: "I lean towards making our existing setup better using
intelligent sound engineering ... We want to figure out the best way to
make this thing sound good." Two days of measuring and building followed
(the buzzer's response and what follows from it are in the report "Pager
buzzer sound analysis"; the candidates lived in a worktree of the engine),
and two rounds of blind listening on the Pager settled it. This section is
the outcome; the measurements stay where they are.

### 24.1 The rounds

Sound Lab 5 and 6 (`build/sound-eng/make-lab5.sh`, `make-lab6.sh`): a clip
through a few setups in random order, pick one, the next round builds on
the pick. Lab 6 played 36 s cut from where a song's drums are in full
swing (its first version played E1M1 from the top, sixteen seconds of
guitar before the kit, and was sent back).

| round | picked | over |
|---|---|---|
| notes of the pulse voices | square waves at one level, as they were | width and level chosen per note; a burst at the resonance per period, short and long |
| two notes at once | the clipper, as it was | a look-ahead limiter |
| the start of a sound | a 32 ms lead-in | none |
| tone | the boost at 2.7 kHz, as it was | at 3.4 and 4.2 kHz |
| drums under OPL | the mixer's soft noise kit in place of the chip's own | the chip's own; two kits made for the resonance ("thump", "chirp") |
| drums under the pulse voices | the soft noise kit | the same two |
| drum level | as it was | louder, softer |
| the melody under a drum | steady | stepping back for a kick or snare |
| the OPL chip | DBOPL at twice the output rate | DBOPL at the output rate; Nuked OPL3, with the kit and with its own drums |
| synth | OPL | the pulse voices (twice, in both labs) |

Everything that had measured better and was new lost: notes evened to a
spread of 1.9 dB against 4.2, bursts 4 to 6 dB louder, the limiter's 4 to
5 dB less of what belongs to neither note, drums that stood 13 to 18 dB
over the music against the soft kit's 8 to 10, the chip that is exact to
the hardware. What won beside what there was: the lead-in (a note out of
silence comes up in 2 ms instead of 20), the chip run at twice the rate,
and the drums taken out of the chip, where they went through its
high-pass and clipper with everything else, and played by the mixer after
it. OPL, called "really nasty" in the game two days before, was picked
over the pulse voices both times once it could be heard side by side.

### 24.2 What went into the engine

`0e2ce7b`: `-music <0-3>`, where there were seven setups and none on at a
first start. 1 is what a first start plays: OPL at twice the rate
(`-musos 2`), its bass filtered ahead of the clipper as before, its
percussion from the soft kit (`-opldrums 2`). 2 is two pulse voices, 3
those and the soft kit. `-sndpreroll` is 32 by default. Nothing of what
lost is in it. The port from the worktree writes, for the picked options,
the very files the lab's binary wrote (18 renders).

On the Pager the first setup takes 6.4% of the processor (1.27 s for 20 s
of E1M9; OPL as it was 4.7%, the pulse voices 1.1%, no music 0.9%, which
is the output chain). Nuked OPL3 would have been about 40%: nine to
eleven times DBOPL's instructions, since it runs at the chip's own 49,716
Hz whatever the output rate.

`ccc7703`: the seven things the sanitizer for undefined behaviour found
in `dbopl.c` (all while its tables are made) are written out as what they
came to. The chip writes the files it wrote; its cases have sanitizer
twins now, the 150 damaged MIDI files on the OPL player among them.

### 24.3 Checked

- The whole suite as CI runs it: 260 cases (137 and their sanitizer
  twins). `--full` on the Pager build: 357. `--full --asan` adds the four
  findings of 21.6 on SIGIL II's maps 2 and 4, which are the original
  game's and were there before.
- Each setup against the options that make it up, the MIDI cases against
  what they were, and "off" still running nothing.
- Not checked by a test: the lead-in, which is in the device's stream
  code (measured with the microphone: a steady note restarted ten times). Not heard in
  the game by the one who picked: the picks were made on clips.

### 24.4 Left out, and where it is

In the engine worktree `build/sound-eng/engine` (branch `sound-eng`,
never committed), behind options: `-museven`, `-musburst`, `-sndlimit`,
`-muslimit`, the kits 5 and 6, `-musdrumgain`, `-musdrumduck`,
`-oplcore nuked` with Nuked-OPL3-fast as Chocolate Doom has it.

## 25. Lines across the floor: DOOM's light table (2026-12-14)

Reported from the Pager: in the lower part of the screen, about where the
status bar used to be and a little above, a horizontal line, the floor
drawn differently below it than above, noticed when walking forward and
back.

### 25.1 What it is

DOOM lights a row of a floor or a ceiling by the row's distance, out of a
table with one entry per 16 map units (`zlight`, 128 entries,
`R_InitLightTables`). The light map of entry j is `startmap - 80/(j+1)`:
far away that changes by less than one of the 32 light maps per entry,
near the player by several at once. On a level floor a row of the screen
is always the same distance away, so each jump is a line that stays where
it is while the floor moves under it.

At the start of E1M1 (sector light 160, eyes 41 units up), in the full
height view, from the engine's own arithmetic and then from frames of the
test build (brightness of each row with DOOM's table against the same
frame with fine steps, columns clear of the HUD and the weapon):

| distance | row of 222 | light maps at once | just above the line, DOOM's table is darker than fine steps by |
|---|---|---|---|
| 128 units | 168 (seen at 166) | 2 | 3 % |
| 112 | 176 | 1 | 8 % |
| 96 | 187 | 2 | 13 % |
| 80 | 202 | 3 | 6 % |

From each line down to the next the two are level again, to the pixel:
DOOM's table holds the light of a band's far edge across the whole band
and then catches up in one row.

The status bar used to begin at row 186. Rooms as bright as 192 or more
show nothing: near the player the table is at full brightness there.

Nothing of ours: the table and `R_MapPlane` are DOOM's, and the view's
vertical scale is that of DOOM's full screen view, where the same steps
are at the same heights. With the status bar on they are 18 rows higher,
the strongest in the last two rows above the bar. What is ours is that
the HUD view is the default, so that part of the floor is on screen. The
panel's tear line was ruled out by geometry: the panel is written and
scanned along the game's columns, so a tear is a vertical line.

### 25.2 Fine steps: written, measured, put off

Steps of 2 units instead of 16 (1024 entries; Crispy Doom's smooth
lighting does the same): the same curve, one light map at a time. The
bands are gone in the frames. Cost under emulation, demo1 and demo3 at
25 frames a second: the same instructions to the last one, 0.3 % more
data cache misses, 0.1 % on the modelled frame time. The table grows
from 8 KB to 64 KB of the loaded image.

It was a Pager extra, "Floor light", for half a day, and is not in the
engine: see 27.4.

## 26. Firmware 2.1.0 and the payloads (2026-12-14)

Read from the Pager (2.1.0, build 20261116) and from the changelogs of
all fifteen releases.

| since | what | for us |
|---|---|---|
| 1.0.8 | `LIST_PICKER`, `ERROR_DIALOG` | errors of a payload as a dialog (done); a list of WADs to pick from (not done) |
| 1.0.9 | `$_PAYLOAD_HOME` | a payload finds its own folder (used when it holds the engine; not yet seen on the Pager) |
| 1.1.0 | Pager Portal: payloads installed and updated from Hak5's repository | a way to hand the payload out; their repository takes scripts, and a reviewer there asks payloads not to stop the Pager's program |
| 1.1.2 | `UI_TAKEOVER`, `UI_RELEASE`: "take over writing to the framebuffer and consuming input without needing to shut down the pineapplepager service" | the payloads use them, with the old way as fallback (below) |
| 2.0.0 | display 26 % faster, background CPU a third | nothing to do |
| 2.1.0 | the buzzer as an ALSA device, `pwmplay`; display 28 % faster; "stopping a payload also stops all processes it started"; `PINEAPPLE_PINEAPD_STOP` / `_RESPAWN` | the engine has used the ALSA device since section 16; a stopped payload now takes the game with it, so the payload gives the screen back in a trap |

`UI_TAKEOVER` is two requests to the Pager's program over
`/tmp/api.sock` (`payload/interact/takeover/display` and `.../input`),
`UI_RELEASE` the two that undo them. The program stays: 63 MB resident,
8 threads, of 251 MB with 109 MB available while everything runs.

What the payloads do now (`pager_payload_takeover` in
`tools/pager-lib.sh`, the same lines in every payload): stop Bluetooth;
`UI_TAKEOVER`, and with it `PINEAPPLE_PINEAPD_STOP`; if the command is
missing or refuses, stop the program as before. After the game, in a
trap: `PINEAPPLE_PINEAPD_RESPAWN on`, `UI_RELEASE` (if that fails,
restart the program). The engine grabs the one input device (`keys`) for
itself either way.

**Run on a Pager** (2026-12-15, firmware 2.1.0, the single payload of
section 29's time, a game of the shareware episode): `LIST_PICKER` and
the takeover work, and the Pager's menu is back the moment the game
ends. But the program keeps its idle timers while its screen is lent,
and the game has the buttons: "the game went dim within a few seconds,
then came back to full brightness... then the screen went black shortly
after for a few seconds and came back". That is `dim_timeout` (15 s) and
`lcd_timeout` (60 s) of this unit, and the coming back is the payload's
keeper, which looks at the backlight every two seconds. So the payload
has a setting, `TAKEOVER`, and it says `service`: the program is stopped
for the game, the old way, with which nothing dims ("great that fixed
it"). `ui` is still there and tested against stand-ins.

Not tried: leaving the buttons to both under a takeover (the engine
takes them exclusively, `EVIOCGRAB`), so that the program's idle timer
starts again with every press. Not measured: what a frame costs with the
program alive (`build/eff/takeover-test.sh`).

## 27. Stripes along the walls: lighting settings tried and put off (2026-12-14)

Reported from the Pager the morning after section 25: "it wasn't just
floor lighting, in Plutonia the walls obviously had primitive
shadowing/lighting too", and, asked which of DOOM's wall effects that was:
"the vertical stripes along the brick walls as I move towards it".

### 27.1 What DOOM does to a wall

Three things, none of them changed by this port, and none of them touched
by the floor light setting of section 25 (in a frame of Plutonia MAP01
drawn both ways, 1,233 of the 1,248 pixels that differ are in the lower
half, and no wall pixel is among them):

- **Distance.** A wall column takes one of the 32 light maps by its
  scale: a map for every two steps of a table with 48 steps (`scalelight`;
  54 at the Pager's 222 rows). That is as fine as 32 maps go, and it is a
  stripe for each map on any wall seen at an angle. The stripes move
  along the wall as the player does. Brown brick shows them more than
  most: the 256 colours have few browns, so a map's step is a visible one.
- **Direction** ("fake contrast"). A wall that runs exactly east-west is
  drawn one light level darker, one that runs exactly north-south one
  brighter, and no other wall anything. A level is four maps. In the
  first room of Plutonia MAP01 the straight wall ahead is 15 % brighter
  than the angled ones beside it.
- **Sixteen levels.** A sector's light, 0-255, is rounded down to a
  multiple of 16.

What other engines do, read from their source on that day: FastDoom and
Woof keep all three. DSDA-Doom has the contrast off, as DOOM, or smooth
by the wall's angle. Crispy Doom's "smooth diminishing lighting" in 256
colours is the fine floor steps of section 25, 32 levels of sector light
and half the contrast on nearly straight walls; its wall stripes stay,
and go only in the true-colour build (256 levels, eight times the
steps). Doom Retro has 128 levels, eight times the wall steps and a
dither between two neighbouring maps (`r_ditheredlighting`), and the
contrast as DOOM or smooth. In 256 colours, then, dithering is the one
thing anybody does about the stripes.

### 27.2 What was tried

A page "Lighting" behind the last row of the Pager extras, four rows,
each starting as DOOM draws it (the floor light of section 25 among
them). None of it is in the engine now (27.4); this is what it was and
what it cost, for when it is taken up again.

| Row | Option | Other than DOOM's |
|---|---|---|
| Floor light | `-floorlight 1` | section 25 |
| Wall light | `-walllight 1` | a column's map and the next darker one, mixed pixel by pixel |
| Room light | `-roomlight 1` | 32 levels: DOOM's 16 as they were, and one between each two |
| Wall contrast | `-contrast 1`, `2` | by the wall's direction in half levels; none |

**Wall light.** The table's rule as arithmetic, in sixteenths of a map
(`R_RenderSegLoop`): the column's map and how much of the next darker
one. Half a map is added first, so that each of DOOM's stripes has its
pure map in its middle and the picture is as bright as it was (measured
on the Plutonia frame: the upper half 0.6 % brighter). The share picks,
by the column's place on the screen, which of the even and the odd rows
take the darker map: an ordered dither four columns wide and two rows
high, eight shares, a chequerboard at one half. `R_DrawColumnDither`
draws two pixels a turn, each through its own map.

Why two rows and not the usual four: the first version was a 4x4 dither
with four maps a column. Its loop was no slower per pixel than
`R_DrawColumn`'s (5.7 instructions against 5.4), but every column paid
for picking four maps and keeping them in registers: 60 instructions
more a call, 770 calls a frame. Per frame of DEMO3, under emulation, in
a build that is not profile-guided:

| Version | Instructions a frame over DOOM's light |
|---|---|
| 4x4, four maps, unrolled by the compiler to 16 pixels | +4.2 % |
| 4x4, four maps, four pixels a turn | +5.0 % |
| 4x2, two maps | +1.4 % |

Of the 1.4 %, 1.0 is the arithmetic per column in the wall loop and 0.4
the drawer. In the profile-guided build it is 2.5 % (DEMO1 and DEMO3;
1.5 % of the modelled frame time, cache misses unchanged): the profile
is made with DOOM's own light, so that path gains from it and this one
does not. A training run with the setting on would likely close some of
that, and move the default path's figures with it; not done while the
setting is a trial. Room light and wall contrast cost nothing either
way (36 instructions a frame for the contrast).

What the eye makes of eight shares in a pattern two rows high, against
sixteen in four, has to be seen on the panel.

Not dithered: sprites, walls one can see through (their columns come
through `R_DrawMaskedColumn`), anything while one map is used for
everything (goggles, invulnerability), and low detail, whose pixels are
pairs.

**Room light.** The light tables have a row for every half level (31
rows; `R_LightRow`), DOOM's way uses the even ones. Fine uses all: a
light of 136 is no longer drawn as 128. The even rows are what they
were, so light that DOOM rounded down comes out half a level brighter
and nothing darker (Crispy Doom places its 32 the same way). That is not
nothing: the first room of Plutonia MAP01 has such a light, and its
upper half is 9 % brighter with it.

**Wall contrast.** Smooth: two rows (DOOM's level) within 11 degrees of
east-west, one row up to 34, none up to 56, and the same brighter
towards north-south, from the angle the map gives the wall. Off: none.

### 27.3 What the default path pays

0.2 % of a frame (instructions, DEMO3, the profile-guided build): the
wall loop asks once per wall whether it is dithered and once per column
takes the branch. Compiling the loop twice, each with the question
settled, was tried to get that back, and cost DOOM's own light 1.4 % of a
frame instead, with the second loop inlined and with it kept out of
line: what the compiler arranges for the first loop depends on more than
the first loop (see 20.8 for another case). The one loop was kept.

The floor table is now filled a distance at a time instead of a row at a
time, which with 31 rows would have been 31 times the divisions:
start-up costs what it did.

### 27.4 Put off until the view is drawn in 16 bits

The same day, having tried the page on the Pager: "maybe we ditch the
lighting tweaks for now and circle back to them once we have the
rendering straight to the panel", and then: take all of it out of the
working trees and keep it as patches.

The reason holds for three of the four. The stripes are there because
DOOM has 32 light maps, and those only in the 256 colours of its
palette. Drawn in 16 bits through light tables of the engine's own
(23.6), the number of light levels is the engine's to choose: finer
stripes without the palette's jumps of colour, no dither and nothing per
pixel for it, and room light and wall contrast graded as finely as the
tables are. The floor's fine steps are a different matter, the table's
steps of distance, and will be wanted then as now.

The work as it stood, with its tests and their references, is in
`backups/2026-12-14-lighting/` (not in git): `engine-lighting.patch` and
`tooling-lighting.patch` go on top of the commits of that day that hold
the status bar setting; `README.txt` there says how.

## 28. The view drawn into the panel's image (2026-12-14)

The large one of 23.6, begun the day the release was committed. On
branches `panel16` of both repositories, behind an option, not shipped.

### 28.1 What it is

`-direct`: a frame of a level whose view fills the screen, in high
detail, is drawn 16 bits a pixel into the image the presenter pushes to
the panel, turned as the panel is, instead of into the game's 8-bit
screen and from there. Column x, row y of the screen is
`image[x*222 + (221-y)]`: down a column of the screen is backwards along
a row of the image, so a wall column's pixels lie next to each other,
and a floor span's are a row apart.

- Four drawers (`R_DrawColumn16`, the recoloured sprite, the spectre,
  `R_DrawSpan16`), chosen per frame in `R_RenderPlayerView`.
- Light maps that hold the panel's colours (`colormaps16`): entry for
  entry `palette565[COLORMAP[i]]`, one set for each of PLAYPAL's fourteen
  palettes, made once (and again when gamma changes), so that a pain or
  pickup flash is a change of pointer. A drawer finds its map from the
  8-bit one it was given: nothing that picks a light map had to change.
- What is drawn over the view (HUD, messages, menus, the crosshair) goes
  through one loop in `v_video.c` (`V_DrawPost`), which has a 16-bit
  twin.
- Everything else is drawn as ever, frame by frame: title and
  intermission, the automap, a view smaller than the screen or with the
  status bar, low detail, and any frame with `-rows` or `-dither`.
- Two things read the picture instead of only writing it. The spectre
  darkens its neighbour pixel through light map 6, by palette entry: the
  image holds colours, so a table leads from a colour back to an entry
  (the lower one where two entries are one colour on the panel). The
  melt between levels moves the game's screen about: the old picture is
  kept as an image, each frame of the melt is converted as it would have
  been, and in every column the kept picture is laid over the part that
  has not gone yet (`wipe_MeltOffset`).

### 28.2 Is it the same picture

It has to be, and the suite says so (group `direct`, twins of existing
cases that fold every frame shown into a checksum and must arrive at the
other case's): all of DEMO2; every menu and the help screens; screen
sizes, low detail and the automap, there and back; a level left for
another, every frame of the melt; the status bar switched on and off;
random keys on three maps (the same game). DEMO1 and DEMO3 have
spectres: frames with one differ in a few of its pixels (132 at most in
a frame sampled every 90 tics), where two palette entries are one colour
on the panel, so those two have references of their own.

### 28.3 What it saves

Instructions a frame of DEMO3, profile-guided build, under emulation:

| | instructions | data-cache misses |
|---|---|---|
| the release (dc3ee9d) | 1,644,900 | 22,953 |
| this branch, the 8-bit screen | 1,596,244 | 22,909 |
| this branch, `-direct` | 1,295,894 | 17,036 |

`-direct` is 19 % fewer instructions than the same build without it and
26 % fewer data-cache misses; in the build that is not profile-guided
the modelled frame time falls by 22 %. The pass it removes was 464,000
instructions; the drawers cost one more a pixel (the entry of a 16-bit
table needs its index doubled first; the DSP extension's `lhx` then
loads it, asked for by name as in the blit). Without `lhx` the saving
was 6 %, not 19.

On the Pager (demo3, one pass of 7 s at the panel's pace and one
uncapped, `build/eff/panel/bench-direct.sh`):

| | work a frame, at the panel's pace | uncapped |
|---|---|---|
| the release | 9.66 ms | 94.3 fps |
| this branch, the 8-bit screen | 9.51 ms | 95.5 fps |
| this branch, `-direct` | 7.96 ms | 130.6 fps |
| ... with `-truelight` (32 levels then) | 8.07 ms | |

25 frames a second on the panel in every row: it takes 39.6 ms to
receive one. The direct path frees the processor; it does not show more
frames. Uncapped it is 38 % faster, more than the instructions say: the
pass that is gone was the one that missed the cache most.

### 28.4 What else came out of looking at every instruction

The 24KEc reports MIPS32r2, the DSP extension and MIPS16; the build is
for exactly that (`-march=24kec`). Counted over a frame, the indexed
loads of the DSP extension are 17 % of everything executed, bit-field
extract and insert 8 %; conditional moves, branch-likely and prefetch
are used. What was not:

- **The DSP accumulator for `FixedMul`**: the product into an
  accumulator and the middle 32 bits out of it (`mult`, `extr.w`), two
  instructions for six. 1.0 % of a frame; 315 checkpoints of game state
  and picture on the three demos unchanged.
- **Section anchors** (`-fsection-anchors`): neighbouring globals from
  one address in a register instead of an address each, which on MIPS is
  a `lui` every time. 3 % of a frame and 12 KB of code. The release was
  spending 3.2 % of its instructions on `lui`.
- **The division per wall column** (`dc_iscale`): done for every column
  of every wall, and more than half of those columns draw nothing
  (hidden). Now done when a tier of the column is drawn. The emulator
  counts a division as one instruction; on the Pager, measured with a
  loop of three million of each: a division of 0xffffffff takes 61 ns,
  35 cycles at 580 MHz (one with a 16-bit dividend 42 ns; a 64-bit
  multiply and shift, as `FixedMul` was, 31 ns). 1,486 divisions a frame
  were 52,000 cycles; some 850 of them are gone.

Together the 8-bit path is 3.0 % cheaper than the release. No use here:
MIPS16 (smaller, slower), the DSP extension's saturating and packed
arithmetic (nothing hot fits it; sound mixing is a few thousand
instructions a second).

Still there: a `sll` a pixel to double the index of a 16-bit table
(121,000 a frame; `lhx` does not scale); the HUD, redrawn every frame at
66,000 instructions; `W_CacheLumpNum` at 19,000.

Training the profile-guided build on the direct path as well (two more
runs) makes `-direct` 0.55 % cheaper and the 8-bit path 0.08 % dearer.
Kept, since the direct path is the one meant to be used.

### 28.5 Light levels in true colour

`-truelight`, with `-direct`: the 32 maps that are light levels hold the
colour itself at that level, by the rule COLORMAP was made with (a 32nd
less of red, green and blue a level, rounded the same way, then gamma),
instead of the nearest of the palette's 256, which is what COLORMAP
holds. The same cost to the instruction. A frame of DEMO3 has 276
colours where it had 138; the stripes of section 27 are still 32 steps
but lose the jumps of hue that made them show, and the picture is 4 %
darker, since COLORMAP's nearest colour is more often brighter than the
true one. Not DOOM's picture: brown brick stays brown where it went
grey-green. The spectre darkens the colour by map 6's 26/32 instead of
going back through the palette. To be judged on the panel.

Finer light levels than 32 (section 27) would go on top of this: the
panel's red and blue have 32 levels, green 64.

### 28.6 What other engines do

Read on that day: libretro-prboom, PrBoom-Plus and Doom Legacy draw 16
bits directly, Crispy Doom (true-colour build) and Odamex 32; all with
tables from palette entry to finished pixel, as here; PrBoom's family
and FastDoom convert every palette once and change a pointer for a
flash, which is where that came from. Their spectres darken the colour
by arithmetic. Every port for a microcontroller or handheld that was
read (rp2040-doom, esp32-doom, stm32doom, Game & Watch, retro-go)
renders 8 bits and converts on the way out, two of them turning the
picture in that pass; none draws into a turned buffer. Nothing was
copied.

## 29. What a picture of colours allows (2026-12-14)

Asked for the evening the two experimental entries were tried on the
Pager ("it's hard to tell the difference", of `-direct` and `-truelight`
with 32 levels): the other things engines do with colour once the view
is not a picture of palette entries. All behind options, with `-direct`,
all on the `panel16` branches; none changes the game (the state of DEMO3
is the same at all 61 checkpoints with everything on).

**Light levels.** `-truelight` now means 64 of them (`-lightlevels 32`
for DOOM's count). A second set of light tables, picked per frame
(`R_SetDrawers`): a wall changes by a level for every step of its scale
where DOOM changes by one for every two, and a floor follows its distance
in steps of 2 map units instead of 16 (the fine steps of section 25).
DOOM's own floor table has each entry eight times, so that both use one
shift and one limit and the 8-bit path pays nothing for the choice. The
fine tables point into a stand-in with 64 maps that nothing draws from;
the drawers find the real map, in the panel's colours, by its place
(`lightmaps16 + (dc_colormap - lightbase)`). 64 and not more: the panel
has 32 levels of red and blue and 64 of green.

**Dither.** On by default with `-truelight` (`-nolightdither`): every
light map is there in two roundings, up from a quarter of the way
between two of the panel's levels and up from three quarters, and the
drawers take the two in a chequerboard (`R_DrawColumn16D`,
`R_DrawSpan16D`: two pixels a turn, each through its own map). Measured
side effect: the picture is brighter, 8 % in a dark frame, because
dropping the bits the panel has no room for (what every other path does)
is darker than the colour by half a step on average, and a step is a
large part of a dark colour.

**The melt.** Made of two images now, the picture that goes and the one
that comes, the latter drawn into an image as well when it is a level
(`wipeimage` in `D_Display`); `f_wipe.c` only says how far each column
has got. Without that a level began in DOOM's colours and changed to the
new ones when the melt was over.

**Translucency** (`-translucent`): the things Crispy Doom draws
see-through, and its rule: a frame at full brightness is added to what
is behind it, any other covers five eighths (Crispy: 66 %). Told at draw
time by what the thing is (`R_ThingBlend`), not by a flag, so that the
game and its saves know nothing of it; a missile that has hit is its
explosion.

**Brightmaps** (`-brightmaps`): Crispy Doom's tables and its list of 91
wall textures, taken as they are with their notices (`r_bmaps.c`;
GPLv2-or-later like this engine). Crispy looks every pixel of every
column up in the table; here only a column of a texture that has one
goes through a drawer that does (`R_DrawBrightColumn16`).

**Tuning** (`-saturation`, `-panelgamma`): applied to every colour shown,
on either path, after DOOM's own gamma. Nothing unless asked for; for
finding out by eye what this panel wants.

A frame of DEMO3, instructions, build without a profile, against the
8-bit path of the same build:

| | instructions | data-cache misses |
|---|---|---|
| `-direct` | -19.5 % | -25.7 % |
| + `-truelight` (64 levels, dither) | -18.1 % | -23.1 % |
| + `-translucent -brightmaps` | -16.9 % | -23.0 % |

The dither's drawers cost 1.4 points, the other two 1.2 on this demo.
The 8-bit path itself is 0.25 % dearer for the brightmaps' three tests
per wall column.

The first on-device figures are of the stage before this one (section
28): work a frame 9.66 ms in the release, 7.96 ms with `-direct`;
uncapped 94.3 against 130.6 frames a second.

---

*Last updated: 2026-12-14*
*Optimization research conducted via systematic A/B testing*
