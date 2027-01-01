# 游戏机自动更新屏蔽

所有平台默认关闭。按平台选择规则、全局或指定终端范围，再启用；可随时停用。仅版本检测优先，增强模式另加独立固件下载地址，整个平台模式可能影响商店与联机。功能依赖终端使用路由器 DNS；本机内置允许域名用于维持连通测试。

## 数据来源（2026-12-29 审阅）

- Sony：PS3 地区版本列表 [PS3 Developer wiki](https://www.psdevwiki.com/ps3/index.php?section=3&title=Playstation_Update_Package_%28PUP%29)，PS4 [版本列表](https://www.psdevwiki.com/ps4/Ps4-updatelist.xml)，PS5 [协议观察](https://github.com/Yelodress/understanding-ps5-domains)及[版本列表](https://www.psdevwiki.com/ps5/Updatelist.xml)，PS Vita [地区版本列表](https://www.psdevwiki.com/vita/Psp2-updatelist.xml)。由资料明确区分的 `fXX01.{ps3,ps4,ps5,psp2}.update.playstation.net` 地区命名规则展开 50 个检测域名；部分地区当前是否仍提供服务需实机确认。这一组不包含固件下载 `dXX01` 或 `pc` 域名。增强规则另含官方 [PS3](https://www.playstation.com/en-us/support/hardware/ps3/system-software/)、[PS4](https://www.playstation.com/en-us/support/hardware/ps4/system-software/)、[PS5](https://www.playstation.com/en-us/support/hardware/ps5/system-software/)、[PS Vita](https://www.playstation.com/en-sg/support/hardware/psvita/system-software/) 系统软件文件链接主机、PS4 日区和 PS5 美区文档中的独立下载主机。
- Nintendo：[Sun Server 协议研究](https://github.com/kinnay/NintendoClients/wiki/Sun-Server)明确将 `sun.hac.lp1.d4c.nintendo.net` 用于系统版本查询。 [Atum](https://github.com/kinnay/NintendoClients/wiki/Atum-Server)同时提供游戏内容，因此不把它加入检测 + 独立固件下载；[连接测试资料](https://github.com/kinnay/NintendoClients/wiki/Connection-Test)提供 ctest 系列允许域名。
- Valve：目前无经核对的独立版本探测域名。Valve 官方 SteamOS 仓库中的[真实更新日志](https://github.com/ValveSoftware/SteamOS/issues/1206)包含 `steamdeck-images.steamos.cloud` 系统镜像下载，列为增强候选，不使用通用 Steam 游戏内容 CDN 作固件规则。
- Microsoft Xbox / Epic：暂无可靠固件检测专用域名，留空并保留手动添加和明确整个平台选项。未制造虚假的更新域名/IP。
- GeoSite 的 Nintendo/PlayStation/Xbox/Steam/Epic 组含平台、商店和其他服务，仅作为最高强度候选；当前 GeoIP 261 组没有这些平台独立专属地址组，IP/CIDR 直连拦截保留待验证占位。没有加入微软云、共享 CDN 或地区 CIDR。
