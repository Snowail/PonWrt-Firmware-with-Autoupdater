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

## Independent viewer addition

The optional independent browser viewer includes [mpegts.js 1.8.0](https://github.com/xqq/mpegts.js/tree/v1.8.0), Apache-2.0 (upstream license adjacent to the bundled JavaScript). NPM upstream tarball: https://registry.npmjs.org/mpegts.js/-/mpegts.js-1.8.0.tgz, SHA512 in base64:
`ZtujqtmTjWgcDDkoOnLvrOKUTO/MKgLHM432zGDI8oPaJ0S+ebPxg1nEpDpLw6I7KmV/GZgUIrfbWi3qqEircg==`.
Bundled `mpegts-1.8.0.js` SHA256 `e998f7a6cec5fcab56ac14e8c22d61a42565c1ebf7174b3fda078343eda6cab0`.
It is loaded locally, only when starting playback. No remote library, channel database,
operator credentials, HLS instructions, EPG/logo requests, or channel sources are
included. The private LAN playlist accepts IPv4 UDP/RTP multicast records only.
The download URL requires a random rotating token and an IPv4 peer in the
configured private LAN subnet, with the matching LAN host header. Playback uses
the same-origin CGI solely for a saved multicast channel at the confirmed local
udpxy endpoint, with no redirect or user-supplied HTTP destination. The HTTP guard
permits local loopback in addition to br-lan; WAN and other ingress stay denied.
The relay does not transcode; it has a ten-minute upper bound, and uhttpd may
enforce shorter CGI timeouts, so VLC/Kodi/IINA are preferred for uninterrupted
viewing. Actual carrier streams, browser MSE codecs and uhttpd CGI lifetime must
be verified on hardware.
