/*
 * insncount.c - QEMU plugin: how much work does the guest do per frame?
 *
 * Counts the guest instructions qemu executes and writes the running count
 * out each time the guest makes a marker system call, which the test
 * backend (doomgeneric_headless.c, -marks) does at the start and end of
 * every frame it presents. The numbers are exact and the same on every run,
 * so a change of a fraction of a percent in the cost of a frame shows,
 * where the wall-clock time of an emulated run would hide it in noise.
 *
 * With cache=1 it also models the first-level caches of the Pager's CPU and
 * counts the misses. That is several times slower.
 *
 * What it is not: a timing model. An instruction count knows nothing of
 * the cost of a multiply against an add, of a mispredicted branch, of the
 * time the kernel spends in a system call. It says whether the game does
 * more or less work than before, not what the frame rate will be.
 *
 * Options (-plugin insncount.so,out=FILE[,cache=1][,dsize=..,isize=..]):
 *   out=FILE     where to write (required)
 *   cache=1      model the caches
 *   dsize, isize cache sizes in KB (32 and 64: the MT7628's, by its data
 *                sheet; check against "dmesg | grep -i cache" on a Pager)
 *   ways, line   associativity and line size in bytes (4 and 32)
 *
 * Output, one record per line:
 *   m KIND VALUE INSNS [DMISS IMISS]   at a marker
 *   total INSNS [DMISS IMISS]          at exit
 *
 * A marker is prctl(MARK_MAGIC, kind, value): an option number the kernel
 * does not know, so on a real system the call just fails.
 *
 * The count is taken per translated block: an instruction in the delay
 * slot of a "branch likely" that is not taken counts although it does not
 * execute. The game is one thread; nothing here is locked.
 *
 * Built by tests/run against the interface of qemu 7.2 (see Containerfile).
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
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

#define MARK_MAGIC 0x444f4f4d   /* "DOOM" */

static uint64_t insns;
static FILE *out;

/* ---- cache model: set-associative, least recently used ---- */

typedef struct {
    uint32_t *tag;      /* sets * ways; 0 = empty (tags are stored +1) */
    uint32_t *used;     /* when each way was last touched */
    unsigned sets, ways, shift;
    uint32_t clock;
    uint64_t misses;
} cache_t;

static int model;
static cache_t dcache, icache;

static void cache_init(cache_t *c, unsigned kb, unsigned ways, unsigned line)
{
    unsigned shift = 0;

    while ((1u << shift) < line)
        shift++;
    c->shift = shift;
    c->ways = ways;
    c->sets = kb * 1024 / line / ways;
    c->tag = calloc(c->sets * ways, sizeof(uint32_t));
    c->used = calloc(c->sets * ways, sizeof(uint32_t));
}

static inline void cache_touch(cache_t *c, uint32_t addr)
{
    uint32_t line = addr >> c->shift;
    uint32_t *tag = c->tag + (line % c->sets) * c->ways;
    uint32_t *used = c->used + (line % c->sets) * c->ways;
    unsigned i, victim = 0;

    c->clock++;
    for (i = 0; i < c->ways; i++) {
        if (tag[i] == line + 1) {
            used[i] = c->clock;
            return;
        }
        if (used[i] < used[victim])
            victim = i;
    }
    c->misses++;
    tag[victim] = line + 1;
    used[victim] = c->clock;
}

static void on_mem(unsigned int vcpu, qemu_plugin_meminfo_t info,
                   uint64_t vaddr, void *udata)
{
    (void)vcpu; (void)info; (void)udata;
    cache_touch(&dcache, (uint32_t)vaddr);
}

/* udata: the block's first line and how many lines it covers */
static void on_tb_exec(unsigned int vcpu, void *udata)
{
    uintptr_t u = (uintptr_t)udata;
    uint32_t line = (uint32_t)(u >> 8);
    unsigned n = u & 0xff;

    (void)vcpu;
    while (n--)
        cache_touch(&icache, line++ << icache.shift);
}

/* ---- */

static void on_tb_trans(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    size_t n = qemu_plugin_tb_n_insns(tb);

    (void)id;
    qemu_plugin_register_vcpu_tb_exec_inline(tb, QEMU_PLUGIN_INLINE_ADD_U64,
                                             &insns, n);
    if (model) {
        uint64_t start = qemu_plugin_tb_vaddr(tb);
        uint64_t first = start >> icache.shift;
        uint64_t last = (start + n * 4 - 1) >> icache.shift;
        size_t i;

        qemu_plugin_register_vcpu_tb_exec_cb(tb, on_tb_exec,
            QEMU_PLUGIN_CB_NO_REGS,
            (void *)(uintptr_t)((first << 8) | (last - first + 1)));
        for (i = 0; i < n; i++)
            qemu_plugin_register_vcpu_mem_cb(qemu_plugin_tb_get_insn(tb, i),
                on_mem, QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_RW, NULL);
    }
}

static void on_syscall(qemu_plugin_id_t id, unsigned int vcpu, int64_t num,
                       uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4,
                       uint64_t a5, uint64_t a6, uint64_t a7, uint64_t a8)
{
    (void)id; (void)vcpu; (void)num;
    (void)a4; (void)a5; (void)a6; (void)a7; (void)a8;
    if ((uint32_t)a1 != MARK_MAGIC)
        return;
    if (model)
        fprintf(out, "m %u %u %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                (unsigned)a2, (unsigned)a3, insns, dcache.misses, icache.misses);
    else
        fprintf(out, "m %u %u %" PRIu64 "\n", (unsigned)a2, (unsigned)a3, insns);
}

static void at_exit(qemu_plugin_id_t id, void *udata)
{
    (void)id; (void)udata;
    if (model)
        fprintf(out, "total %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                insns, dcache.misses, icache.misses);
    else
        fprintf(out, "total %" PRIu64 "\n", insns);
    fclose(out);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,
                                           const qemu_info_t *info,
                                           int argc, char **argv)
{
    unsigned dsize = 32, isize = 64, ways = 4, line = 32;
    const char *path = NULL;
    int i;

    (void)info;
    for (i = 0; i < argc; i++) {
        if (!strncmp(argv[i], "out=", 4))
            path = argv[i] + 4;
        else if (!strncmp(argv[i], "cache=", 6))
            model = atoi(argv[i] + 6) != 0 || !strcmp(argv[i] + 6, "on");
        else if (!strncmp(argv[i], "dsize=", 6))
            dsize = atoi(argv[i] + 6);
        else if (!strncmp(argv[i], "isize=", 6))
            isize = atoi(argv[i] + 6);
        else if (!strncmp(argv[i], "ways=", 5))
            ways = atoi(argv[i] + 5);
        else if (!strncmp(argv[i], "line=", 5))
            line = atoi(argv[i] + 5);
        else {
            fprintf(stderr, "insncount: unknown option %s\n", argv[i]);
            return -1;
        }
    }
    if (!path || !(out = fopen(path, "w"))) {
        fprintf(stderr, "insncount: out=FILE is required and must be writable\n");
        return -1;
    }
    if (model) {
        if (!dsize || !isize || !ways || line < 4) {
            fprintf(stderr, "insncount: bad cache geometry\n");
            return -1;
        }
        cache_init(&dcache, dsize, ways, line);
        cache_init(&icache, isize, ways, line);
    }
    qemu_plugin_register_vcpu_tb_trans_cb(id, on_tb_trans);
    qemu_plugin_register_vcpu_syscall_cb(id, on_syscall);
    qemu_plugin_register_atexit_cb(id, at_exit, NULL);
    return 0;
}
