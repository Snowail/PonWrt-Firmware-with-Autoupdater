# PonWrt Graphite · Airoha AN7581 / AN7583

基于 [pbs05/ponwrt](https://github.com/pbs05/ponwrt)（ImmortalWrt + Airoha PON 驱动）的光猫固件，集成 Graphite 双模式管理界面、常用家庭网络功能及固件在线更新。

> **Graphite v0.9.2 Pre-Release（预发布）**：Linux 6.18.67，面向 AN7581 / AN7583 共 19 个设备 Profile。请从对应 Pre-Release 手动下载；预发布不替换稳定版本的在线更新索引。镜像、SHA-256 和机型清单以 Releases 页面为准。

## 界面预览

**运行概览与实时 PPE/NPU 转发通路**

![Graphite 实机运行概览](docs/assets/graphite-v092/overview.png)

**在线终端与可编辑网络拓扑**

![Graphite 实机网络拓扑](docs/assets/graphite-v092/network-topology.png)

> 实机截图，部分设备名称及地址已遮盖。

<details>
<summary>更多实机界面</summary>

| 宽带与上网 | DNS 设置 |
| --- | --- |
| ![宽带与上网](docs/assets/graphite-v092/broadband.png) | ![DNS 设置](docs/assets/graphite-v092/dns.png) |

| 公网访问 | IPTV 接入 |
| --- | --- |
| ![公网访问](docs/assets/graphite-v092/remote-access.png) | ![IPTV 接入](docs/assets/graphite-v092/iptv.png) |

</details>

## 一、固件来源

| 项目 | 来源 |
| --- | --- |
| 基础固件 / PON | [pbs05/ponwrt](https://github.com/pbs05/ponwrt)、[openwrt-pon-drivers](https://github.com/pbs05/openwrt-pon-drivers)、[openwrt-pon-userspace](https://github.com/pbs05/openwrt-pon-userspace) |
| 上游框架 | [OpenWrt](https://github.com/openwrt/openwrt) / [ImmortalWrt](https://github.com/immortalwrt/immortalwrt) |
| 管理界面 | PonWrt Graphite，沿用 [LuCI](https://github.com/openwrt/luci) 的原生认证、ACL、RPC、UCI 和完整专业配置 |
| 网页 U-Boot | [Loong1996/ImmortalWrt-Airoha](https://github.com/Loong1996/ImmortalWrt-Airoha)；[pbs05/uboot-an758x](https://github.com/pbs05/uboot-an758x) |
| 构建来源 | [v0.9.2 固定源码、工具及内核证明](tools/release-v092/README.md) |

## 二、构建配置

- **默认 LAN**：10.0.0.1/24，DHCP 池 10.0.0.100–10.0.0.249，管理域名 router.lan，简体中文。上述默认值仅用于全新安装或清空配置；保留配置升级沿用自定义网络设置。
- **Graphite 双模式**：普通模式重新设计日常设置与首次配置向导；专业模式在同一套深浅色界面中提供完整原生 LuCI 配置、诊断及兼容插件。支持菜单搜索、可折叠侧栏和模式切换。
- **管理 HTTPS**：可在「系统 → 管理与安全」启用设备独立 CA 与 HTTPS，下载本机根证书并在终端导入。默认保留 HTTP，不替换已有自定义证书。

### 内置软件包与功能

| 功能 | 内置项目 |
| --- | --- |
| 界面与管理 | Graphite、原生 LuCI、固件在线更新、设备 HTTPS、中文语言包 |
| DNS 与分流 | dnsmasq、SmartDNS、DAE 2.1.3、完整 GeoIP/GeoSite、Doona |
| 公网访问 | DDNS、NATMap、xfrpc、ZeroTier |
| 网络与诊断 | WireGuard、UPnP、iperf3、dig、ping、traceroute、ethtool-full、htop、OpenSSL 工具 |
| SoC 与局域网 | Airoha PPE/NPU 监控、实时连接、交换机、在线终端、WoL、NTP |
| IPTV | 机顶盒 VLAN 桥接、原生组播、igmpproxy、udpxy、M3U、PonWrt TV |
| USB 与共享 | Android/iPhone USB 网络共享、4G/5G Modem、p910nd 打印、USB 存储与挂载、文件系统维护、ksmbd/SMB3 和 vsftpd |

全新安装及符合迁移条件的旧默认配置使用 SmartDNS，自动学习运营商 DNS，预置 DNSPod、114 DNS 和淘宝域名专用解析。DAE、IPTV、文件共享及其他额外服务默认关闭，由用户按需启用。保留已有高级 DNS/代理配置，不自动覆盖。

不再预装 OpenClash/Mihomo、AdGuard Home、Tailscale、Lucky 或 Argon/Aurora 主题，也不预装 nlbwmon / QoSify。需要其他组件时，在专业模式「系统 → 软件包」按需安装。实际版本及依赖见每个机型的 `.manifest`。

### 主要功能

- **运行概览与网络拓扑**：PON 注册、IPv4/IPv6、带宽、硬件状态和 PPE/NPU 实时转发通路；在线终端可设置名称及图标、识别接入端口和 LLDP 上联设备、整理拓扑、管理固定地址及端口映射。轻量实时采样，硬件卸载下的单终端速率可能不完整。
- **上网与局域网**：首次向导配置校准备份、PON VLAN、PPPoE / DHCP / 桥接及 IPv6；独立的 LAN、DNS、交换机、防火墙、IPv4 DMZ 等页面。常用网络修改支持确认及回滚；高级设置保留在专业模式。
- **DAE + SmartDNS**：国内 DNS 优化、双栈、上游 DNS 及自定义域名规则；内置直通示例和常用规则说明。DAE 独立启停/开机启动、Doona 管理面板及 GeoIP/GeoSite 配对更新，更新时校验配置并支持失败回滚。DAE 规则须确保 SmartDNS 流量直连。
- **公网访问**：DDNS、NATMap、xfrpc（FRP 客户端）、ZeroTier 四项独立配置。ZeroTier 支持实际授权网络、无协议逻辑接口及 dnsmasq 监听；NATMap 取决于上游 NAT 环境，xfrpc 需兼容公网 FRPS。
- **家庭网络应用**：IPTV 支持单播/组播清单、频道订阅、客户端指南及独立 TV PWA（收藏、分组、搜索、快捷键、画中画）。播放器默认关闭，可在 IPTV「客户端」中开启，支持授权频道的透明 CDN 跳转；当前播放器为独立家庭 LAN 站点，兼容性取决于片源和浏览器。游戏机屏蔽提供 DNS 规则和快速开关，直连 IP 与独立加密 DNS 等不在 DNS 规则覆盖范围。
- **IPTV 地区订阅**：内置来源索引收录北京、天津、重庆、江苏、四川的移动、联通和电信线路。按地区和运营商筛选，手动添加后才下载清单；已有订阅独立保留。北京电信、四川成都电信欢迎当地已开通 IPTV 的用户实测。
  - 欢迎协助核对更多地区的参考项目：[Yonsm/IPTV](https://github.com/Yonsm/IPTV)（上海、浙江、江西等）、[laobaitv](https://github.com/zqs1qiwan/laobaitv)（山东、贵州、新疆等）、[山东 IPTV](https://github.com/sumingyd/Telecom-Shandong-IPTV-List)、[广州电信 IPTV](https://github.com/Tzwcard/ChinaTelecom-GuangdongIPTV-RTP-List)、[浙江杭州电信 IPTV](https://github.com/yangwudong/IPTV-ChinaTelecom-Zhejiang-Hangzhou)。反馈请注明省市、运营商、组播或单播、已开通业务及测试日期；不要公开账号、认证参数或节目内容。新订阅将在清单来源、许可、格式和当地线路验证后纳入。
- **USB 与存储**：实际设备列表、移动网络、存储与挂载、格式化/分区维护、打印和 SMB3/FTP 只读共享；首次 iPhone USB 共享需手机确认信任。另有 WoL、本地 NTP 和可选 LAN 时间请求重定向。
- **独立 Lucky APK 软件源**：保留原签名软件源、公钥及每日检查维护，可在专业软件包页或 `apk update` 后按需安装 `lucky luci-app-lucky luci-i18n-lucky-zh-cn`。[软件源](https://raw.githubusercontent.com/Snowail/PonWrt-Firmware-with-Autoupdater/lucky-apk-v1/aarch64_cortex-a53/packages.adb) · [版本](lucky-feed.json)。
- **无协议接口地址显示**：对 netifd 未返回地址的无协议接口，从实际底层设备显示 IPv4/IPv6（如 ZeroTier），过滤 IPv6 链路本地地址。
- **统一 APK 与更新代理**：软件包及备份与更新共用 HTTP 下载代理，保留 TLS、APK 验签。在线更新可选择恢复用户额外主动安装的软件包，默认不选；不恢复旧系统包、内核和旧预装服务。不建议全量 `apk upgrade`。
- **校准与硬件维护**：19 个机型独立校准映射；18 个 UBI Profile 提供本机原件备份、受保护高级恢复，Nokia MF 原厂 MTD 仅备份。专业模式提供硬件/温度监控和受控超频测试。
- **内核与封装**：6.18.67 r2，AN7581/AN7583 分别编译，具备 DAE 所需 BTF/eBPF、ksmbd 及目标专用 PON/NPU 模块。引入多 PPE 同步、指定 SkyHigh NAND 就绪确认、APK 安装脚本归档修复；XG-PON 实验恢复仍未启用，不能称为已根治。[内核细节](tools/release-v092/README.md)。

## 三、设备支持列表

共 **19 个 Profile（AN7581 15、AN7583 4）**。同一设备的标准、USB/SFP、原厂分区、UBI 版本须选择对应镜像。表中为本固件校准卷或分区，不一定与原厂备份名称相同。

| SoC | 设备 | Profile | 校准 / 身份存储 |
| --- | --- | --- | --- |
| AN7581 | 烽火 AN4475-G2 | `fiberhome_an4475-g2` | factory UBI，2 MiB |
| AN7581 | 烽火 HG5382A | `fiberhome_hg5382a` | factory UBI，1 MiB |
| AN7581 | 烽火 HG5385F 电信版 | `fiberhome_hg5385f-ct` | factory UBI，1 MiB |
| AN7581 | 烽火 HG5385F 电信版 USB/SFP | `fiberhome_hg5385f-ct-usb-sfp` | factory UBI，1 MiB |
| AN7581 | 烽火 HG5585F 电信版 | `fiberhome_hg5585f-ct` | factory UBI，1 MiB |
| AN7581 | 烽火 HG5585F 电信版 USB/SFP | `fiberhome_hg5585f-ct-usb-sfp` | factory UBI，1 MiB |
| AN7581 | 烽火 HG5585F 联通版 | `fiberhome_hg5585f-cu` | factory UBI，1 MiB |
| AN7581 | 烽火 HG5585F 联通版 USB/SFP | `fiberhome_hg5585f-cu-usb-sfp` | factory UBI，1 MiB |
| AN7581 | Gemtek XG2010G | `gemtek_xg2010g` | factory UBI，2 MiB（原厂 DSD） |
| AN7581 | 诺基亚 XG-040G-MD UBI | `nokia_xg-040g-md-ubi` | bosa / ri UBI，各 256 KiB |
| AN7581 | 诺基亚 XG-040G-MD UBI USB/SFP | `nokia_xg-040g-md-ubi-usb-sfp` | bosa / ri UBI，各 256 KiB |
| AN7581 | 诺基亚 XG-040G-TF UBI | `nokia_xg-040g-tf-ubi` | bosa / ri UBI，各 256 KiB |
| AN7581 | 九联科技 UNG00A | `unionman_ung00a` | factory UBI，2.25 MiB（原厂 reservearea） |
| AN7581 | ZNXT ZN504XG-D | `znxt_zn504xg-d` | factory UBI，2.25 MiB（原厂 reservearea） |
| AN7581 | ZNXT ZN515XG-D | `znxt_zn515xg-d` | factory UBI，2.25 MiB（原厂 reservearea） |
| AN7583 | 烽火 HG5380A UBI | `fiberhome_hg5380a-ubi` | bosa / ri UBI，各 372 KiB |
| AN7583 | 烽火 HG5580A UBI | `fiberhome_hg5580a-ubi` | bosa / ri UBI，各 372 KiB |
| AN7583 | 诺基亚 XG-040G-MF 原厂布局 | `nokia_xg-040g-mf` | bosa / ri MTD，各 256 KiB |
| AN7583 | 诺基亚 XG-040G-MF UBI | `nokia_xg-040g-mf-ubi` | bosa / ri UBI，各 256 KiB |

机型列表依据固定上游 [pbs05/ponwrt](https://github.com/pbs05/ponwrt/tree/c2dec6dfb81255ba739eec13f186573318316fb8)。编译、DTB、模块、容量、镜像和隔离用户态验证与实机光路/无线/USB 测试分开记录；欢迎首批有经验用户反馈对应机型使用情况。

## 四、首次使用

### 1. 备份原厂数据

首次迁移前，按对应机型 [网页 U-Boot 指南](https://loong1996.github.io/ImmortalWrt-Airoha/recovery-guide.html) 保留可用的独立救援环境，并将整片 NAND（all_flash.bin）、本机实际校准及身份分区（见上表）备份到电脑，至少保留两份。

factory 可能同时包含无线校准等重要数据；原厂 DSD/reservearea/bosacal 等布局与 UBI 目标卷不一定可直接互换。首次迁移/重建 UBI 按对应机型的转换流程，不能将 Nokia MD 的操作套用给其他设备。只使用本机原件。

### 2. 选择、校验和刷写

| 文件 | 用途 |
| --- | --- |
| `ponwrt-airoha-<soc>-<profile>-squashfs-sysupgrade.itb` | 18 款 UBI Profile 日常升级 |
| `ponwrt-airoha-an7583-nokia_xg-040g-mf-squashfs-sysupgrade.bin` | Nokia MF **原厂布局**原生 TAR 升级包 |
| Nokia MF 对应 `factory-kernel.bin` / `factory-rootfs.bin` | 仅用于该机型匹配的原厂迁移流程 |
| Nokia MF UBI 对应 `preloader.bin` | 该机型独立恢复流程使用，不是 sysupgrade 固件 |
| `.sha256` / `sha256sums` | 同名镜像或全部镜像 SHA-256 |
| `.manifest` / `firmware-qa-summary.json` | 软件包清单、版本及对应机型验收记录 |

例：标准 Nokia MD UBI 的日常升级文件为 `ponwrt-airoha-an7581-nokia_xg-040g-md-ubi-squashfs-sysupgrade.itb`。

根据机型及分区布局选择文件并核对 SHA-256。Linux/WSL 可运行 `sha256sum -c sha256sums`，Windows 可用 PowerShell `Get-FileHash -Algorithm SHA256 <文件>`。单独下载镜像时与同名校验文件比较。

**原厂布局 MF 不可与 MF UBI 交叉刷写。** 原厂 MF 的 kernel 另有 8 MiB 分区限制；factory-rootfs 为合并 UBI 布局，不能当作单独 rootfs_1 原始分区写入。

所有升级需通过原生镜像适配及实际可用空间校验。已运行 PonWrt 的 UBI 设备使用「系统 → 备份与更新 → 更新固件」或匹配机型 U-Boot 日常刷机入口。普通升级不要重建 UBI；首次切换布局只按该机型迁移指南操作。写入过程中保持稳定供电，待设备完成重启后再处理连接故障。

### 3. 首次配置

通过有线 LAN 访问 http://10.0.0.1 或 http://router.lan（保留旧配置时用原管理地址），设置密码。普通模式「光猫与上网 → 光纤状态 → 首次配置向导」完成校准检查、上网模式、运营商 VLAN、账号、光路及连接验证。

- **路由拨号**：例如运营商 VLAN 81，则选 pon0.81。填写运营商提供的 PPPoE 账号及密码，按需要启用 IPv6 / 前缀委派。
- **桥接**：选择实际线路及独立下游端口，保留另一有线管理口；用下游路由器检查拨号。
- **PON 注册**：专业模式 PON 原生配置用于按运营商提供的合法认证参数设置 PON 制式、LOID 或 Registration-ID，并核验实际光路注册状态，GPON/XG-PON 通常为 O5。保留本机原始身份数据。

### 4. 校准备份与恢复

普通向导及专业模式「PON 参数与诊断」提供按机型识别的完整备份。仅使用同机原始文件，核验机型/变体、实际分区几何及铭牌身份；支持的 UBI 恢复需要离机快照及明确的写入确认。确保光纤物理隔离、pon0 停用及稳定供电。Nokia MF 原厂 raw MTD 校准分区缺少可靠独立原子写入路径，网页仅备份，请使用对应独立恢复环境。[校准说明](tools/pon-calibration/README.md)。

## 五、升级与维护

- 更新前在「系统 → 备份与更新」导出配置；保留原厂校准备份及必要服务的私有配置。
- 从老版本迁移时，不再预装的 OpenClash、AdGuard Home、Tailscale、Lucky 等不会自动恢复。确认旧 DNS/远程代理不再承担当前连接，使用本地有线管理验证。额外 APK 恢复默认关闭，可在在线刷写确认时选择。[迁移说明](tools/dae-preinstall/README.md)。
- 在线更新默认每周检查，可选择手动/定时检查、共享下载代理、后台下载及 SHA-256 验证；刷机需确认。预发布不会进入稳定版更新索引。
- 不强制刷写不匹配设备/分区的镜像，不混用旧版 r1 或另一 SoC 的 kmod。单独更新软件包时核对架构、版本、依赖和签名。

## 六、变更记录与反馈

v0.9.2 是 Graphite 全机型预发布：终端/拓扑和端口显示、DAE/Doona 与 GeoData、安装脚本归档，以及多机型校准管理进一步完善。完整版本说明随 Pre-Release 提供。

[Issues](https://github.com/Snowail/PonWrt-Firmware-with-Autoupdater/issues) 欢迎反馈准确机型、分区布局、固件版本、复现步骤及经过脱敏的日志。相关讨论：[恩山原帖](https://www.right.com.cn/forum/thread-8503481-1-1.html)。

## 七、致谢与许可

感谢 [pbs05/ponwrt](https://github.com/pbs05/ponwrt)、[OpenWrt](https://github.com/openwrt/openwrt)、[ImmortalWrt](https://github.com/immortalwrt/immortalwrt)、[Loong1996](https://github.com/Loong1996/ImmortalWrt-Airoha)、[OpenONU](https://github.com/OpenONU/OpenONU)、[Airoha NPU 面板](https://github.com/Enceka/luci-app-airoha-npu)、[DAE](https://github.com/daeuniverse/dae)、[Doona](https://github.com/Zakkaus/doona)、[SmartDNS](https://github.com/pymumu/smartdns)、[MetaCubeX](https://github.com/MetaCubeX/meta-rules-dat)、[Loyalsoldier](https://github.com/Loyalsoldier/geoip)、[hls.js](https://github.com/video-dev/hls.js) / [mpegts.js](https://github.com/xqq/mpegts.js) 等项目与开发者。

本仓库构建脚本按 MIT 许可提供，Graphite 和各集成组件按各自许可证提供。Linux/PON 相关补丁保留上游 GPL 及来源署名；GeoData 包含 GeoLite2（MaxMind）数据及各上游数据库的许可证与 NOTICE，播放器/Doona 保留对应来源和许可证。详细来源见 [构建来源](tools/release-v092/README.md) 。
