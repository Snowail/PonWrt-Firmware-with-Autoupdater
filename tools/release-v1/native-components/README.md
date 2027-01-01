# Source-built native components

The exact PON source delta is applied by the existing feed preparation
(`tools/release-v1/pon-userspace/apply.py`). The native firmware build also
selects omcproxy from the exact pinned OpenWrt recipe and the native
`ponwrt-vlan-probe` package from the reviewed `tools/vlan-probe/probe.c`.

## Fresh base

`build-ponwrt.sh` with the normal all-device ImageBuilder export now:
1. verifies and applies the exact PON feed delta;
2. compiles the native components along with the normal upstream packages;
3. checks source revision, post-patch file digests, omcproxy recipe/mirror
   digests, probe source/recipe digests, and all six actual APK signatures,
   architecture, package versions, dependencies and PON view/menu/ACL hashes;
4. exports the source-bound `native-components.json` in the base's
   `sha256sums`, without exporting the private signing key.

Assembly consumes the authenticated base receipt, checks each original signed
archive again and selects exact native roots. Revised PON files remain under
the original native Professional owners; the existing exact menu/calibration
guards still apply. The signed solver refuses wrong retained versions before
image generation and firmware lock pins every revised archive identity.
Final verification checks the signed selected packages, actual root files and
their exact bytes in the final FIT SquashFS. Two tracked Graphite-owned PON
calibration helper overrides and four staged menu/ACL/form files are checked
explicitly against their corresponding sources (not ignored).

## Reusing an older reviewed kernel base

An older base has no source-built native receipt. A separate source build
using the pinned recipes/toolchain may export a self-contained component bundle:

```sh
python3 tools/release-v1/native-components/provenance.py collect \
  <exact-prepared-native-source-tree> <new-bundle-dir> an7581 --bundle
sha256sum <new-bundle-dir>/native-components.json
```

The source tree must have completed the six native package recipe builds;
this collector does not build anything or synthesize package metadata.
Pass the independently approved manifest digest explicitly to assembly:
```sh
export PONWRT_NATIVE_COMPONENT_BUNDLE=<bundle-dir>
export PONWRT_NATIVE_COMPONENT_BUNDLE_SHA256=<approved receipt sha256>
```
Assembly validates the manifest, the original APK signatures, exact source hashes and dependencies before copying packages. A fresh base can use its own authenticated receipt. A separately compiled bundle must bind the selected SoC and base source, not merely its CPU architecture.

The receipt complements the final profile-specific ABI, FIT SquashFS content, firmware package lock and hardware validation. See [the 1.0 source/build reference](../../../docs/build/GRAPHITE-1.0-NATIVE.md).
