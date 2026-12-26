# Lucky optional / lightweight service candidate (source only)

The three independent signed-feed applications replace the default Lucky
runtime: ddns-scripts 2.8.7-r5 + services + Cloudflare, natmap 20260214-r1,
xfrpc 5.11.1004-r1, LuCI apps, zh-cn and libevent2/core/openssl 2.1.13-r1.
All 14 exact package identities, dependency lists, file hashes, signed-index
hashes, payload hashes and trusted key hash are in inputs.json. The old actual
Nokia MD DAE image's existing ImmortalWrt snapshots public key independently
verified all three indexes. Individual ordinary OpenWrt/ImmortalWrt APKs are
authenticated by the signed index; their ADB package hashes were recomputed
and matched, with full-file SHA256 additionally pinned. Staging only uses
a temporary assembly-only signing key, never installed on the router.

The signed upstream example UCI defaults are not acceptable as production
defaults: xfrpc had a disabled third-party FRPS hostname, port 7000, an SSH
proxy and remote port 6000; NATMap had a public example STUN and bind port
8080; DDNS shipped demo provider records. The derived configuration contains
no service/third-party endpoint, node or credentials. DDNS autostart is disabled;
NATMap and xfrpc UCI remain explicitly disabled, no new firewall rules or
port opening. User-preserved setup is not overwritten on sysupgrade.
xfrpc's stock LuCI used a different disabled section and generic proxy
types not consumed correctly by its init. The exact hash-checked patch
maps the UI to common.enabled plus per-proxy enabled default 0 and
dispatches generic tcp/http/https configuration. Actual xfrpc syntax
verification precedes daemon startup; private atomic 0600 config and
explicit server address/port are required. Existing typed sections remain.
DDNS provider downloads require HTTPS with CA verification, bounded
atomic replacement and safe provider identifiers; mutating executable
RPC permissions move from read ACL to scoped write ACL. Packaged providers
are available without a network download.

This bundle deliberately retains the exact light APK version pins in
world. The overlay hardening changes init/UI/helper files which a raw
package upgrade can overwrite. A reviewed bundle/lock refresh should
precede upgrades; no blanket apk upgrade or disabling signature checks.
Snapshot indexes are pinned; if they advance or an old asset disappears,
stage fails closed until reviewed. No new kernel feed is added, only
matching user-space ABI, no system library replaced; base libevent
candidate may be reused only when exact name/architecture/version match.

## Verified source-only checks

* Old actual Nokia MD kernel ABI 6.18.67~40c45756c07de82cf86d5bbbc45ec159-r1.
  Host APK 3.0.15 and actual ARM APK 3.0.5 signature verification and solver:
  only 14 packages added. Host real no-scripts installation 289 -> 303
  packages, no removals or existing package upgrades. No device accessed.
* Independently compressed complete signed closure (XZ/256KiB, same as
  firmware): 364,544 B (0.35 MiB), Lucky binary's previous actual stored
  block bytes 14,308,597 B (13.65 MiB). Net reduction about 13.3 MiB,
  prior core estimate 47.5 -> about 34.2 MiB before other new modules,
  actual firmware size still unmeasured.
* Actual ARM NATMap 20260214-r1 sent a loopback STUN Binding Request,
  accepted fixture XOR-MAPPED-ADDRESS and printed the synthetic mapping
  198.51.100.5:ephemeral. No public STUN service used. Actual ARM xfrpc
  5.11.1004-r1 loaded the old firmware libraries and validated an INI
  test proxy using its own parser. Verified official FRPS v0.72.1 started
  listening on explicit loopback, but xfrpc terminated before network login
  because this sandbox denies netlink interface enumeration. A netns could
  not enable its loopback either. End-to-end FRPS interoperability cannot
  be claimed; no external/real user server was contacted.
* Real offline staging entrypoint with all signed original packages, and
  actual old-image metadata base fixture. Tests execute derived xfrpc
  init with mocked UCI/procd and actual ARM config parser, DDNS HTTPS,
  traversal/failure-preserves-file guard, actual LuCI module render, and
  retained Lucky feed migration gates. No firmware build or service start
  on a real device.

## Existing Lucky installations

The old updater excludes ROM-default packages even when restoring manually
installed packages. Removing default Lucky does not automatically reinstall
it, and cannot preserve active forwarding/DDNS/ACME/reverse proxy/WoL or
other functions. First migration must intentionally stop/migrate old Lucky
and test from local LAN, use the read-only preflight and independently back
up private config. Default /etc/config/lucky, /etc/config/lucky.daji/
and /etc/lucky/ are explicitly preserved for subsequent upgrades; custom
config paths and outside certificate/key locations need a secure independent
backup before the first migration. No user configuration/cron is deleted.
Existing signed Lucky repository/public key, daily checks and optional
package-only build/fetch/verify paths remain. Choose Lucky from the standard
APK package page if needed. This does not publish the earlier Lucky
watchdog/privacy test patch to the production feed.
