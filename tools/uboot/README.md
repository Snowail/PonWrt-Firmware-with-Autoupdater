# PonWrt U-Boot / CPU trial (source-only)

Original patch against **pbs05/uboot-an758x 4686fb7f71d7a5f22a223b854fb0e5c291b48b48**.
No PonForge binary/code, no new CI dispatch, no compiled image, production
signer, release or real hardware verification. Apply source only with
tools/uboot/apply-source.sh /path/to/clean/pinned/upstream. It checks commit,
tree cleanliness and patch SHA. Future build must also lock cross-compilers
and Mbed TLS 3.4.1; upstream bundled TF-A is pinned by this commit.

Scope: exact Nokia MD UBI (AN7581), MF UBI (AN7583) only; stock MF, MD
USB-SFP, TF and other profiles rejected. Upstream MD/MF DTS declares SPI
NAND bl2 0x20000 then ubi 0xffe0000. Kconfig/env/ubi.c and
net/lwip/httpd.c:create_recovery_layout declare one static fip volume
(0x100000) and two redundant dynamic env volumes ubootenv/ubootenv2
(0x1f000). Verify actual device/SoC, parent MTD, sizes, volume names,
types, LEB sizes/count, corruption and update flags. No calibration,
identity, bosa, ri or BL2 writes/reads; normal sysupgrade unchanged.

## One-shot local CPU profile, always boot at stock

Default, absent, invalid, safe, inflight and confirmed states never write
environment or replay a candidate. U-Boot never programs PLL/voltage.
Future explicitly armed ponwrt_oc_profile=v1:pending:<MHz>:<32hex nonce>
is first consumed into v1:inflight using existing redundant env save,
at stock clocks. Only if save succeeds pass v1:trial:<MHz>:<nonce> to
Linux through /chosen. A reset before save has not seen a candidate;
after save, inflight cannot replay. FDT errors boot stock; recovery
is unchanged. Real reset/BL2/BL31 PLL initialization, power loss and
watchdog behavior must be proven physically.

Linux considers /chosen only a hint, not authentication or permission.
Board/chip ID/stock policy/+50 MHz max 1600/temperature gates and explicit
one-use authorization remain. Bounded eight-second four-worker low
priority SHA256 known-answer correctness checks with temperature and
frequency sampling, stop on operator request, thermal/sensor/readback,
hash/time failure; verified stock PLL+governor restoration while responsive.
A frozen CPU cannot be restored by userspace. A short pass is not proof of
long-term stability. Local successful test acknowledgement requires exact
nonce and frequency, recent success, no active overclock, stock CPU
readback, valid temperature/policy and local boot uptime, not Internet or
PPPoE. Explicit confirmation is RAM-only in this milestone; no Linux
environment writer or automatic persistent clocks. Future physical
qualification is required before adding a stock-only durable confirm/arm
writer. The prior explicit runtime-only PLL action remains available.

## Independent U-Boot card and signed asset gate

LuCI card is independent of normal firmware upgrade. It reports local
layout and bootloader marker (not signature/actual installed binary proof).
An authorized writable session confirms read-only backup of FIP and
both env volumes. Two reads compared; SHA256SUMS; 0700 temp directory,
0600 files, capped count and lock. Environments may contain sensitive
data; retrieve securely via trusted SSH before reboot. No generic LuCI
file RPC download, no calibration backup substituted for whole-flash backup.

Root-only future --verify uses immutable trust configuration. Shipped
trust.conf enabled=0; no real signer/assets; no network request. Future
reviewed firmware enrolls exact release tag + SHA256 of Ed25519 PEM public
key + source patch SHA, never downloaded keys. Fixed provider and exact
board-specific basename; only HTTPS including redirects, bounded downloads,
existing proxy through private curl config, detached Ed25519 signature of
canonical manifest (schema, provider, tag, board, SoC, layout, source,
patch SHA, size, SHA256, basename), actual asset hash and strict FIP TOC
(unique BL31+BL33, bounds/no overlap, terminator, no BL2/extras; conservative
0x7f800 window). Distribution signature does not replace hardware RSA
trust chain. Current LuCI verify/download/flash disabled; CLI verification
fixture is tested, no production asset. No automatic U-Boot writer exists.

Single FIP volume means power failure during a write can brick the device.
Before any future online writer: exact board/flash validation, trusted
signed build and physical recovery/BL2 compatibility tested, off-device
backup, independent two-stage confirmation, lock, preflight capacity,
only exact FIP volume, actual readback hash, no identity/calibration
changes, physical power-cut recovery. Until then use reviewed manual
board-specific web recovery procedure, never arbitrary upload/URL.

## Verification
Host-only actual decision header test (not full U-Boot):
cc -std=c99 -Wall -Wextra -Werror -I/path/to/upstream/arch/arm/mach-airoha tests/test-uboot-profile.c -o /tmp/profile-host-test && /tmp/profile-host-test
TEST_LUA=/path/to/lua5.1 python3 tests/test-uboot.py
The latter tests actual shell backend with isolated sysfs/volume/transport
and temporary Ed25519 key, real OpenSSL and Lua FIP parser. NPU prepare + actual
JS/RPC isolated tests exercise pass, stop, thermal, wrong hash, verified
rollback and explicit nonce-bound local acknowledgement. No real device
used; U-Boot binary not compiled, firmware not assembled.
