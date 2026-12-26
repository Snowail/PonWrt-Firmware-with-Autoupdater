# SPDX-License-Identifier: Apache-2.0
# Derived from pbs05/openwrt-pon-userspace/luci-app-iptv, cce9d756742487b378749c606b30e13ee9b0f093.
include $(TOPDIR)/rules.mk
LUCI_NAME:=luci-app-ponwrt-iptv
LUCI_TITLE:=PonWrt unified IPTV settings
LUCI_DEPENDS:=+luci-base +luci-compat +luci-lib-nixio +luci-lib-jsonc +libuci-lua +firewall4 +kmod-nft-bridge +igmpproxy +udpxy +flock +curl @!PACKAGE_luci-app-iptv
LUCI_EXTRA_DEPENDS:=!luci-app-iptv
LUCI_PKGARCH:=all
LUCI_MINIFY_JS:=0
LUCI_MINIFY_LUA:=0
PKG_VERSION:=0.1.0
PKG_RELEASE:=3
PKG_LICENSE:=Apache-2.0
PKG_LICENSE_FILES:=LICENSE
include $(TOPDIR)/feeds/luci/luci.mk
# call BuildPackage
