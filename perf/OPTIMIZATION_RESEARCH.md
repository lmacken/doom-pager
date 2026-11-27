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
lock for the whole push, so the copy's page faults block until it ends. Kept
as opt-in `-earlycopy`. Full screen is therefore fixed at ~25 fps (39.5 ms =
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
source is on branch `fps-rendering` of doomgeneric-pager (two commits on top
of `pager`; `build.sh` still builds `pager`, and the native build needs
`HIRES=1`). The sound and music code of section 16 is not on that branch.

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
| Turn the view every frame while a turn key is held | `-fastturn` | off | The ticcmd is handed what the view already showed. Single player, no demo. Honest expectation: saves about half a tic (14 ms) on an ~80 ms pipeline |
| Finer light levels | `-smoothlight` | off | Crispy's paletted mode: 32 sector light levels, 8x finer floor distance steps. Still 32 colormaps, so the effect is subtle |
| Blended stretch (320x200 build, or `-rows`) | `-smoothscale` | off | 3-level bilinear in RGB565 |
| Ordered dither to RGB565 | `-dither` | off | 2x2 Bayer, four palette copies, no per-pixel cost |
| Frame blending | `-motionblur` | off | Experiment; expected to look smeary |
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

`tools/make-lab-payloads.sh` generates nine payloads sharing two binaries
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
| 6 Light | native | `-smoothlight` | vs 5 |
| 7 Turn | native | `-fastturn` | vs 5 |
| 8 Dither | native | `-dither` | vs 5 |
| 9 Blur | native | `-motionblur` | vs 5 |

All start on E1M2 at skill 2 with sound off and leave
`/tmp/doom-fps-labN.log`.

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

---

*Last updated: 2026-11-26*
*Optimization research conducted via systematic A/B testing*
