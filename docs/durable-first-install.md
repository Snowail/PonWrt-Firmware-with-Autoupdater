# Graphite first-install handoff v2 (Nokia MD UBI only)

The exact existing provisioning UBI volume is dynamic ID 127, two 126976-byte
LEBs (253952 bytes), no new partition. The authenticated migration controller
nominates a record only after same-session stock export and FIP/BOSA/RI/FIT
write/readback. The bootloader accepts only a pristine erased volume and
checks the actual payload each boot before exposing the selected record digest
in DT chosen property `ponwrt,install-handoff-v2` (64 lowercase hex + NUL).

The canonical ASCII record is:

```
GRAPHITE-MD-HANDOFF-V2
layout=<64hex>
session=<32hex>
token=<64hex>
transaction=<32hex>
bosa=<64hex>
bosa_full=<64hex>
ri=<64hex>
ri_full=<64hex>
fit_bytes=<decimal>
fit=<64hex>
fip_bytes=<decimal>
fip=<64hex>
sha256=<64hex>
```

Each line ends LF; digest is SHA-256 of preceding bytes including LF,
excluding digest line. All remaining volume bytes must be FF; layout is the
recovery session's layout ID, not a post-boot fixed UBI fingerprint. The
token is the assistant's authenticated transcript HMAC bearer proof, **not**
the key, and the digest itself is only corruption detection. The receiver
also requires the U-Boot accepted marker and independently checks exact
standard board/DT/image, MTD, UBI and character device identity, live hashes,
padded sizes, health, pair-format and quarantine gates. FIT is bounded to
128 MiB, dynamic ceil size; FIP bounded to 1 MiB, static 9 LEB. The root-only
receipt writer validates both pair volumes twice, logical hashes and FF tail.
Receipt and private proof sidecar are fsync'd along with parent directory
and verified again; only the exact previously double-read provisioning
record can be erased. Recheck FF after erase. Neither receiver nor guard
writes BOSA, RI, FIT, FIP, or other volume.

The idempotent writer uses an exclusive in-RAM lock and atomic rename after
fsync. Retry accepts identical receipt only, refuses conflicts. A crash before
receipt or during proof sidecar creation leaves the UBI record pending.
A crash after successful erase can regenerate the local proof from the private
root 0600 sidecar only if the exact existing receipt and live payload still
match. Unknown/stale/corrupt or unhealthy provisioning is never rewritten or
silently ignored. Manual setup/recovery remains available; no false receipt.
A failed or interrupted erase can require manual recovery, rather than
rewriting ambiguous data.

The v1 volatile capsule path and local GET /cgi-bin/graphite-install-proof
body (64hex token + LF) remain compatible. V2 only exposes proof after receipt
and sidecar sync and successful erase, or safe post-erase revalidation.
Proof endpoint remains first 600 s of boot, setup pending, local management
subnet, no inputs. Proof sidecar excluded from native sysupgrade backup lists,
including -c/-o; explicit completion/skip and later boot cleanup delete it.
Native sysupgrade image validation (including --force) and online update
block pending or unrecognized provisioning, but allow absent or verified
all-FF volumes; config backup/restore remains available. Current U-Boot card
remains read-only and future write entry must invoke the same guard.
