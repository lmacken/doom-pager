/*
 * fb_mmap_probe.c - Does fbtft push only the dirty rows when the frame is
 * updated through mmap (page-fault dirty tracking) instead of write()?
 * Times fsync after touching the top N% of rows, and counts SPI messages.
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
#include <sys/mman.h>
#include <linux/fb.h>

static long now_us(void) {
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1000000L + ts.tv_nsec / 1000;
}
static long spi_count(void) {
	char b[32] = {0};
	int fd = open("/sys/bus/spi/devices/spi1.0/statistics/spi_sync", O_RDONLY);
	if (fd < 0) return -1;
	read(fd, b, sizeof(b) - 1);
	close(fd);
	return atol(b);
}

int main(void) {
	int fd = open("/dev/fb0", O_RDWR);
	if (fd < 0) { perror("fb0"); return 1; }
	struct fb_var_screeninfo v;
	struct fb_fix_screeninfo f;
	ioctl(fd, FBIOGET_VSCREENINFO, &v);
	ioctl(fd, FBIOGET_FSCREENINFO, &f);
	size_t fbsize = f.line_length * v.yres;
	uint8_t *fb = mmap(NULL, fbsize, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (fb == MAP_FAILED) { perror("mmap"); return 1; }

	static const int pct[] = { 100, 84, 75, 50, 25, 10, 0 };
	printf("mmap + fsync, top N%% of rows touched:\n");
	for (int p = 0; pct[p]; p++) {
		size_t len = (size_t)(v.yres * pct[p] / 100) * f.line_length;
		long sum = 0, mx = 0, c0 = spi_count();
		const int N = 30;
		for (int i = 0; i < N; i++) {
			long a = now_us();
			memset(fb, (i * 29 + p * 7) & 0xFF, len);
			fsync(fd);
			long d = now_us() - a;
			sum += d; if (d > mx) mx = d;
		}
		printf("  %3d%%: %6.2f ms avg, %6.2f max, %.1f spi msgs/flush -> %.1f fps\n",
		       pct[p], sum / (double)N / 1000, mx / 1000.0,
		       (spi_count() - c0) / (double)N, 1e6 * N / sum);
	}
	/* Same, but the touched band is in the middle (rows 40%..60%) */
	{
		size_t off = (size_t)(v.yres * 40 / 100) * f.line_length;
		size_t len = (size_t)(v.yres * 20 / 100) * f.line_length;
		long sum = 0;
		for (int i = 0; i < 30; i++) {
			long a = now_us();
			memset(fb + off, (i * 31) & 0xFF, len);
			fsync(fd);
			sum += now_us() - a;
		}
		printf("  middle 20%% band: %6.2f ms avg\n", sum / 30.0 / 1000);
	}
	munmap(fb, fbsize);
	close(fd);
	return 0;
}
