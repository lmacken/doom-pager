/*
 * fb_pace_probe.c - How many frames actually reach the panel?
 *
 * write() to /dev/fb0 returns immediately; fbtft pushes later from a
 * deferred-io worker. This probe writes full frames at a fixed pace and
 * counts completed panel flushes via the SPI statistics counter, for both
 * the async (write only) and sync (write + fsync) paths.
 *
 * Firmware 2.1.0: one full-frame flush = MSGS_PER_FLUSH spi_sync messages
 * (override with argv[1] if the driver changes again).
 *
 * Also times partial-height writes + fsync to see whether the driver pushes
 * only the dirty rows.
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
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <sys/ioctl.h>
#include <linux/fb.h>

#define STAT "/sys/bus/spi/devices/spi1.0/statistics/spi_sync"

static long now_us(void) {
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1000000L + ts.tv_nsec / 1000;
}

static long spi_count(void) {
	char b[32] = {0};
	int fd = open(STAT, O_RDONLY);
	if (fd < 0) return -1;
	read(fd, b, sizeof(b) - 1);
	close(fd);
	return atol(b);
}

static void sleep_until(long t_us) {
	struct timespec ts = { t_us / 1000000L, (t_us % 1000000L) * 1000L };
	clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
}

int main(int argc, char **argv) {
	int per_flush = argc > 1 ? atoi(argv[1]) : 6;
	int fd = open("/dev/fb0", O_RDWR);
	if (fd < 0) { perror("fb0"); return 1; }
	struct fb_var_screeninfo v;
	struct fb_fix_screeninfo f;
	ioctl(fd, FBIOGET_VSCREENINFO, &v);
	ioctl(fd, FBIOGET_FSCREENINFO, &f);
	size_t fbsize = f.line_length * v.yres;
	uint8_t *buf = malloc(fbsize);
	const double secs = 4.0;

	printf("mode   target  written/s  flushes/s  avg_call_ms  max_call_ms\n");
	static const int rates[] = { 15, 20, 25, 28, 30, 35, 50, 70, 0 };
	for (int sync = 0; sync <= 1; sync++) {
		for (int r = 0; rates[r]; r++) {
			long period = 1000000L / rates[r];
			usleep(200000);
			long c0 = spi_count();
			long t0 = now_us(), next = t0, tot = 0, mx = 0;
			int n = 0;
			while (now_us() - t0 < (long)(secs * 1e6)) {
				memset(buf, (n * 37) & 0xFF, fbsize);
				long a = now_us();
				lseek(fd, 0, SEEK_SET);
				write(fd, buf, fbsize);
				if (sync) fsync(fd);
				long d = now_us() - a;
				tot += d; if (d > mx) mx = d;
				n++;
				next += period;
				long now = now_us();
				if (next < now) next = now;   /* can't keep up: don't burst */
				else sleep_until(next);
			}
			double el = (now_us() - t0) / 1e6;
			usleep(150000);                   /* let a trailing flush land */
			long c1 = spi_count();
			printf("%-6s %6d  %9.1f  %9.1f  %11.2f  %11.2f\n",
			       sync ? "fsync" : "async", rates[r], n / el,
			       (c1 - c0) / (double)per_flush / el,
			       tot / 1000.0 / n, mx / 1000.0);
		}
	}

	/* Partial updates: does a smaller dirty region flush faster? */
	printf("\npartial-height write + fsync (rows from top):\n");
	static const int pct[] = { 100, 75, 50, 25, 10, 0 };
	for (int p = 0; pct[p]; p++) {
		size_t len = (size_t)(v.yres * pct[p] / 100) * f.line_length;
		long c0 = spi_count(), sum = 0;
		for (int i = 0; i < 30; i++) {
			memset(buf, (i * 53 + p) & 0xFF, len);
			long a = now_us();
			lseek(fd, 0, SEEK_SET);
			write(fd, buf, len);
			fsync(fd);
			sum += now_us() - a;
		}
		printf("  %3d%% (%6zu bytes): %6.2f ms/flush, %.1f spi msgs/flush\n",
		       pct[p], len, sum / 30.0 / 1000.0, (spi_count() - c0) / 30.0);
	}
	free(buf);
	close(fd);
	return 0;
}
