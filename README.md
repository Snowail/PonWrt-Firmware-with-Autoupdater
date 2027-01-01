# PonWrt Graphite 1.0 · Airoha AN7581 / AN7583

**把光猫变成真正完整的家庭网络入口。** Graphite 基于 [pbs05/ponwrt](https://github.com/pbs05/ponwrt)（ImmortalWrt + Airoha PON 驱动），从光路注册、宽带拨号、交换机和在线终端，到双 WAN、IPTV、USB 共享、VPN 及自己的恢复引导和刷机向导，构建一套面向家庭网络的独立固件体验。

> **1.0 正式版** · Linux 6.18.67 r11 · AN7581 / AN7583 共 19 个设备 Profile。不同机型/分区布局的镜像不可混用，具体文件及 SHA-256 见 Releases。

[发行页面](https://github.com/Snowail/PonWrt-Graphite/releases) · [1.0 新功能与使用说明](docs/releases/Graphite-1.0.0.md) · [开发路线图](ROADMAP.md) · [Graphite U-Boot](https://github.com/Snowail/Graphite-U-Boot) · [Graphite Flasher](https://github.com/Snowail/Graphite-Flasher)

## 一套完整的 Graphite 体验

| 功能 | 亮点 |
| --- | --- |
| 全新管理体验 | 原生普通 / 专业双模式、深浅主题、全局搜索与通知、响应式界面；保留 LuCI 原生权限、配置与插件生态。 |
| 网络拓扑 | 识别直连与下游设备、自动排列拓扑、别名及设备图标、IPv4/IPv6 分类、静态绑定、忘记设备。 |
| 双 WAN | PON + 可用 LAN / USB 网络，加权分流、故障切换、运营商优选与延迟优选。标准 MD 实测双 WAN 与 PPE 共存。 |
| 光路与宽带 | 制式联动、序列号 / Registration-ID / LOID、运营商 VLAN 预测、拨号诊断与首启配置。 |
| IPTV | 多机顶盒端口、单线复用、IPv4/IPv6 原生组播、运营商 App 专网、rtp2httpd 与独立 PonWrt TV。 |
| 私有家庭服务 | SmartDNS、DAE/Doona、WireGuard、ZeroTier、DDNS、NATMap、FRP、游戏机更新屏蔽。 |
| USB 扩展与共享 | iPhone/Android 网络共享、通用 USB 网卡、挂载及格式化、SMB3/FTP 多目录共享。 |
| 自有恢复生态 | 独立 Graphite U-Boot 和 Graphite Flasher，按机型备份、校验、迁移与恢复。 |

## 界面预览

四张实机截图展示运行概览、在线终端、多线路配置及 PonWrt TV；WireGuard 与防火墙截图使用 Graphite 实际页面的演示数据。

**运行概览与实时 PPE/NPU 转发通路**

![Graphite 运行概览](docs/assets/graphite-v1/overview.png)

**在线终端与自动整理网络拓扑**

![Graphite 网络拓扑](docs/assets/graphite-v1/network-topology.png)

<details>
<summary>更多界面预览</summary>

**多线路上网（实机）**

![多线路上网](docs/assets/graphite-v1/dual-wan.png)

**PonWrt TV（实机）**

![PonWrt TV](docs/assets/graphite-v1/ponwrt-tv.jpg)

**WireGuard 详细状态（演示数据）**

![WireGuard](docs/assets/graphite-v1/wireguard.png)

**防火墙与端口映射（演示数据）**

![防火墙](docs/assets/graphite-v1/firewall.png)

</details>

## 一、固件来源与设计

| 项目 | 来源 |
| --- | --- |
| 基础固件 / PON | [pbs05/ponwrt](https://github.com/pbs05/ponwrt)、[openwrt-pon-drivers](https://github.com/pbs05/openwrt-pon-drivers)、[openwrt-pon-userspace](https://github.com/pbs05/openwrt-pon-userspace) |
| 上游框架 | [OpenWrt](https://github.com/openwrt/openwrt) / [ImmortalWrt](https://github.com/immortalwrt/immortalwrt) |
| 管理界面 | PonWrt Graphite + [LuCI](https://github.com/openwrt/luci) 原生认证、ACL、RPC、UCI 与专业配置 |
| 引导与迁移 | [Graphite U-Boot](https://github.com/Snowail/Graphite-U-Boot)、[Graphite Flasher](https://github.com/Snowail/Graphite-Flasher) 独立维护，基于 [pbs05/uboot-an758x](https://github.com/pbs05/uboot-an758x) 及相关社区工作 |
| 对应源码 / 构建 | [1.0 内核与构建来源](docs/build/GRAPHITE-1.0-NATIVE.md)，[旧版构建记录](tools/release-v094/README.md) |

## 二、1.0 的功能与默认配置

### Graphite 双模式管理界面

- 默认管理地址 10.0.0.1/24（DHCP 10.0.0.100–10.0.0.249）、router.lan、简体中文。保留配置升级沿用现有管理地址与配置。
- 普通模式面向家庭网络日常设置，专业模式提供完整 LuCI 配置、插件与硬件维护；管理面板统一配色、图标、按钮、卡片、状态指示器与响应式布局。
- 专业模式的备份与更新、重启、详细系统状态、实时信息、WireGuard 状态等页面采用 Graphite 界面；OpenClash、AdGuard Home 等正常安装的 LuCI 应用可出现在服务分类。
- 设备独立 HTTPS 与根证书可在「系统 / 管理与安全」启用；默认保留 HTTP，保留已有自定义证书。
- 在线升级公告进入全局通知，点开可查看改进与修复；实际刷写需确认，并显示升级及等待重启状态。U-Boot 显示运行版本，独立手动检查/更新框架预留签名发行接入；正式签名信任配置启用前，在线引导写入不可用。U-Boot 不参与常规定时固件更新。

### 光猫与上网：从光路到家庭双 WAN

- **PON 与宽带**：光路制式根据硬件支持提供选项，序列号、Registration-ID、LOID 与 LOID 密码可按运营商要求填写，留空保留已保存值。根据实际输入选择认证，支持驱动默认模式。运营商 VLAN 在启用且未填写时可检测预测值，支持手动覆盖；路由拨号、DHCP、透明桥接、IPv6 及 PD 独立配置，使用确认与回滚机制。
- **双 WAN**：默认关闭。WAN1 是 PON，WAN2 可使用设备支持的独立物理 LAN 或 USB 网络。提供按权重分流、线路故障切换、低延迟及运营商优选；USB WAN2 使用软件转发，符合条件的物理 WAN2 可与 PPE 硬件卸载共存。WAN2 IPv6/PD 深化列入后续开发。
- **连接诊断**：拨号状态与错误信息、光纤状态、实时连接、IPv4/IPv6、网络探测与 iperf3；PON 上游异常诊断与原生 OMCI/OAM 修复按机型及运营商情况发挥作用。
- **交换机**：物理端口状态、实时与累计流量、STP 防环路与 IGMP 组播侦听。新安装默认启用 STP，组播 IPTV 可按需求启用组播侦听；支持的机型可在同一页面配置硬件端口镜像。

### 在线终端、硬件性能与 PPE/NPU 实时监控

- 每台终端自动识别接入关系，支持编辑别名、设备图标、静态 IPv4 与 DHCPv6 固定后缀，区分现有 SLAAC 地址与 DHCPv6 预览；离线历史设备亦可编辑或忘记。网络拓扑自动整理，可重新连接下游交换机/AP，窄窗使用紧凑布局。
- 统一运行概览、详细系统状态、物理端口和实时带宽的硬件计数来源。端口使用物理 MIB，终端流量按支持的路径独立归属；未知流量与真实空闲分开显示，避免把部分数据当完整流量。
- 标准 Nokia XG-040G-MD UBI 支持可选硬件终端计量，实际千兆下载测试中，LAN1 约 1.041 Gbps、终端约 1.055 Gbps，33 个下行新卸载连接均成功识别分段 PON 接收路径。默认关闭，可在在线终端按需启用。当前硬件归属覆盖标准 MD 的已验证 IPv4 转发路径；其他 Profile 与未覆盖的流量路径沿用原有转发及可用统计。

- 专业模式「光猫与上网 / 硬件与性能」在支持的标准 Nokia MD 与匹配 Graphite U-Boot 上提供 1200–1400 MHz 最高频率选择（50 MHz 步进）。默认 1200 MHz，按需启用可选超频档位；支持恢复默认频率。

### IPTV、运营商 App 专网与 PonWrt TV

- 支持传统机顶盒桥接、机顶盒多 LAN 专口、原生 IGMP/MLD 双栈组播代理、单线复用与原生 iproute 运营商 App 专网；机顶盒与家庭播放器可共享合适的接入。
- 使用 rtp2httpd 替代原 udpxy，优化组播转播与播放器换台速度。旧 udpxy 非兼容配置可能需要在 IPTV 页重新填写，已有可兼容的业务配置保留。
- 内置 64 条公开订阅索引，覆盖 29 个省区市；添加地区/自定义订阅或上传 M3U，已有本地频道列表独立保留。GitHub 来源支持与固件更新、软件包共用的 HTTP 下载代理。来源见 [订阅目录](docs/iptv-catalogue.json)。
- 独立 PonWrt TV PWA 支持收藏、分类、搜索、快捷键与画中画，默认关闭。上游频道的可用性与冷启动取决于当地运营商及片源。
- 运营商 App 专网参考：[恩山配置教程](https://www.right.com.cn/forum/thread-8503906-1-1.html)（Lyuyee）。欢迎反馈实测省市、运营商与接入方式。

### USB、文件共享与轻量网络应用

- iPhone 插入后自动启动配对服务，按手机提示确认信任；同一手机的配对和网络接口合并显示。开机异步扫描不等待手机确认。支持 Android USB 网络共享、常见 Realtek RTL8152/8153/8156 和 ASIX AX88179/178A/8817x USB 网卡、4G/5G Modem、p910nd 打印。
- 支持 USB 存储识别、挂载、格式化和分区维护；SMB3（ksmbd）及 FTP（vsftpd）可配置多个共享目录、允许写入，并适应 LAN 双栈。密码可在页面设置，SMB 密码随配置备份及保留配置升级，FTP 会话密码停止服务或重启后失效。共享服务默认关闭，按需要启用。
- SmartDNS 自动使用运营商 DNS 并支持自定义域名规则，内置 DNSPod、114 DNS 等。DAE 2.1.3、Doona、GeoIP/GeoSite 配对更新与独立启停，默认关闭。
- VPN 提供 WireGuard 和 ZeroTier 独立入口；DDNS、NATMap、xfrpc（FRP 客户端）、UPnP 及 WoL/NTP 等常用服务保留。NATMap 依赖上游 NAT 环境，xfrpc 需兼容公网 FRPS。
- 游戏机更新屏蔽使用固件维护的服务域名，支持设备范围、强度与额外放行；使用独立加密 DNS 或直连 IP 的应用需按实际网络配置。

### 内置软件包与更新策略

| 功能 | 内置项目 |
| --- | --- |
| 管理与认证 | Graphite、LuCI、固件在线更新、设备 HTTPS、中文语言包、PON 认证控制 |
| DNS 与代理 | dnsmasq、SmartDNS、DAE 2.1.3、GeoIP/GeoSite、Doona |
| 公网访问与 VPN | DDNS、NATMap、xfrpc、ZeroTier、WireGuard、UPnP |
| 诊断与硬件 | iperf3、dig、ping、traceroute、ethtool-full、htop、PPE/NPU、交换机 |
| IPTV | igmpproxy、omcproxy、rtp2httpd、PonWrt TV |
| USB 与共享 | iPhone/Android、USB 网卡驱动、打印、挂载与格式化、ksmbd、vsftpd |

固件组件锁使用 APK 精确版本及原始包身份，内置 Graphite 和定制关键组件随固件升级。第三方软件包可独立安装更新；保留配置升级可选择恢复用户主动安装的额外软件。独立 Lucky APK 软件源维持原签名和公钥，按需安装 `lucky luci-app-lucky luci-i18n-lucky-zh-cn`。[软件源](https://raw.githubusercontent.com/Snowail/PonWrt-Graphite/lucky-apk-v1/aarch64_cortex-a53/packages.adb) · [版本](lucky-feed.json)。

OpenClash/Mihomo、AdGuard Home、Tailscale、Lucky、Argon/Aurora 主题及 nlbwmon / QoSify 不预装。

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

机型列表依据固定上游 [pbs05/ponwrt](https://github.com/pbs05/ponwrt/tree/c2dec6dfb81255ba739eec13f186573318316fb8)。19 个 Profile 独立检查内核、DTB、签名模块、容量、镜像和用户态；标准 Nokia MD 另有实际光路、宽带、迁移、双 WAN 和硬件计量验证。其余型号的实机反馈欢迎通过 Issues 提交。

## 四、首次使用

### 1. 备份原厂数据

首次迁移优先阅读独立 [Graphite Flasher](https://github.com/Snowail/Graphite-Flasher) 与 [Graphite U-Boot](https://github.com/Snowail/Graphite-U-Boot) 的对应机型说明。助手在支持的流程中自动按设备备份整片 NAND、校准与身份分区、校验镜像及恢复数据，并在新系统首启向导中交接恢复结果。自行迁移用户同样应保留本机整片及重要分区原件，至少两份备份。标准 MD 已完成原厂及第三方 OpenWrt 迁移流程验证，其他机型按各自支持状态与指南操作。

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

完成刷机、确认设备已进入系统启动阶段后，若长时间未能注册光纤，或 LAN 已显示链路连接却无法访问管理页，可先断电约 10 秒再上电，等待系统与光路完成初始化。不要在固件或引导程序仍在写入、擦除或校验闪存时断电。

### 3. 首次配置

通过有线 LAN 访问 http://10.0.0.1 或 http://router.lan（保留旧配置时用原管理地址），设置密码。普通模式首次配置向导完成校准检查、光路认证、运营商 VLAN、上网模式与连接验证。使用 Graphite Flasher 已恢复的校准/身份，由向导识别并提示。

- **路由拨号**：例如运营商 VLAN 81，则启用「运营商上网 VLAN」并填写 81。填写运营商提供的 PPPoE 账号及密码，按需要启用 IPv6 / 前缀委派。
- **桥接**：选择实际线路及独立下游端口，保留另一有线管理口；用下游路由器检查拨号。
- **PON 注册**：普通模式「宽带与上网」或首次配置向导可选择设备支持的光路制式，填写运营商提供的序列号、Registration-ID、LOID 与密码；专业模式保留完整 PON 配置。核验实际光路注册状态，例如 XG-PON 的 O5。保留本机原始身份数据。

### 4. 校准备份与恢复

普通向导及专业模式「PON 参数与诊断」提供按机型识别的完整备份。仅使用同机原始文件，核验机型/变体、实际分区几何及铭牌身份；支持的 UBI 恢复需要离机快照及明确的写入确认。确保光纤物理隔离、pon0 停用及稳定供电。Nokia MF 原厂 raw MTD 校准分区缺少可靠独立原子写入路径，网页仅备份，请使用对应独立恢复环境。[校准说明](tools/pon-calibration/README.md)。

## 五、升级与维护

- 更新前在「系统 / 备份与更新」导出配置；保留原厂校准备份及必要服务的私有配置。专业模式可设置保留文件、保存 MTD 分区及维护 Graphite U-Boot。已有其他 U-Boot 用户可按其对应硬件的已验证迁移流程切换到 Graphite U-Boot。完整 Graphite 恢复与升级联动功能使用 Graphite U-Boot。
- 从老版本迁移时，不再预装的 OpenClash、AdGuard Home、Tailscale、Lucky 等不会自动恢复。确认旧 DNS/远程代理不再承担当前连接，使用本地有线管理验证。额外 APK 恢复默认关闭，可在在线刷写确认时选择。[迁移说明](tools/dae-preinstall/README.md)。
- 在线更新默认每周检查，可选择手动/定时检查、共享下载代理、后台下载及 SHA-256 验证；刷机需确认。正式版进入稳定更新索引，预发布仍与单独测试版区分。
- 不强制刷写不匹配设备/分区的镜像，不混用旧版或另一 SoC 的 kmod。单独更新软件包时核对架构、版本、依赖和签名。

## 六、发行说明与反馈

本次 1.0 正式版是从最初 Graphite 管理界面走向完整固件生态的一次大更新。完整改进列表和升级前阅读事项见 [1.0 发行说明](docs/releases/Graphite-1.0.0.md)。

[Issues](https://github.com/Snowail/PonWrt-Graphite/issues) 欢迎反馈准确机型、分区布局、固件版本、复现步骤及经过脱敏的日志。相关讨论：[恩山原帖](https://www.right.com.cn/forum/thread-8503481-1-1.html)。

## 七、致谢与许可

感谢 [pbs05/ponwrt](https://github.com/pbs05/ponwrt)、[OpenWrt](https://github.com/openwrt/openwrt)、[ImmortalWrt](https://github.com/immortalwrt/immortalwrt)、[Loong1996](https://github.com/Loong1996/ImmortalWrt-Airoha)、[OpenONU](https://github.com/OpenONU/OpenONU)、[Airoha NPU 面板](https://github.com/Enceka/luci-app-airoha-npu)、[DAE](https://github.com/daeuniverse/dae)、[Doona](https://github.com/Zakkaus/doona)、[SmartDNS](https://github.com/pymumu/smartdns)、[MetaCubeX](https://github.com/MetaCubeX/meta-rules-dat)、[Loyalsoldier](https://github.com/Loyalsoldier/geoip)、[hls.js](https://github.com/video-dev/hls.js) / [mpegts.js](https://github.com/xqq/mpegts.js) 等项目与开发者。

感谢 Lyuyee 提供运营商 App 专网配置教程。

本仓库构建脚本按 MIT 许可提供，Graphite 和各集成组件按各自许可证提供。Linux/PON 相关补丁保留上游 GPL 及来源署名；GeoData 包含 GeoLite2（MaxMind）数据及各上游数据库的许可证与 NOTICE，播放器/Doona 保留对应来源和许可证。详细来源见 [1.0 构建来源](docs/build/GRAPHITE-1.0-NATIVE.md) 。
