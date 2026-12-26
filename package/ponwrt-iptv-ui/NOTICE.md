# IPTV derivative source notice

The network/VLAN layout and bridge-forward policy originate in
[pbs05/openwrt-pon-userspace/luci-app-iptv 0.1.0-r1](https://github.com/pbs05/openwrt-pon-userspace/tree/cce9d756742487b378749c606b30e13ee9b0f093/luci-app-iptv),
Apache-2.0, pinned by `tools/iptv-ui/upstream.json`. Source lock includes every
reviewed upstream file. This derivative does not install the upstream default
configuration or its init/apply script: that script unconditionally commits
network/firewall even in disabled mode and detaches selected LAN ports from
other interfaces and VLANs. The new planner rejects conflicts and only removes
the selected port from a simple br-lan list.

The executable exposes only status, preview, apply, confirm, rollback through
RPC; boot and timeout are local housekeeping commands. Confirmed settings are
stored root-only; pending full backups survive reboot, with 90-second detached
rollback. A staging cursor uses unguessable package aliases and a private secondary config directory (the pinned libuci retains its global default delta path), writes only temporary config, actual files are
atomically replaced after checks. Existing manual configs are not imported or
changed. Later external edits to a managed file cause an explicit conflict
instead of silently overwriting that file. In that rare case recovery may
require an administrator to reconcile configuration with the private backup.
No operator credentials, VLAN defaults, subscriptions, or source addresses
are shipped. A dedicated IPTV upstream and zone are preconditions for IGMP and
HTTP. HTTP guard uses a separate early nft input hook limited to the configured
LAN destination/port; direct mode omits igmpproxy automatic broad zone rules.

Tests: `lua5.1 tests/test-iptv-plan.lua`, `lua5.1 tests/test-iptv-txn.lua .`,
`node package/ponwrt-iptv-ui/tests/test-ui.js`. The original upstream license is
included as LICENSE. This source candidate has not been assembled or run on a
real router.
