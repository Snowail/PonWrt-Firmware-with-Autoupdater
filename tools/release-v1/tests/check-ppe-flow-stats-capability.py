#!/usr/bin/env python3
"""Compile the optional capability probe against controlled feature states."""
import pathlib, subprocess, tempfile
root = pathlib.Path(__file__).resolve().parents[1]
patch = root / "kernel/optional/ppe-flow-stats-capability.patch"
lines = patch.read_text().splitlines()
start = lines.index("+const char *airoha_ppe_flow_stats_capability(struct airoha_ppe *ppe)")
end = next(i for i in range(start, len(lines)) if lines[i] in ("+}", " }"))
fn = "\n".join(line[1:] for line in lines[start:end+1])
src = r'''
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
struct airoha_npu { void *stats; };
struct airoha_eth { bool direct, an7583; struct airoha_npu *npu; };
struct airoha_ppe { struct airoha_eth *eth; bool hw_initialized; void *foe_stats; };
static bool enabled;
static int depth;
#define IS_ENABLED(x) enabled
#define READ_ONCE(x) (x)
#define rcu_dereference(x) (assert(depth == 1), (x))
#define rcu_read_lock() (++depth)
#define rcu_read_unlock() (--depth)
#define airoha_ppe_use_cpu_init(e) ((e)->direct)
#define airoha_is_7583(e) ((e)->an7583)
''' + fn + r'''
int main(void) {
    int region;
    struct airoha_npu npu = {0};
    struct airoha_eth eth = {0};
    struct airoha_ppe ppe = {.eth = &eth};
    #define CHECK(s) do { assert(!strcmp(airoha_ppe_flow_stats_capability(&ppe), s)); assert(depth == 0); } while (0)
    for (int mask=0; mask<64; mask++) {
        eth.direct = mask & 1;
        eth.an7583 = mask & 2;
        enabled = mask & 4;
        ppe.hw_initialized = mask & 8;
        eth.npu = mask & 16 ? &npu : NULL;
        npu.stats = mask & 32 ? &region : NULL;
        for (int dma=0; dma<2; dma++) {
            ppe.foe_stats = dma ? &region : NULL;
            if (eth.direct) CHECK("unsupported-direct-init");
            else if (eth.an7583) CHECK("unsupported-an7583");
            else if (!enabled) CHECK("disabled-by-config");
            else if (!ppe.hw_initialized) CHECK("ppe-not-initialized");
            else if (!eth.npu || !npu.stats || !dma) CHECK("npu-counter-region-unavailable");
            else CHECK("counter-region-present-unqualified");
        }
    }
}
'''
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    (d/"probe.c").write_text(src)
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(d/"probe.c"),"-o",str(d/"probe")], check=True)
    subprocess.run([str(d/"probe")], check=True)
print("128 capability cases passed")
