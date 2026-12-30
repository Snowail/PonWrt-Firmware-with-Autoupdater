# SPDX-License-Identifier: Apache-2.0
include $(TOPDIR)/rules.mk
PKG_NAME:=ponwrt-tv
PKG_VERSION:=0.1.0
PKG_RELEASE:=12
PKG_LICENSE:=Apache-2.0
PKG_LICENSE_FILES:=LICENSE
include $(INCLUDE_DIR)/package.mk

define Package/ponwrt-tv
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Experimental independent LAN-only IPTV PWA
  PKGARCH:=all
  DEPENDS:=+uhttpd +libustream-openssl +lua +luci-lib-nixio +luci-lib-jsonc +curl +openssl-util +nftables-json +ip-full +flock +bind-dig +libuci-lua +ponwrt-ui-system +ponwrt-ui-services +luci-app-ponwrt-iptv
endef

define Package/ponwrt-tv/conffiles
/etc/config/ponwrt_tv
endef

define Build/Compile
endef

define Package/ponwrt-tv/install
	$(CP) ./root/* $(1)/
	$(INSTALL_DATA) ./LICENSE $(1)/usr/share/ponwrt-tv/LICENSE
	$(INSTALL_DATA) ./vendor-lock.json $(1)/usr/share/ponwrt-tv/vendor-lock.json
endef

$(eval $(call BuildPackage,ponwrt-tv))
