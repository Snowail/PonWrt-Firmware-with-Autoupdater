include $(TOPDIR)/rules.mk
PKG_NAME:=ponwrt-vlan-probe
PKG_VERSION:=1.0.0
PKG_RELEASE:=1
PKG_LICENSE:=MIT
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)-$(PKG_VERSION)
include $(INCLUDE_DIR)/package.mk

define Package/ponwrt-vlan-probe
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Graphite bounded PADI-only VLAN discovery
  DEPENDS:=+libgcc
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	cp ./probe.c $(PKG_BUILD_DIR)/probe.c
endef

define Build/Compile
	$(TARGET_CC) -std=c11 -Os -Wall -Wextra -Werror -fPIE -pie -Wl,-z,relro,-z,now -o $(PKG_BUILD_DIR)/ponwrt-vlan-probe $(PKG_BUILD_DIR)/probe.c
endef

define Package/ponwrt-vlan-probe/install
	$(INSTALL_DIR) $(1)/usr/libexec
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/ponwrt-vlan-probe $(1)/usr/libexec/
endef

$(eval $(call BuildPackage,ponwrt-vlan-probe))
