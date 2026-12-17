/*
 * alsa_probe.c - Interrogate the Pager's buzzer PCM (firmware 2.1.0+)
 * using raw kernel ALSA ioctls (the device ships no libasound).
 *
 *   alsa_probe            dump capabilities (HW_REFINE ranges)
 *   alsa_probe RATE CH FMT [HZ]
 *                         open with those params (FMT: u8|s16) and play a
 *                         1 s tone at HZ (default 2700), reporting timing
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
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <time.h>
#include <sys/ioctl.h>
#include <sound/asound.h>

#define DEV "/dev/snd/pcmC0D0p"

static void hw_any(struct snd_pcm_hw_params *p) {
	memset(p, 0, sizeof(*p));
	for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_MASK - SNDRV_PCM_HW_PARAM_FIRST_MASK; i++)
		memset(p->masks[i].bits, 0xff, sizeof(p->masks[i].bits));
	for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_INTERVAL - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL; i++) {
		p->intervals[i].min = 0;
		p->intervals[i].max = ~0U;
	}
	p->rmask = ~0U;
	p->info = ~0U;
}

static struct snd_interval *ival(struct snd_pcm_hw_params *p, int n) {
	return &p->intervals[n - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL];
}
static struct snd_mask *mask(struct snd_pcm_hw_params *p, int n) {
	return &p->masks[n - SNDRV_PCM_HW_PARAM_FIRST_MASK];
}
static void set_ival(struct snd_pcm_hw_params *p, int n, unsigned v) {
	struct snd_interval *i = ival(p, n);
	i->min = i->max = v; i->integer = 1;
	i->openmin = i->openmax = 0;
}
static void set_mask(struct snd_pcm_hw_params *p, int n, unsigned bit) {
	struct snd_mask *m = mask(p, n);
	memset(m->bits, 0, sizeof(m->bits));
	m->bits[bit >> 5] = 1U << (bit & 31);
}

static long now_us(void) {
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1000000L + ts.tv_nsec / 1000;
}

int main(int argc, char **argv) {
	int fd = open(DEV, O_WRONLY);
	if (fd < 0) { perror(DEV); return 1; }

	struct snd_pcm_info info;
	if (ioctl(fd, SNDRV_PCM_IOCTL_INFO, &info) == 0)
		printf("pcm: id='%s' name='%s'\n", info.id, info.name);
	int ver = 0;
	ioctl(fd, SNDRV_PCM_IOCTL_PVERSION, &ver);
	printf("protocol: %d.%d.%d\n", ver >> 16, (ver >> 8) & 0xff, ver & 0xff);

	struct snd_pcm_hw_params p;
	if (argc < 4) {
		hw_any(&p);
		if (ioctl(fd, SNDRV_PCM_IOCTL_HW_REFINE, &p) < 0) { perror("HW_REFINE"); return 1; }
		static const struct { int n; const char *s; } iv[] = {
			{ SNDRV_PCM_HW_PARAM_SAMPLE_BITS, "sample_bits" },
			{ SNDRV_PCM_HW_PARAM_CHANNELS, "channels" },
			{ SNDRV_PCM_HW_PARAM_RATE, "rate" },
			{ SNDRV_PCM_HW_PARAM_PERIOD_SIZE, "period_size" },
			{ SNDRV_PCM_HW_PARAM_PERIOD_BYTES, "period_bytes" },
			{ SNDRV_PCM_HW_PARAM_PERIODS, "periods" },
			{ SNDRV_PCM_HW_PARAM_BUFFER_SIZE, "buffer_size" },
			{ SNDRV_PCM_HW_PARAM_BUFFER_BYTES, "buffer_bytes" },
		};
		for (unsigned i = 0; i < sizeof(iv) / sizeof(iv[0]); i++)
			printf("%-13s %u .. %u\n", iv[i].s, ival(&p, iv[i].n)->min, ival(&p, iv[i].n)->max);
		printf("format mask   0x%08x  (U8=bit1 S16_LE=bit2 S16_BE=bit3)\n",
		       mask(&p, SNDRV_PCM_HW_PARAM_FORMAT)->bits[0]);
		printf("access mask   0x%08x  (MMAP_INT=bit0 RW_INT=bit3)\n",
		       mask(&p, SNDRV_PCM_HW_PARAM_ACCESS)->bits[0]);
		printf("info          0x%08x\n", p.info);
		/* Which common rates are accepted? */
		static const unsigned rates[] = { 8000, 11025, 16000, 22050, 32000, 44100, 48000, 0 };
		printf("rates ok:    ");
		for (int r = 0; rates[r]; r++) {
			hw_any(&p);
			set_ival(&p, SNDRV_PCM_HW_PARAM_RATE, rates[r]);
			if (ioctl(fd, SNDRV_PCM_IOCTL_HW_REFINE, &p) == 0) printf(" %u", rates[r]);
		}
		printf("\n");
		close(fd);
		return 0;
	}

	unsigned rate = atoi(argv[1]), ch = atoi(argv[2]);
	int s16 = !strcmp(argv[3], "s16");
	double hz = argc > 4 ? atof(argv[4]) : 2700.0;

	hw_any(&p);
	set_mask(&p, SNDRV_PCM_HW_PARAM_ACCESS, SNDRV_PCM_ACCESS_RW_INTERLEAVED);
	set_mask(&p, SNDRV_PCM_HW_PARAM_FORMAT, s16 ? SNDRV_PCM_FORMAT_S16_LE : SNDRV_PCM_FORMAT_U8);
	set_ival(&p, SNDRV_PCM_HW_PARAM_CHANNELS, ch);
	set_ival(&p, SNDRV_PCM_HW_PARAM_RATE, rate);
	if (ioctl(fd, SNDRV_PCM_IOCTL_HW_PARAMS, &p) < 0) { perror("HW_PARAMS"); return 1; }
	unsigned period = ival(&p, SNDRV_PCM_HW_PARAM_PERIOD_SIZE)->min;
	unsigned buffer = ival(&p, SNDRV_PCM_HW_PARAM_BUFFER_SIZE)->min;
	printf("granted: rate=%u ch=%u period=%u frames buffer=%u frames (%.1f ms)\n",
	       ival(&p, SNDRV_PCM_HW_PARAM_RATE)->min, ival(&p, SNDRV_PCM_HW_PARAM_CHANNELS)->min,
	       period, buffer, buffer * 1000.0 / rate);
	if (ioctl(fd, SNDRV_PCM_IOCTL_PREPARE) < 0) { perror("PREPARE"); return 1; }

	unsigned n = rate;                       /* 1 second */
	size_t fsz = (s16 ? 2 : 1) * ch;
	uint8_t *buf = malloc(n * fsz);
	for (unsigned i = 0; i < n; i++) {
		double s = sin(2 * M_PI * hz * i / rate);
		/* 20 ms fade in/out to avoid clicks */
		double e = 1.0, fade = rate * 0.02;
		if (i < fade) e = i / fade; else if (n - i < fade) e = (n - i) / fade;
		for (unsigned c = 0; c < ch; c++) {
			if (s16) ((int16_t *)buf)[i * ch + c] = (int16_t)(s * e * 30000);
			else buf[i * ch + c] = (uint8_t)(128 + s * e * 120);
		}
	}
	long t0 = now_us();
	unsigned done = 0, chunk = period;
	while (done < n) {
		struct snd_xferi x = { 0, buf + done * fsz, (n - done) < chunk ? (n - done) : chunk };
		if (ioctl(fd, SNDRV_PCM_IOCTL_WRITEI_FRAMES, &x) < 0) {
			printf("WRITEI errno=%d (%s) at frame %u\n", errno, strerror(errno), done);
			if (errno == EPIPE) { ioctl(fd, SNDRV_PCM_IOCTL_PREPARE); continue; }
			break;
		}
		done += x.result;
	}
	long t1 = now_us();
	ioctl(fd, SNDRV_PCM_IOCTL_DRAIN);
	long t2 = now_us();
	printf("wrote %u frames in %.1f ms, drain %.1f ms (expect ~1000 total)\n",
	       done, (t1 - t0) / 1000.0, (t2 - t1) / 1000.0);
	close(fd);
	return 0;
}
