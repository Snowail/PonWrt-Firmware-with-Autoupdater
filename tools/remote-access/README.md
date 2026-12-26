# Unified remote access menu (source only)

Services → 远程访问 contains four native LuCI tab routes, not a tabbed form
combining multiple UCI configurations:

* admin/services/remote-access/ddns → ddns/overview (the native detail/edit
  modal remains within the DDNS view).
* admin/services/remote-access/natmap → natmap.
* admin/services/remote-access/xfrpc → xfrpc.
* admin/services/remote-access/zerotier → firstchild:
  config → zerotier/config, interface → zerotier/interface (read only).

The exact old paths admin/services/{ddns,natmap,xfrpc} and
admin/vpn/zerotier{,/config,/interface} remain callable as native dispatcher
aliases, without title or firstchild eligibility, so no duplicate top-level
entry is shown. They are server-internal dispatch aliases, not new forms or
HTTP redirect endpoints. Per-app ACLs, ZeroTier UCI dependency and native
view action paths stay intact. Each route additionally requires its actual
program, view and ACL file; the structural parent uses the dispatcher
filesystem OR alternatives. The parent intentionally has no new ACL
grant: native firstchild resolution enforces the specific child ACL. If
the session has no app permission, no child is authorized (the structural
parent may still be shown by the native theme when packages exist).
If an app is removed, its package-owned menu is removed and/or the
program and view dependency prevents showing the tab. Other apps remain
available. Native menu cache refresh is retained.

No UCI config, daemon, RPC ACL, ZeroTier address logic or view script
has been modified. Each native view still has its own form and normal
Save/Reset. Save & Apply continues normal LuCI global pending-change
queue semantics, not an artificial per-package transaction guarantee.
The ZeroTier interface information view has no Save/Reset handlers.

## Provenance, staging and updates

The pinned LuCI commit df794c7f69361641195a4b336634d1b1c918099c,
Aurora a09fc305fc015f722ef4ad9ed07f8b3f29e3386e, source hashes, actual
signed light package menus/ACLs, actual older verified Nokia MD ZeroTier
LuCI package payload and generated menu hashes are recorded in inputs.json.
The ZeroTier menu and original ACL are byte-identical to the source from
the fixed LuCI commit. The installed APK metadata was
luci-app-zerotier 26.302.04020~df794c7 noarch. The two actual minified
native view script hashes are also locked. No third-party view code copied.

Stage runs after signed DDNS/NATMap/xfrpc APK staging, using the exact
verified local ImageBuilder's ZeroTier LuCI archive. Review fails closed
on a different source pin, archive version, ACL or original menu/view
bytes. The four new menu entries are written in the packages' own existing
menu JSON files. The native view/ACL bytes are copied unchanged to ensure
content versioning and actual HTTP 0644 checks; the structural parent is
independent. verify.py requires generated menu hashes plus unchanged
payload and no duplicate registered JSON route across the final image.
The light-package verifier accepts only the explicitly locked three
relocated menus, not arbitrary changes to its trusted APK payload.

The existing exact light APK version constraints and the new exact
ZeroTier LuCI APK constraint deliberately prevent blanket upgrade from
silently restoring the old individual menus, or undoing earlier light
service safety patches. ZeroTier core remains a separate package.
Review updated LuCI app menus/version/locks before replacing UI packages;
no change to independent Lucky APK feed or its scheduled checks.

## Source regression evidence

* Real signed light payload (prior verifications retained) and exact
  ZeroTier original bytes from the SHA256-verified old Nokia MD DAE test
  artifact. A minimal metadata fixture APK made from those old files
  exercised the stage.py entrypoint; this is not a rebuilt or release APK.
  Final menu/hash and original light checks pass. Corrupted original hash
  and a duplicate route fixture fail closed.
* test-remote-access.js executes real pinned LuCI getChildren and Aurora
  renderTabs/renderTabMenu in isolated DOM fixtures with all 16 package
  masks × 16 ACL masks (256), old title-less aliases, read-only ACL markers,
  actual four native tabs and two nested ZeroTier tabs.
* The four native view modules are loaded in an isolated JS VM unchanged;
  real pinned LuCI default handleSave/handleReset/handleSaveApply methods
  operate on the current view's .cbi-map fixture, not another app.
  Native global Apply semantics and read-only ZeroTier interface page
  remain intact.
* Existing unmanaged interface/ZeroTier IPv4/IPv6 source patch and tests
  remain unchanged.

No device login, package build, Image Builder run, kernel build, workflow
dispatch, production promotion, or firmware assembly was performed. True
browser/physical router RPC, live package uninstall/install, configuration
save/apply and network behavior are final authorized build/device checks.
