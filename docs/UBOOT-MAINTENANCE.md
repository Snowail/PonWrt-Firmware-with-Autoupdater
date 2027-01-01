# U-Boot maintenance (Graphite)

如无必要，不要更新。 There is no periodic bootloader update check and no
automatic bootloader write. The Professional Backup & Update panel has a
manual check; an applicable enrolled image is downloaded and verified, and
an explicit confirmation of version and SHA-256 is required before a stage-2
FIP write. Firmware and bootloader upgrades are separate transactions.

## Enrollment and current limits

The shipped trust file is deliberately disabled: enabled=0, update_enabled=0.
No production public key or signed update asset is enrolled in 1.0. The panel can report the running independently verified bootloader version. Online download and write require a subsequent signed enrollment.
Existing status/backup remains available on exact standard Nokia MD/MF UBI
layouts. Stock MF, USB-SFP variants, other models and unverified layouts
are not enrolled. A candidate requires independent real-device qualification
and a future firmware source revision enrolling the exact board.

Runtime releases use canonical MAJOR.MINOR.PATCH (each component 0–9999,
no leading zeros), and paired NUL-terminated device-tree markers
/chosen/ponwrt,uboot-release, /chosen/ponwrt,uboot-source and OC ABI 1.
The running U-Boot must erase inherited markers and emit its compiled
release/source independently of environment variables. Older bootloaders
without the release marker remain unknown; never infer a running version
from a download, installed FIP, filesystem version or FIT metadata. Graphite U-Boot 1.0.0 source-built release emits its own version/source/build markers; the standard MD running marker and read-only version display have been verified.

Future enrollment must pin in immutable per-profile firmware assets:
- enabled=1/update_enabled=1, exact board, signed release tag,
  pubkey_sha256, patch_sha256.
- from_version, target_version, from_fip_sha256, target_fip_sha256,
  runtime.<version>.source for explicitly recognized running versions.
- ed25519-public.pem (actual Ed25519 key whose SHA matches enrollment).

Schema 2 signed canonical ASCII LF manifest, fixed board asset and detached
64-byte Ed25519 signature, exact field order:

    schema=2
    provider=Snowail/Graphite-U-Boot
    tag=uboot-...
    board=nokia,xg-040g-md-ubi
    soc=an7581
    layout=spi-nand-ubi-v1
    from_version=...
    from_fip_sha256=...
    version=...
    source_marker=...
    patch_sha256=...
    size=...
    sha256=...
    asset=an7581-nokia-xg-040g-md-bl31-u-boot.fip

Every field must match exact enrollment. Schema 1/2 remain bounded to 522240
bytes, BL31+BL33 only. The new provider is the independent Graphite U-Boot
repository; an explicitly pinned old provider is supported for legacy formats.

For a separately enrolled standard Nokia MD LAN1 PHY stage2 image, the
immutable trust file must additionally set target_fip_format=md-lan1-phy-v1
and exact runtime.<version>.build hashes for both running and target releases.
The new schema 3 signed manifest inserts the fields source_build and format
after source_marker. Source marker is the OC ABI marker, not the compiled
revision; /chosen/ponwrt,uboot-build must be the independently enrolled exact
40-hex revision with one NUL terminator. The verified image contains exactly
BL31, compressed BL33 and the 147456-byte pinned external PHY component in
canonical order, 1024-byte alignment and zero padding with final exact length;
maximum 1 MiB under the exact static FIP volume geometry. The parser verifies
the PHY payload against its fixed SHA-256 in addition to the signed whole
image hash. No larger legacy asset, raw eight-PEB bootstrap, cross-board
image, USB/SFP variant or other extra component is accepted by this path.
Production enrollment remains disabled.
The private temporary stage is invalidated by a new check; explicit install
rechecks signature, hash, exact source FIP, geometry and provisioning.
Only the discovered static FIP volume is passed to ubiupdatevol. No BL2,
environment, calibration, provisioning or partition-layout writes. There is
no claim of atomic rollback on power failure. The persistent interruption
marker requires exact newly booted version/source and complete target FIP
before it is cleared; successful write/readback alone is not boot success.
Native firmware upgrades and bootloader writes mutually exclude via file lock.

## Firmware dependency

Only where necessary, emit minimum_uboot as a canonical string in the
native sysupgrade image's fwtool JSON metadata BEFORE image signing/hash
and in that profile's etc/ponwrt-version build metadata. Artifact collection
requires the native field to match the advertised field, then propagates it
to the device-specific catalog. Existing releases omit it. Announcements
show the minimum and next action; the online worker rejects unmet dependencies
before flash, and a native local/manual sysupgrade check on actual image
metadata rejects unmet dependencies even with force. A dependency cannot
trigger a combined flash; update U-Boot explicitly, reboot, verify actual
running version, then retry firmware.

Source-only fixtures use generated Ed25519 keys, regular-file fake devices,
synthetic sysfs and mock reboot/ubiupdatevol. No actual bootloader write,
production enrollment, image assembly or publication occurred.
