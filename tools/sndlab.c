/*
 * sndlab.c - play scripted DOOM sound scenes through the Pager sound module
 *
 * Links the real i_pagersound.c (and the music code behind it) against a few
 * stubs, so what comes out is exactly what the game would play for the same
 * events and the same command-line options. Two ways to run it:
 *
 *   on the Pager   live on the buzzer, in real time. Audio only: safe to run
 *                  over SSH while the Pager UI is up.
 *   anywhere       -wav FILE renders the scene into a WAV file instead, as
 *                  fast as the machine goes and identically every time.
 *
 * Usage:
 *   sndlab -wad WAD -script FILE [-from MS] [-len MS] [-wav FILE]
 *          [-gamevol N] [-musicvol N] [-music N] [-audible FILE]
 *          [-stats FILE] [sound options of the game: -sndfx, -mussynth ...]
 *   sndlab -tone HZ MS [-square] [-level PCT] [-sndrate HZ] [-wav FILE]
 *   sndlab -beeps HZ COUNT MS [-square] [-level PCT] [-sndrate HZ] [-wav FILE]
 *   sndlab -steps HZ0 HZ1 COUNT MS [-level PCT] [-sndrate HZ] [-wav FILE]
 *   sndlab -silence MS [-sndrate HZ]
 *
 * A script is one event per line, times in milliseconds from the start:
 *   0    music D_E1M1 1        play a music lump (1 = loop)
 *   0    musvol 100            music volume, 0-127 (default 100)
 *   3000 pause | resume | musstop   what the game does to music when it is
 *                              paused, resumed, and at the end of a level
 *   4000 musicmode 3           change the music setup, as the game's "Pager
 *                              extras" page does: 0 none, 1-7 as -music
 *   250  sfx 0 pistol 120      start an effect: channel, name, volume 0-127
 *   400  vol 0 60              change a channel's volume
 *   900  stop 0                cut a channel off
 *   5000 end                   stop here (default: 1.5 s after the last event)
 * tools/sndtrace2script.py makes one from what a demo asked for (-sndtrace).
 *
 * -gamevol N plays the scene as if the game's volume sliders (effects and
 * music) stood at N of 15, and -musicvol N the music slider alone. Scenes
 * are recorded with both at 8. The game starts with effects at 8 and music
 * at 15: -musicvol 15.
 *
 * -music N starts in the game's music setup N (its option of the same
 * name: 0 is no music, 1-7 the setups of i_pagersound.c). Without it the
 * music is what the -mus options say, pulse voices by default, which the
 * game itself never plays unasked: its default is -music 0.
 *
 * -tone, -beeps, -steps and -silence bypass the module and write straight
 * to the buzzer: test signals for finding out what the buzzer itself does,
 * and a silent stream for measuring what the driver costs at a given rate.
 * -square makes the tones square waves: at -level 100 that is the loudest
 * signal the buzzer can be sent. -beeps plays COUNT of them, MS long, with
 * gaps of the same length.
 * -steps plays COUNT tones spaced evenly in pitch from HZ0 to HZ1, each MS
 * long with a gap of the same length, after a 4 kHz marker.
 *
 * -audible FILE, with -wav, lists when something was audible, one line
 * "FROM TO" in milliseconds for each stretch. In between the mixer of the
 * game has nothing to do: on the Pager it lets the stream close and sleeps.
 * (-sndlog, the game's option, adds how many periods a music synth ran.)
 *
 * -stats appends one line: the options, and the CPU time the run used (this
 * process, and the whole system from /proc/stat, which is where the
 * driver's per-sample interrupt shows up).
 *
 * Build: tools/build-sndlab.sh (a static binary for the Pager; elsewhere
 * tools/sndlab-render.sh runs it under qemu-user)
 *
 * Copyright(C) 2026 Luke Macken
 *
 * This program is free software; you can redistribute it and/or
 * modify it under the terms of the GNU General Public License
 * as published by the Free Software Foundation; either version 2
 * of the License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <stdarg.h>
#include <stdint.h>
#include <math.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sound/asound.h>

#include "doomtype.h"
#include "i_sound.h"
#include "i_pagersound.h"

extern sound_module_t pager_sound_module;
extern music_module_t pager_music_module;

/* ---- stubs for the bits of DOOM the sound code uses ------------------------ */

int myargc;
char **myargv;
int gametic;

int M_CheckParmWithArgs(char *check, int num_args)
{
    for (int i = 1; i < myargc - num_args; i++)
        if (!strcasecmp(check, myargv[i]))
            return i;
    return 0;
}

int M_CheckParm(char *check)
{
    return M_CheckParmWithArgs(check, 0);
}

int M_snprintf(char *buf, size_t buf_len, const char *s, ...)
{
    va_list args;
    va_start(args, s);
    int r = vsnprintf(buf, buf_len, s, args);
    va_end(args);
    return r;
}

boolean M_StringCopy(char *dest, const char *src, size_t dest_size)
{
    snprintf(dest, dest_size, "%s", src);
    return strlen(src) < dest_size;
}

boolean M_StringConcat(char *dest, const char *src, size_t dest_size)
{
    size_t offset = strlen(dest);
    if (offset > dest_size)
        offset = dest_size;
    return M_StringCopy(dest + offset, src, dest_size - offset);
}

/* Unlike the game's, unique per process: renders run in parallel. */
char *M_TempFile(char *s)
{
    char *name = malloc(strlen(s) + 40);
    sprintf(name, "/tmp/sndlab-%d-%s", (int) getpid(), s);
    return name;
}

boolean M_WriteFile(char *name, void *source, int length)
{
    FILE *f = fopen(name, "wb");
    if (f == NULL)
        return false;
    size_t n = fwrite(source, 1, length, f);
    fclose(f);
    return n == (size_t) length;
}

void *Z_Malloc(int size, int tag, void *ptr)
{
    (void) tag; (void) ptr;
    return malloc(size);
}

void Z_Free(void *ptr)
{
    free(ptr);
}

/* A WAD read whole into memory */
static uint8_t *wad;
static uint32_t wad_nlumps, wad_dir;

static uint32_t le32(const uint8_t *p)
{
    return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t) p[3] << 24;
}

int W_CheckNumForName(char *name)
{
    for (int i = wad_nlumps - 1; i >= 0; i--)
        if (!strncasecmp((char *) wad + wad_dir + 16 * i + 8, name, 8))
            return i;
    return -1;
}

int W_GetNumForName(char *name)
{
    int n = W_CheckNumForName(name);
    if (n < 0)
    {
        fprintf(stderr, "sndlab: lump %s not found\n", name);
        exit(1);
    }
    return n;
}

int W_LumpLength(unsigned int lump)
{
    return le32(wad + wad_dir + 16 * lump + 4);
}

void *W_CacheLumpNum(int lump, int tag)
{
    (void) tag;
    return wad + le32(wad + wad_dir + 16 * lump);
}

void *W_CacheLumpName(char *name, int tag)
{
    return W_CacheLumpNum(W_GetNumForName(name), tag);
}

void W_ReleaseLumpNum(int lump) { (void) lump; }
void W_ReleaseLumpName(char *name) { (void) name; }

static void LoadWad(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (f == NULL)
    {
        perror(path);
        exit(1);
    }
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    rewind(f);
    wad = malloc(size);
    if (wad == NULL || fread(wad, 1, size, f) != (size_t) size)
    {
        fprintf(stderr, "sndlab: cannot read %s\n", path);
        exit(1);
    }
    fclose(f);
    wad_nlumps = le32(wad + 4);
    wad_dir = le32(wad + 8);
}

/* SIGTERM or SIGINT: stop playing at once, but still close the stream and
   write the statistics. This is how the Sound Lab payload switches clips. */
static volatile sig_atomic_t stop_now;

static void OnSignal(int sig)
{
    (void) sig;
    stop_now = 1;
}

/* ---- command line ------------------------------------------------------------ */

static const char *ArgStr(char *name, int nth, const char *def)
{
    int p = M_CheckParmWithArgs(name, nth);
    return p ? myargv[p + nth] : def;
}

static int ArgNum(char *name, int nth, int def)
{
    const char *s = ArgStr(name, nth, NULL);
    return s != NULL ? atoi(s) : def;
}

/* ---- WAV output --------------------------------------------------------------- */

static FILE *wav_fp;
static uint32_t wav_frames;

static void put32(FILE *f, uint32_t v) { fputc(v, f); fputc(v >> 8, f); fputc(v >> 16, f); fputc(v >> 24, f); }
static void put16(FILE *f, uint32_t v) { fputc(v, f); fputc(v >> 8, f); }

static void WavHeader(unsigned int rate)
{
    rewind(wav_fp);
    fwrite("RIFF", 1, 4, wav_fp); put32(wav_fp, 36 + wav_frames * 2);
    fwrite("WAVEfmt ", 1, 8, wav_fp); put32(wav_fp, 16);
    put16(wav_fp, 1); put16(wav_fp, 1);
    put32(wav_fp, rate); put32(wav_fp, rate * 2);
    put16(wav_fp, 2); put16(wav_fp, 16);
    fwrite("data", 1, 4, wav_fp); put32(wav_fp, wav_frames * 2);
}

static void WavOpen(const char *path, unsigned int rate)
{
    wav_fp = fopen(path, "wb");
    if (wav_fp == NULL)
    {
        perror(path);
        exit(1);
    }
    WavHeader(rate);
}

static void WavWrite(const int16_t *buf, int frames)
{
    for (int i = 0; i < frames; i++)
        put16(wav_fp, (uint16_t) buf[i]);
    wav_frames += frames;
}

static void WavClose(unsigned int rate)
{
    WavHeader(rate);
    fclose(wav_fp);
}

/* ---- the buzzer, directly (test signals only) ---------------------------------- */

static int raw_fd = -1;

static void RawOpen(unsigned int rate)
{
    struct snd_pcm_hw_params p;
    struct snd_pcm_sw_params sw;
    const unsigned int period = 256, periods = 4;

    raw_fd = open("/dev/snd/pcmC0D0p", O_WRONLY);
    if (raw_fd < 0)
    {
        perror("/dev/snd/pcmC0D0p");
        exit(1);
    }

    memset(&p, 0, sizeof(p));
    for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_MASK - SNDRV_PCM_HW_PARAM_FIRST_MASK; i++)
        memset(p.masks[i].bits, 0xff, sizeof(p.masks[i].bits));
    for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_INTERVAL - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL; i++)
        p.intervals[i].max = ~0U;
    p.rmask = ~0U;
    p.info = ~0U;

#define MASK(n, bit) do { struct snd_mask *m = &p.masks[(n) - SNDRV_PCM_HW_PARAM_FIRST_MASK]; \
        memset(m->bits, 0, sizeof(m->bits)); m->bits[(bit) >> 5] = 1U << ((bit) & 31); } while (0)
#define INTERVAL(n, v) do { struct snd_interval *iv = &p.intervals[(n) - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL]; \
        iv->min = iv->max = (v); iv->openmin = iv->openmax = 0; iv->integer = 1; } while (0)
    MASK(SNDRV_PCM_HW_PARAM_ACCESS, SNDRV_PCM_ACCESS_RW_INTERLEAVED);
    MASK(SNDRV_PCM_HW_PARAM_FORMAT, SNDRV_PCM_FORMAT_S16_LE);
    INTERVAL(SNDRV_PCM_HW_PARAM_CHANNELS, 1);
    INTERVAL(SNDRV_PCM_HW_PARAM_RATE, rate);
    INTERVAL(SNDRV_PCM_HW_PARAM_PERIOD_SIZE, period);
    INTERVAL(SNDRV_PCM_HW_PARAM_PERIODS, periods);

    if (ioctl(raw_fd, SNDRV_PCM_IOCTL_HW_PARAMS, &p) < 0)
    {
        perror("HW_PARAMS");
        exit(1);
    }

    memset(&sw, 0, sizeof(sw));
    sw.tstamp_mode = SNDRV_PCM_TSTAMP_NONE;
    sw.period_step = 1;
    sw.avail_min = period;
    sw.start_threshold = period;
    sw.stop_threshold = period * periods;
    sw.boundary = period * periods;
    while (sw.boundary * 2 <= 0x7fffffffUL - period * periods)
        sw.boundary *= 2;
    if (ioctl(raw_fd, SNDRV_PCM_IOCTL_SW_PARAMS, &sw) < 0
     || ioctl(raw_fd, SNDRV_PCM_IOCTL_PREPARE) < 0)
    {
        perror("SW_PARAMS/PREPARE");
        exit(1);
    }
}

static void RawWrite(const int16_t *buf, unsigned int frames)
{
    while (frames > 0)
    {
        struct snd_xferi x = { .result = 0, .buf = (void *) buf, .frames = frames };
        if (ioctl(raw_fd, SNDRV_PCM_IOCTL_WRITEI_FRAMES, &x) < 0)
        {
            if (errno == EINTR)
                continue;
            if (errno == EPIPE && ioctl(raw_fd, SNDRV_PCM_IOCTL_PREPARE) == 0)
                continue;
            perror("write");
            exit(1);
        }
        buf += x.result;
        frames -= x.result;
    }
}

/* Emit to the WAV file or the buzzer, whichever this run uses. */
static void Emit(const int16_t *buf, int frames)
{
    if (wav_fp != NULL)
        WavWrite(buf, frames);
    else
        RawWrite(buf, frames);
}

static int tone_square;         /* -square */

/* A tone of `ms` milliseconds with 5 ms fades, or silence if hz is 0. */
static void EmitTone(unsigned int rate, double hz, int ms, int level_pct)
{
    int16_t buf[256];
    int total = (int) ((int64_t) rate * ms / 1000), fade = rate / 200, done = 0;
    double amp = 32767.0 * level_pct / 100.0;

    while (done < total && !stop_now)
    {
        int n = total - done < 256 ? total - done : 256;
        for (int i = 0; i < n; i++)
        {
            int k = done + i;
            double env = 1.0;
            if (k < fade) env = (double) k / fade;
            if (total - k < fade) env = (double) (total - k) / fade;
            double w = hz > 0 ? sin(2.0 * M_PI * hz * k / rate) : 0;
            if (tone_square)
                w = w > 0 ? 1.0 : w < 0 ? -1.0 : 0;
            buf[i] = (int16_t) lrint(amp * env * w);
        }
        Emit(buf, n);
        done += n;
    }
}

/* ---- CPU accounting -------------------------------------------------------------- */

typedef struct { uint64_t busy, irq, total; } cpu_t;

/* The first line of /proc/stat: user nice system idle iowait irq softirq */
static cpu_t CpuNow(void)
{
    cpu_t c = { 0, 0, 0 };
    unsigned long long v[8] = { 0 };
    FILE *f = fopen("/proc/stat", "r");

    if (f != NULL)
    {
        if (fscanf(f, "cpu %llu %llu %llu %llu %llu %llu %llu %llu",
                   &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6], &v[7]) >= 7)
        {
            for (int i = 0; i < 8; i++)
                c.total += v[i];
            c.busy = c.total - v[3] - v[4];
            c.irq = v[5] + v[6];
        }
        fclose(f);
    }
    return c;
}

static double Now(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

static void Stats(double wall, cpu_t before)
{
    cpu_t after = CpuNow();
    struct rusage ru;
    char line[1024];
    int len;
    double total = (double) (after.total - before.total);

    getrusage(RUSAGE_SELF, &ru);
    len = snprintf(line, sizeof(line),
                   "wall %.2f s | process %.0f ms | system busy %.1f%% irq %.1f%% |",
                   wall,
                   (ru.ru_utime.tv_sec + ru.ru_stime.tv_sec) * 1e3
                     + (ru.ru_utime.tv_usec + ru.ru_stime.tv_usec) / 1e3,
                   total > 0 ? 100.0 * (after.busy - before.busy) / total : 0.0,
                   total > 0 ? 100.0 * (after.irq - before.irq) / total : 0.0);
    for (int i = 1; i < myargc && len < (int) sizeof(line) - 2; i++)
        len += snprintf(line + len, sizeof(line) - len, " %s", myargv[i]);
    printf("%s\n", line);

    const char *path = ArgStr("-stats", 1, NULL);
    if (path != NULL)
    {
        FILE *f = fopen(path, "a");
        if (f != NULL)
        {
            fprintf(f, "%s\n", line);
            fclose(f);
        }
    }
}

/* ---- scenes ------------------------------------------------------------------------- */

enum { EV_SFX, EV_VOL, EV_STOP, EV_MUSIC, EV_MUSVOL, EV_MUSSTOP, EV_PAUSE, EV_RESUME,
       EV_MUSICMODE, EV_END };

typedef struct {
    int ms, type, chan, value;
    char name[16];
} event_t;

#define MAX_EVENTS 4096
#define MAX_SOUNDS 128

static event_t events[MAX_EVENTS];
static int num_events;
static sfxinfo_t sounds[MAX_SOUNDS];
static int num_sounds;
static void *song;

static sfxinfo_t *FindSound(const char *name)
{
    for (int i = 0; i < num_sounds; i++)
        if (!strcasecmp(sounds[i].name, name))
            return &sounds[i];
    if (num_sounds == MAX_SOUNDS)
    {
        fprintf(stderr, "sndlab: too many different sounds\n");
        exit(1);
    }
    sfxinfo_t *s = &sounds[num_sounds++];
    memset(s, 0, sizeof(*s));
    snprintf(s->name, sizeof(s->name), "%.8s", name);
    s->lumpnum = pager_sound_module.GetSfxLumpNum(s);
    return s;
}

static void LoadScript(const char *path)
{
    char line[256], type[16], arg[64];
    FILE *f = fopen(path, "r");
    int lineno = 0;

    if (f == NULL)
    {
        perror(path);
        exit(1);
    }
    while (fgets(line, sizeof(line), f) != NULL && num_events < MAX_EVENTS)
    {
        event_t *e = &events[num_events];
        int ms, a = 0, b = 0, n;

        lineno++;
        if (line[0] == '#' || sscanf(line, "%d %15s%n", &ms, type, &n) < 2)
            continue;
        memset(e, 0, sizeof(*e));
        e->ms = ms;
        arg[0] = 0;

        if (!strcmp(type, "sfx") && sscanf(line + n, "%d %63s %d", &a, arg, &b) == 3)
        {
            e->type = EV_SFX; e->chan = a; e->value = b;
        }
        else if (!strcmp(type, "vol") && sscanf(line + n, "%d %d", &a, &b) == 2)
        {
            e->type = EV_VOL; e->chan = a; e->value = b;
        }
        else if (!strcmp(type, "stop") && sscanf(line + n, "%d", &a) == 1)
        {
            e->type = EV_STOP; e->chan = a;
        }
        else if (!strcmp(type, "music") && sscanf(line + n, "%63s %d", arg, &a) >= 1)
        {
            e->type = EV_MUSIC; e->value = a;
        }
        else if (!strcmp(type, "musvol") && sscanf(line + n, "%d", &a) == 1)
        {
            e->type = EV_MUSVOL; e->value = a;
        }
        else if (!strcmp(type, "musstop"))
        {
            e->type = EV_MUSSTOP;
        }
        else if (!strcmp(type, "pause"))
        {
            e->type = EV_PAUSE;
        }
        else if (!strcmp(type, "resume"))
        {
            e->type = EV_RESUME;
        }
        else if (!strcmp(type, "musicmode") && sscanf(line + n, "%d", &a) == 1)
        {
            e->type = EV_MUSICMODE; e->value = a;
        }
        else if (!strcmp(type, "end"))
        {
            e->type = EV_END;
        }
        else
        {
            fprintf(stderr, "sndlab: %s:%d: not understood: %s", path, lineno, line);
            exit(1);
        }
        snprintf(e->name, sizeof(e->name), "%s", arg);
        num_events++;
    }
    fclose(f);
}

static int game_vol = 8;        /* -gamevol: the game's sliders, 0-15 */
static int music_vol = 8;       /* -musicvol: the music slider, if it differs */

/* A volume from a scene, which was recorded with the sliders at 8, as the
   game would send it with the sliders at game_vol. */
static int Vol(int v)
{
    v = v * game_vol / 8;
    return v > 127 ? 127 : v;
}

static void Apply(const event_t *e)
{
    switch (e->type)
    {
        case EV_SFX:
            pager_sound_module.StartSound(FindSound(e->name), e->chan, Vol(e->value), 128);
            break;
        case EV_VOL:
            pager_sound_module.UpdateSoundParams(e->chan, Vol(e->value), 128);
            break;
        case EV_STOP:
            pager_sound_module.StopSound(e->chan);
            break;
        case EV_MUSIC:
        {
            int lump = W_GetNumForName((char *) e->name);
            if (song != NULL)
            {
                pager_music_module.StopSong();
                pager_music_module.UnRegisterSong(song);
            }
            song = pager_music_module.RegisterSong(W_CacheLumpNum(lump, 0), W_LumpLength(lump));
            if (song == NULL)
                fprintf(stderr, "sndlab: %s: the music module would not take it\n", e->name);
            else
                pager_music_module.PlaySong(song, e->value != 0);
            break;
        }
        case EV_MUSVOL:
        {
            int v = e->value * music_vol / 8;
            pager_music_module.SetMusicVolume(v > 127 ? 127 : v);
            break;
        }
        case EV_MUSSTOP:
            if (song != NULL)
            {
                pager_music_module.StopSong();
                pager_music_module.UnRegisterSong(song);
                song = NULL;
            }
            break;
        case EV_PAUSE:
            pager_music_module.PauseMusic();
            break;
        case EV_RESUME:
            pager_music_module.ResumeMusic();
            break;
        case EV_MUSICMODE:
            I_PagerSound_SetMusic(e->value);
            break;
    }
}

static int RunScene(void)
{
    const char *wav = ArgStr("-wav", 1, NULL);
    int from = ArgNum("-from", 1, 0);
    int len = ArgNum("-len", 1, 0);
    int end = 0, next = 0;
    cpu_t cpu0;
    double t0;

    LoadWad(ArgStr("-wad", 1, "doom1.wad"));
    LoadScript(ArgStr("-script", 1, ""));

    for (int i = 0; i < num_events; i++)
    {
        if (events[i].type == EV_END)
        {
            end = events[i].ms;
            num_events = i;
            break;
        }
        if (events[i].ms + 1500 > end)
            end = events[i].ms + 1500;
    }
    if (len > 0)
        end = from + len;

    game_vol = ArgNum("-gamevol", 1, 8);
    if (game_vol < 0) game_vol = 0;
    if (game_vol > 15) game_vol = 15;
    music_vol = ArgNum("-musicvol", 1, game_vol);
    if (music_vol < 0) music_vol = 0;
    if (music_vol > 15) music_vol = 15;

    pager_sound_offline = wav != NULL;
    if (!pager_sound_module.Init(true))
    {
        fprintf(stderr, "sndlab: the sound module did not start\n");
        return 1;
    }
    pager_music_module.Init();
    /* as the game: the setup is chosen once the module is up */
    if (ArgStr("-music", 1, NULL) != NULL)
        I_PagerSound_SetMusic(ArgNum("-music", 1, 0));
    pager_music_module.SetMusicVolume(100);

    cpu0 = CpuNow();
    t0 = Now();

    /* Before the window: music still starts (from its beginning), effects
       that would already be over do not. */
    for (; next < num_events && events[next].ms < from; next++)
        if (events[next].type == EV_MUSIC || events[next].type == EV_MUSVOL
            || events[next].type == EV_MUSICMODE)
            Apply(&events[next]);

    if (wav != NULL)
    {
        unsigned int rate = I_PagerSound_Rate();
        int64_t total = (int64_t) (end - from) * rate / 1000;
        int16_t buf[PAGER_SND_PERIOD];
        const char *audible = ArgStr("-audible", 1, NULL);
        FILE *spans = audible != NULL ? fopen(audible, "w") : NULL;
        int since = -1, ms = from;

        if (audible != NULL && spans == NULL)
        {
            fprintf(stderr, "sndlab: cannot write %s\n", audible);
            return 1;
        }

        WavOpen(wav, rate);
        for (int64_t frame = 0; frame < total; frame += PAGER_SND_PERIOD)
        {
            boolean active;

            ms = from + (int) (frame * 1000 / rate);
            for (; next < num_events && events[next].ms <= ms; next++)
                Apply(&events[next]);
            active = I_PagerSound_Render(buf);
            WavWrite(buf, PAGER_SND_PERIOD);

            if (active && since < 0)
                since = ms;
            else if (!active && since >= 0)
            {
                if (spans != NULL)
                    fprintf(spans, "%d %d\n", since, ms);
                since = -1;
            }
        }
        WavClose(rate);
        if (spans != NULL)
        {
            if (since >= 0)
                fprintf(spans, "%d %d\n", since, from + (int) (total * 1000 / rate));
            fclose(spans);
        }
    }
    else
    {
        for (;;)
        {
            int ms = from + (int) ((Now() - t0) * 1000);
            for (; next < num_events && events[next].ms <= ms; next++)
                Apply(&events[next]);
            if (ms >= end || stop_now)
                break;
            usleep(2000);
        }
    }

    if (song != NULL)
        pager_music_module.StopSong();
    if (wav == NULL && !stop_now)
        usleep(150000);                 /* let the last period play out */
    pager_music_module.Shutdown();
    pager_sound_module.Shutdown();

    Stats(Now() - t0, cpu0);
    return 0;
}

static int RunSignal(void)
{
    const char *wav = ArgStr("-wav", 1, NULL);
    unsigned int rate = ArgNum("-sndrate", 1, 16000);
    int level = ArgNum("-level", 1, 50);
    cpu_t cpu0 = CpuNow();
    double t0 = Now();

    if (wav != NULL)
        WavOpen(wav, rate);
    else
        RawOpen(rate);

    tone_square = M_CheckParm("-square") != 0;

    if (M_CheckParmWithArgs("-tone", 2))
    {
        EmitTone(rate, ArgNum("-tone", 1, 1000), ArgNum("-tone", 2, 500), level);
    }
    else if (M_CheckParmWithArgs("-beeps", 3))
    {
        int count = ArgNum("-beeps", 2, 3), ms = ArgNum("-beeps", 3, 300);

        for (int i = 0; i < count; i++)
        {
            EmitTone(rate, ArgNum("-beeps", 1, 2700), ms, level);
            EmitTone(rate, 0, ms, 0);
        }
    }
    else if (M_CheckParmWithArgs("-steps", 4))
    {
        double hz0 = ArgNum("-steps", 1, 500), hz1 = ArgNum("-steps", 2, 7000);
        int count = ArgNum("-steps", 3, 24), ms = ArgNum("-steps", 4, 250);

        /* Marker, so a recording can be lined up: 4 kHz, then a pause */
        EmitTone(rate, 4000, 150, level);
        EmitTone(rate, 0, 350, 0);
        for (int i = 0; i < count; i++)
        {
            double hz = hz0 * pow(hz1 / hz0, count > 1 ? (double) i / (count - 1) : 0);
            EmitTone(rate, hz, ms, level);
            EmitTone(rate, 0, ms, 0);
        }
    }
    else
    {
        EmitTone(rate, 0, ArgNum("-silence", 1, 3000), 0);
    }

    if (wav != NULL)
    {
        WavClose(rate);
    }
    else
    {
        ioctl(raw_fd, stop_now ? SNDRV_PCM_IOCTL_DROP : SNDRV_PCM_IOCTL_DRAIN);
        close(raw_fd);
    }
    Stats(Now() - t0, cpu0);
    return 0;
}

int main(int argc, char **argv)
{
    myargc = argc;
    myargv = argv;
    signal(SIGTERM, OnSignal);
    signal(SIGINT, OnSignal);

    if (M_CheckParmWithArgs("-tone", 2) || M_CheckParmWithArgs("-steps", 4)
     || M_CheckParmWithArgs("-beeps", 3) || M_CheckParmWithArgs("-silence", 1))
        return RunSignal();

    if (!M_CheckParmWithArgs("-script", 1))
    {
        fprintf(stderr,
                "usage: sndlab -wad WAD -script FILE [-from MS] [-len MS] [-wav FILE]\n"
                "              [-stats FILE] [the game's sound options]\n"
                "       sndlab -tone HZ MS | -steps HZ0 HZ1 COUNT MS | -silence MS\n"
                "              [-level PCT] [-sndrate HZ] [-wav FILE]\n");
        return 1;
    }
    return RunScene();
}
