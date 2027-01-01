# PON userspace compatibility delta

Base: [pbs05/openwrt-pon-userspace cce9d75](https://github.com/pbs05/openwrt-pon-userspace/tree/cce9d756742487b378749c606b30e13ee9b0f093).

The OAM/CTC session-reset logic incorporates GPL-2.0-only code from
[naoki66/OpenWrt_ONU_CONFIG 93a36b1](https://github.com/naoki66/OpenWrt_ONU_CONFIG/commit/93a36b106aec9ef66072c653f11981010efce34f),
adapted to the locked source. OMCI now checks mapping and carrier observations
periodically and clears stale retransmission/deferred retry state at observed
mapping changes. Existing OLT-request processing and same-epoch deferred
Alloc-ID handling are retained. No periodic blind MIB replay, forced OLT
re-registration, calibration or identity changes, or kernel retention-guard
changes are included.

The package versions of airoha-pond, luci-app-pon and its Chinese translation receive distinct revised
release numbers. Rebuild both packages against the patched source when preparing
an ImageBuilder feed; unmodified upstream APKs do not contain this change.
Actual OLT/kernel retention and automatic cross-epoch MIB replay remain
hardware-qualification work.

## Explicit optical authentication

The native control init and OMCI daemon now honor the optional
`pon.<linked OMCI section>.auth_mode` (loid or password). A legacy unset
mode retains both previous runtime credentials. An explicit LOID mode sends
the native supported all-zero PLOAM Registration-ID, not the saved password;
explicit password mode suppresses the retained LOID/password only in the
OMCI protocol agent's runtime identity. The common optical serial and
stored credentials are unchanged. EPON uses its separate CTC protocol.
No automatic migration or change on old configurations.

The exact combined patch is selected on pristine cce9d75; the separately
pinned incremental patch permits verified source trees carrying the earlier
observer/recovery delta. Both are checked against complete signed-build input
digests. Required revised packages: airoha-ponctl 0.2.0-r2 and airoha-pond
0.3.0-r4. Their root-owned marker files are checked by Graphite UI and signed
native receipt. The Basic UI derives the mode from newly supplied credentials; leaving credentials blank retains the saved configuration. The source-built native packages are required for that behavior.
