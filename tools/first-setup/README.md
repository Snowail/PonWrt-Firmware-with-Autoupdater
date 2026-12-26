# First setup guide V1 (source-only)

An intentionally read-only guide for the device, optical registration,
calibration backup checks, and native WAN configuration. The only write
RPC marks the guide skipped or complete; it changes only
`/etc/ponwrt-setup.state` (0600, atomically replaced, retained by sysupgrade).
It does not upload, download or read calibration image bytes, write a
partition, attach/create UBI, alter PON/network settings, or perform an
external connectivity probe. It never calls the old `airoha-pon-data write`
or `pon-board-identity` helpers. Use the native UI for settings. Completing
the guide is **not** an assertion that verification, recovery or registration
succeeded.

The allowed 19 profiles and sizes are derived from
[pbs05/ponwrt c2dec6d 03_pon_data](https://github.com/pbs05/ponwrt/blob/c2dec6dfb81255ba739eec13f186573318316fb8/target/linux/airoha/base-files/etc/board.d/03_pon_data),
AN7581/AN7583 configs and DTS. Requires agreement between actual board name,
DT compatible + variant, board.json model/targets and the installed image
metadata. Nokia standard and USB-SFP device-tree variants differ; MF stock
uses individual MTD while MD/TF/MF UBI use static bosa/ri volumes. Other
boards may have factory, source dsd or reservearea; original stock image
formats can require conversion and must not simply be renamed. Reserved UBI
capacity is rounded to logical eraseblocks and is not image length.

Only kernel sysfs metadata for already-existing targets is inspected. A
present target is *not* evidence of valid content or same-device provenance.
Unknown device, missing/ambiguous targets, missing UBI, unexpected static
volume flags/sizes, and invalid status are explicitly reported with no
automatic discovery writes. The native PON CLI's status fields and netifd
status are reduced to allowlisted enums and booleans: no SN, MAC, credentials,
IP addresses, raw optical data, or raw errors in the RPC response.

The guide can be opened again via the menu, with read-only sessions allowed
to browse but not mark completion. The first-use invitation is passive, only
on a clearly fresh/default installation; both upgrade restore archive markers
and existing non-default settings are checked. A clean installation with no
marker or unusual settings can always open the guide manually. Use the
first-use status marker to suppress notifications after a retained-config
upgrade; no redirect.

Source integration: `overlay/etc/uci-defaults/94-ponwrt-first-setup` runs after
the existing default LAN setup. `tools/ponwrt-banner.ut` loads a separate
notice module after LuCI login. Existing native routes
`admin/network/pon/{config,status}`, `admin/network/network`,
`admin/network/diagnostics` (or compatibility aliases) remain accessible.
The guide is the first entry under the optical category `admin/pon/setup`;
`admin/system/ponwrt_setup` is an untitled compatibility alias. Its own ACL
is independent of the native PON pages, whose original ACL/UCI dependencies
remain; the old PON root link still opens status. The passive invitation is
limited to `admin/status/overview`, not every configuration page. The RPC ACL has only
`ponwrt.setup intro/status` (read) and `mark` (write).
The cache manifest includes the RPC helper and all new LuCI resources.

Validation, without hardware or firmware build:
```
python3 -B tests/test-first-setup.py
# Optional wrapper executes prior verified target ARM64 JSONFilter in QEMU:
PONWRT_TEST_JSONFILTER=/path/to/arm64-jsonfilter-wrapper python3 -B tests/test-first-setup.py
node tests/test-first-setup-ui.js
```
The shell tests execute actual helper/defaults code on isolated synthetic
board/sysfs fixtures, either with a mock implementing the exact JSONFilter expressions
or a test-only wrapper running actual target JSONFilter under QEMU.
The JS test executes the guide and notice with native-like DOM/RPC mocks.
Target firmware runtime, real NAND/UBI, live physical optical connection,
actual menu rendering and preservation of existing user configurations after
flash require future authorized test firmware and hardware validation.
