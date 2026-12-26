# Source-only integration: local router services

* Candidate based on pinned LuCI df794c7f69361641195a4b336634d1b1c918099c.
* At the next **authorized** build, include the exact names in packages.txt in
  public-packages.txt and do not retain the etherwake exclusion. This
  intentionally uses only the existing etherwake binary, not the stock
  luci-app-wol ACL which offers independent execution options; the custom
  page reuses upstream host hints.
* The kmod-only fragment is the minimal explicit addition to both SoC
  .config files. Package dependency closure selects USB networking,
  USB serial, WDM, WWAN and other required prerequisites. Use same-source
  target APKs only, run make defconfig and reject missing requested symbols.
* Before calling imagebuilder-packages.py, run
  `python3 tools/local-services/verify-ib.py "$WORK_DIR/ib"`.
* Immediately after all overlay files and pinned fetched templates are
  staged, but before generating the LuCI cache hash:
  `bash tools/local-services/stage.sh "$WORK_DIR/source/files" "$luci_pin"`.
  The stage script preserves the verified source mode (0644), rejects
  changed patch anchors and checks JS syntax. The new UI and backend are
  included in the content-based generation hash. On final rootfs, compare
  the new pages/menu/ACL/RPC helper against the staged files.
* The current DAE Nokia MD installed database has kernel
  6.18.67~40c45756c07de82cf86d5bbbc45ec159-r1 and none of the requested USB
  printer/modem modules. Both pinned upstream an7581/an7583 defconfigs
  mark the required kmods unselected; do not assume a foreign package
  repository provides matching module binaries. The artifact inventory
  verifier is mandatory to establish exact availability. No build has been
  triggered by this source-only branch.
* p910nd default package config is disabled and runs non-root. Native view
  relocated to System; devices chosen only from existing /dev/usb/lp*
  and bind address from current LAN IPv4; no auto package installation.
  Existing p910nd settings are preserved. Do not expose unauthenticated
  TCP 9100–9102 publicly; test on actual printer.
* USB network page discovers the actual USB/cdc-wdm driver and userspace
  protocol capability. The optional saved cellular interface is disabled
  with no routes, DNS, firewall exposure or network reload; it cannot
  overwrite an existing network. Use native network editor for activation
  (PIN/authentication, carrier configuration, metric, IPv6 and WAN zone).
* NTP stays in System → System → Time Synchronization. Native sysntpd
  client and server are reused; server requires a validated local interface.
  Redirect is an explicitly confirmed native firewall4 DNAT without
  address/destination zone, scoped to a validated single-network LAN or
  guest zone, UDP 123, inet family. No NAT OUTPUT or WAN redirect. One
  managed redirect; standard upstream NTP candidate status shown, not a
  claim of synchronized clock. Disable this redirect before switching the
  server off or changing bind. Nonstandard multi-interface zones require
  manual setup instead. Existing rules are not overwritten. This does not
  change native default NTP client, nor enable local service on upgrade.
* Real device USB presence/port power differs by board/profile. Do not infer
  external USB access from a populated USB controller, firmware feature
  or USB-SFP variant. Runtime inventory only reports devices that the kernel
  actually enumerates. Hardware, fw4/nft packets IPv4 and IPv6, and end-to-end
  operator failover remain mandatory test gates.

### Verified prior CI diagnostics (no builds triggered)
Run 51939351476 artifacts 17916471822 (AN7581) and 17919270841 (AN7583):
- pin c2dec6dfb81255ba739eec13f186573318316fb8, Linux 6.18.67.
- AN7581 vermagic 40c45756c07de82cf86d5bbbc45ec159; AN7583 vermagic
  6b3526e163dc473cdcc7bf0008322d65.
- Both final kernel configs explicitly set USB_USBNET, USB_ACM,
  USB_PRINTER and USB_SERIAL to n. Neither compatible IB can include these
  uncompiled drivers. Both diagnostic .packageinfo inventories contain
  all requested package names. The USB printer gate specifically requires
  PACKAGE_printer-support=y: it supplies group lp and printer hotplug
  permissions and is not selected automatically by kmod-usb-printer.
- Pinned Nokia MD common DTS specifies both USB controller nodes enabled,
  two ports and shared 5 V power regulator; USB1 is USB2-only; the MD
  USB-SFP profile also limits USB0 to USB2 (shared PCS/SFP). This does not
  prove physical access, sufficient power or modem compatibility.
