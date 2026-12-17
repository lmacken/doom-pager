/* alsa_ctl_probe.c - list the Pager sound card's mixer controls and values
 * (raw ioctls; no libasound on the device).  Usage: alsa_ctl_probe [value]
 * With an argument, sets the first integer control to that value.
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
#include <sys/ioctl.h>
#include <sound/asound.h>

int main(int argc, char **argv) {
	int fd = open("/dev/snd/controlC0", O_RDWR);
	if (fd < 0) { perror("controlC0"); return 1; }
	struct snd_ctl_elem_id ids[16];
	struct snd_ctl_elem_list l;
	memset(&l, 0, sizeof(l));
	l.space = 16; l.pids = ids;
	if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_LIST, &l) < 0) { perror("ELEM_LIST"); return 1; }
	for (unsigned i = 0; i < l.used; i++) {
		struct snd_ctl_elem_info inf;
		struct snd_ctl_elem_value v;
		memset(&inf, 0, sizeof(inf)); inf.id = ids[i];
		memset(&v, 0, sizeof(v)); v.id = ids[i];
		ioctl(fd, SNDRV_CTL_IOCTL_ELEM_INFO, &inf);
		ioctl(fd, SNDRV_CTL_IOCTL_ELEM_READ, &v);
		printf("'%s' type=%d count=%u", ids[i].name, inf.type, inf.count);
		if (inf.type == SNDRV_CTL_ELEM_TYPE_INTEGER) {
			printf(" range=%ld..%ld value=%ld", inf.value.integer.min,
			       inf.value.integer.max, v.value.integer.value[0]);
			if (argc > 1) {
				v.value.integer.value[0] = atol(argv[1]);
				if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_WRITE, &v) < 0) perror(" write");
				else printf(" -> set %s", argv[1]);
			}
		}
		printf("\n");
	}
	return 0;
}
