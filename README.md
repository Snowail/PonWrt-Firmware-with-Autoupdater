# PonWrt Firmware (Airoha AN7581 / AN7583) with Autoupdater

本仓库用 GitHub Actions 自动构建 **pbs05/ponwrt** 固件（ImmortalWrt + Airoha AN7581/AN7583 的 PON 支持），并添加了Aurora 主题、简体中文、常用插件、将全新安装的默认 LAN 地址设置为 10.0.0.1/24。

 [系统 > 备份与更新] 中新增了**自动检查本仓库固件更新**的功能，默认每周检查一次，检测到新固件调用LuCI横幅提醒用户转到 [系统 > 备份与更新]，检测到更新后自动后台下载，失败自动重试并显示原因，自动校验SHA256，刷写需用户确认。

> ⚠️ 固件更新默认保留配置；额外安装的软件包默认不恢复。安装支持此功能的固件后，下一次在线更新可在刷写确认框中选择恢复额外安装的软件包，手动上传刷写行为不变。

---

## 一、固件来源

| 项目 | 来源 |
| --- | --- |
| 基础固件 | [pbs05/ponwrt](https://github.com/pbs05/ponwrt) —— 基于 [ImmortalWrt](https://github.com/immortalwrt/immortalwrt)，加入 Airoha AN7581 / AN7583 的 **PON 驱动** |
| 上游框架 | [OpenWrt](https://github.com/openwrt/openwrt) / [ImmortalWrt](https://github.com/immortalwrt/immortalwrt) |
| LuCI 主题 | [eamonxg/luci-theme-aurora](https://github.com/eamonxg/luci-theme-aurora)（Apache-2.0），本仓库以本地包方式编译进镜像 |
| 中文语言包 | ImmortalWrt luci feed，通过 `CONFIG_LUCI_LANG_zh_Hans=y` 全量启用 |
| 网页 U-Boot（刷机用） | [Loong1996/ImmortalWrt-Airoha](https://github.com/Loong1996/ImmortalWrt-Airoha) 的 Web U-Boot |



## 二、构建配置

- **LuCI 简体中文** + **Aurora 主题**（仅全新安装或清空配置升级时设为默认主题与中文）
- **默认 LAN：`10.0.0.1/24`**，DHCP 池 `10.0.0.100–10.0.0.249`（仅全新安装或清空配置升级）

- **保留配置升级**：保留已有 LAN 地址、子网掩码、DHCP 池、LuCI 主题/语言及其它配置不被本仓库的首次初始化脚本重置；用户主动选择清空配置时采用上述默认值。

### 额外软件包

| 用途 | 内置项目 |
|---|---|
| 界面、升级 | `luci-theme-aurora`、LuCI 简体中文、`luci-compat`、`luci-app-ponwrt-update`、`curl`、`jsonfilter`、`ca-bundle` |
| DNS | dnsmasq（保留 DHCP/本地域名），DAE 可选 DNS 分流与域名阻断（默认不启用） |
| 代理 | 官方 DAE 2.1.3-r1、LuCI DAE、中文、GeoIP/GeoSite（源码候选） |
| DDNS、NAT端口映射、FRP 客户端 | `ddns-scripts`（含常用服务和 Cloudflare）、`natmap`、`xfrpc` 及各自 LuCI/中文 |
| UPnP | `luci-app-upnp`、`miniupnpd-nftables` |
| 远程组网 | `zerotier`、`luci-app-zerotier`、`wireguard-tools`、`kmod-wireguard`、`luci-proto-wireguard` |
| NPU 与 SoC 监控 | `luci-app-airoha-npu`（测试候选 1.4.0-r3：拓扑、终端流量、PPE、PSE、CPU 状态、受限运行时控制及限时烤机） |
| 文件与存储 | `openssh-sftp-server`、`fdisk`、`e2fsprogs`、`resize2fs` |
| IPTV（源码候选，尚未组装） | `luci-app-ponwrt-iptv`（网络 → IPTV，简体中文统一页面）、`igmpproxy`、`udpxy`、`luci-app-udpxy`（高级设置）；默认不开启 |
| 局域网扩展（源码候选） | etherwake、p910nd、USB 打印与蜂窝 modem 驱动、原生 NTP |
| 诊断 | `iperf3`、`bind-dig`、`ethtool-full`、`htop`、`openssl-util` |

全新安装默认关闭 DAE、DDNS、NATMap、xfrpc、UPnP 和 IPTV。由用户在 LuCI 中选择是否启用。OpenClash/Mihomo、AdGuard Home、Tailscale、Lucky 及 OpenClash 专用 Ruby 依赖不再预装；仍可通过现有软件包页面或可信来源按需安装，保留已有配置，不新设功能商店。完整固件的实际依赖与版本见该次 Release 附带的 `.manifest`。

### 额外特性

- **局域网扩展（源码候选，未组装）**：系统 → USB 扩展 → USB打印机共享、4G·5G / USB 设备（真实设备检测、禁用备用接口草稿）；服务 → 网络唤醒（LAN广播魔术包、DHCP/邻居记录与浏览器离线收藏）；系统 → 系统 → 时间同步（本地 NTP、指定 LAN/guest 区 UDP 123 IPv4/IPv6 重定向）。默认不启用打印、本地 NTP 服务、重定向或备用接口；保留已有配置。USB 打印机和 QMI/MBIM/ECM/RNDIS 需要匹配两套内核 ABI 的模块，待下一次授权构建及硬件测试。

- **新版 Airoha NPU 面板（仅源码候选）**：基于 [Enceka 1.4.0-r1](https://github.com/Enceka/luci-app-airoha-npu/tree/6bfd3877bae156ce6376cedf307259eccd1693b2) 的 PonWrt 1.4.0-r3，保留动态拓扑、终端流量、PPE 单流、PSE 队列、CPU/NPU 与旧版 Wi-Fi Token 诊断。标准 governor、min/max 仅接受当前内核公布的频点及有效范围，显式操作只写 sysfs，保留既有 cpufreq UCI 与启动配置，不新增启动时写入。高级 PLL 实验默认折叠锁定，仅支持已验证设备树及芯片 ID 的 Nokia MD UBI / MF stock 与 MF UBI，须可靠 CPU 温度 10–65°C、stock 上限额外 50 MHz 且不超过 1600 MHz（无余量禁用）、短效一次性授权和二次确认，固定寄存器映射、读回及错误恢复；一次成功或不确定失败后须重启，不修改电压、不持久化。**读回不等于实际频率稳定；设备过热、冻结或掉线时软件回滚无法保证，可能需要物理断电。** 执行器只在实验条件满足时允许操作；其它已识别板型仍可使用只读监控和内核标准频率设置。当前仅源代码、隔离 Lua/JS/Shell 模拟及翻译数据验证，未实际超频、未重编译或组装固件；不加入 QoSify。

- **U-Boot 联动与限时 CPU 测试（仅源码候选）**：基于 [pbs05/uboot-an758x](https://github.com/pbs05/uboot-an758x/tree/4686fb7f71d7a5f22a223b854fb0e5c291b48b48) 的独立 [源码补丁及安全设计](tools/uboot/README.md)，仅精确 MD/MF UBI 布局；U-Boot 始终以原厂频率启动，冗余环境先消费单次请求再交接 Linux，失败或重启不自动重试。NPU 页增加 8 秒 SHA256 正确性/温度/频率采样、曲线及停止，设备有响应时恢复原厂频率和调速器；本地确认仅在内存中记录，**未启用持久超频**。在「系统 → 备份与更新」独立 U-Boot 高级卡显示机型、布局、报告的引导版本及签名资产状态，匹配布局可确认只读备份 FIP/双环境并校验；备份含敏感配置，须通过 SSH 安全取回。已实现固定可信源、Ed25519 签名、SHA256 和 FIP 结构校验候选代码，当前未登记生产签名资产，禁止在线下载/刷写，不在普通固件升级时修改引导器。未实际超频、编译、组装或刷写，单 FIP 分区断电风险尚须实机恢复验证。

- **IPTV 直播播放器、游戏机屏蔽（仅源码候选）**：网络下各自独立页面。播放器仅导入用户自有 UDP/RTP 组播 M3U，支持分组搜索、本地浏览器解码及私网 LAN 订阅/VLC、IINA、Kodi；不内置频道源或转码。游戏机屏蔽支持显式全本地 DNS 客户端 DNS-only 试行（保留 PPE），严格按 MAC 双栈 nftset 仅预览，另可导出 DAE MAC+域名规则；不自动修改 DAE/代理/加速，重启后 DNS-only 规则失效。详见 [使用范围与限制](docs-player-gameblock-test.md)。

- **统一 IPTV 页面（仅源码候选）**：网络 → IPTV。基于 pbs05 的 [luci-app-iptv 0.1.0-r1](https://github.com/pbs05/openwrt-pon-userspace/tree/cce9d756742487b378749c606b30e13ee9b0f093/luci-app-iptv) 的 VLAN 网桥设计，三种互斥模式：机顶盒专用 LAN 口（分离 VLAN，可设置业务/组播/IGMP VLAN）、局域网原生 UDP/RTP（指定运营商源 CIDR 的 igmpproxy）、手机/电视 App（udpxy 转 HTTP、仅绑定现有 LAN IPv4，生成可复制的播放地址）。后两种须先建立实际已上线且具有 IPv4 的独立 IPTV 上联接口和防火墙区，并保留独立 LAN 区；不猜测运营商参数或认证。不预设 WAN 放行，系统默认关闭。每次变更须预览并明确确认；应用后 90 秒未确认自动回滚，保留原配置；机顶盒模式仅允许简单 br-lan 中的物理 LAN 口，必须保留至少一个其它管理 LAN 口，操作前请从其它端口或 Wi-Fi 登录。若用户另行修改受管配置或服务，管理器拒绝覆盖；私有备份保留于 `/etc/ponwrt-iptv-manager`，管理员需先解决冲突。网络 → IPTV → 高级 HTTP 转播（udpxy）保留原生页面及旧 URL，仍可用于手动管理，但与统一页互斥使用；不共装未经改造的上游 IPTV 启动脚本。当前仅源码、Lua/Node隔离测试已通过，尚未组装、验证实际路由器 nftables 或运营商线路；IPTV 本身只新增用户态包；本次整合另增 USB/打印/蜂窝驱动，须下一次授权时重建匹配的双 SoC 内核/模块，不能使用旧 IB。

- **DAE 内核支持（测试分支，AN7581 / AN7583）**：开启内核 BTF（`/sys/kernel/btf/vmlinux`）、BPF/JIT、TC-BPF、cgroup、kprobe/trace、stream parser、NETKIT，并内置同一内核 ABI 编译的 `kmod-sched-core`、`kmod-sched-bpf`、`kmod-veth`、`kmod-xdp-sockets-diag` 和官方空的 `vmlinux-btf-builtin` 能力包；预装签名验证的[官方 DAE 2.1.3](https://github.com/daeuniverse/dae/tree/0d85246c7aec30ca02bf82fcae213587f162de5c)、LuCI DAE、共享库、中文及完整 GeoIP/GeoSite；使用[官方 DAE OpenWrt APK 软件源](https://daeuniverse.org/openwrt/)的 @daeuniverse 用户态分支，固定包身份、SHA256、签名索引及公钥见 [inputs.json](tools/dae-preinstall/inputs.json)。不添加官方 OpenWrt 6.12 kmods/BTF 源，也不安装 honk/daed。默认 enabled=0，无代理订阅、节点、LAN/WAN hook 或 DNS 监听，不修改 dnsmasq、DHCP、防火墙或路由；首次启用需明确配置。完整调试符号仅保留于 CI 构建产物，不放入固件。实际运行与性能需设备测试。

- **Lucky 独立 APK 软件源**：新固件（AN7581 / AN7583）内置签名软件源及公钥，不默认预装 Lucky；可通过 LuCI「系统 → 软件包」或 `apk update` 后 `apk add lucky luci-app-lucky luci-i18n-lucky-zh-cn` 按需安装，之后单独升级。每日独立签名源检查不变，保留旧配置。[软件源](https://raw.githubusercontent.com/Snowail/PonWrt-Firmware-with-Autoupdater/lucky-apk-v1/aarch64_cortex-a53/packages.adb) · [版本与 ABI 配置](lucky-feed.json) · [维护者签名初始化](tools/lucky/bootstrap.ps1)。不要执行全量 `apk upgrade` 或关闭验签。
- **LuCI 接口状态修复**：无协议（`none`）接口在 netifd 未返回 IPv4/IPv6 地址时，显示底层设备的实际地址（例如 ZeroTier），过滤 IPv6 链路本地地址（`fe80::/10`）；不影响其他协议、已存在的接口地址与网络配置。
- **统一 APK 代理（全部支持机型）**：系统 → 软件包，在「配置 apk」后选择「设置代理」，与系统 → 备份与更新共用 `/etc/ponwrt-update.proxy`。两页均直接显示代理输入框，无需切换显示/隐藏。配置后，LuCI 和 SSH 的所有 HTTP(S) APK 请求优先走该代理；留空沿用原网络后端，代理下载失败时尝试直连。HTTPS 证书与 APK 签名均保持校验。该下载层使用经过定制的 apk-openssl 3.0.5-r6，后续升级系统 apk 包可能覆盖此定制。
- **可选恢复额外软件包（全部支持机型）**：在线更新刷写确认框新增「恢复额外安装的软件包」，默认不选；只记录用户额外主动安装的包名，与旧固件预装包及自动依赖区分，不复制旧 APK 数据库、world、包文件或版本固定。新固件启动后等待软件源可用，使用新软件源、共享代理及原有签名/TLS 校验逐包安装，已预装的包不重复安装。内核/核心系统包、来源或版本受限的包、需要替换现有系统组件的包不自动恢复；不可用的包留在失败清单，等待手动重试，自动尝试有限且不阻塞开机。手动上传/清空配置刷写不新增恢复行为。在线更新对 FIT/UBI 机型在刷写前读取实际可回收 FIT、rootfs_data 与空闲 UBI LEB 容量，排除校准及引导卷，并预留至少 16 MiB 写入区，容量不明或不足则阻止刷写。
- **精简核心与迁移（仅源码候选，未组装或发布）**：DAE 代替默认 OpenClash/Mihomo、AdGuard Home；Tailscale、Lucky 改按需安装，ZeroTier、WireGuard、已验证的 DAE BTF 内核、现有软件包代理和更新功能保留。DAE 的 DNS 分流与 `reject` 可用于域名阻断，不等价 AdGuard Home 的查询日志、拦截统计、按客户端策略或过滤列表界面。保留 dnsmasq DHCP 和本地域名解析；需要 DAE 独立 DNS 监听时需用户调配、避免回环 DNS，默认不做。官方完整 Geo 数据只增加约 2.6 MiB，保留默认依赖，禁止伪造空包。可选示例（仅在已正确配置并启用 DAE DNS 时，在 `dns.routing.request` 的 fallback 之前添加确实希望屏蔽的域名，如 `qname(full: ads.example.org) -> reject`；也可用已核验的 `geosite:category-ads-all` 数据集按需配置，不默认采用）。配置和节点由用户自行提供，不含自带订阅。
- **轻量公网连接（源码候选）**：DDNS 2.8.7-r5 + Cloudflare/通用服务、NATMap 20260214-r1、xfrpc 5.11.1004-r1（FRP 客户端，需自备兼容 frps，不是服务端），官方 A53 软件源共14包（含 LuCI、中文和 libevent 依赖），签名索引和 APK 校验值固定见 [inputs.json](tools/light-services/inputs.json)，因含安全修补保留精确 APK 版本固定，待审核再升级，不能全量升级覆盖修补。默认没有域名/凭据/STUN服务器/远端FRPS/示例SSH端口，不自动申请映射或改防火墙。DDNS 自定义服务下载强制 HTTPS/CA 验证及安全文件名，xfrpc 使用与实际 init 一致的启用和代理类型、私有配置文件，真实配置须验证后启动。NATMap 仅适合运营商 NAT/公网网络条件允许的端口映射，不能保证突破 CGNAT。三项仅覆盖 DDNS、NAT 映射与 FRP 客户端，不替代 Lucky 的 ACME 证书自动化、Web 反代、内网工具及所有协议能力；仍使用现有软件包页按需安装 Lucky。
- **首次配置向导（仅源码候选）**：光猫 → 首次配置向导；仅确认全新安装时在状态概览被动提示，保留升级不误弹。按真实设备/板型只读核对 19 个 profile 的校准备份目标、PON 注册、WAN 链路状态及人工操作说明；打开原生 PON/WAN 配置页，不读取、上传或写入校准镜像，不自动恢复、不 attach/create UBI、不更改网络，也不做外网探测。目标存在不等于校准有效；同设备备份的真实恢复仍须人工判断。向导唯一写操作是 0600 完成/跳过标记（保留升级）；不等于注册或联网成功。详见 [首次配置向导](tools/first-setup/README.md)。

- **菜单整理（仅源码候选）**：新增顶级「光猫」集中原 PON 状态、配置、设备条件允许的硬件身份和诊断；系统 → USB 扩展集中 USB 蜂窝设备与打印机；网络 → IPTV 下保留原生 udpxy 高级页，播放器依然独立。保留原网络/系统/状态原生页面、旧 URL、ACL、可选包和设备条件。详细菜单树与两 SoC 验证范围见 [菜单说明](docs-menu-layout-test.md)。

- **统一远程访问（源码候选）**：服务 → 远程访问，原生 LuCI 四个独立标签「DDNS 动态域名」「NATMap」「xfrpc」「ZeroTier」（ZeroTier 下保留配置及接口信息）。各标签保留原生页面、单独 UCI 表单、保存/重置及各自 ACL，不创建新的RPC或代理服务；原DDNS详情/编辑弹框及ZeroTier接口信息原样保留，不合并多份表单。标准 LuCI“保存并应用”仍使用系统原有全局待应用队列。旧路径继续通过无标题兼容路由访问，不同时显示重复菜单；缺少对应程序、页面或ACL时不出现该标签，其他可用标签不受影响。ZeroTier核心更新仍独立，菜单归属原LuCI包，精准固定已核验的 ZeroTier LuCI 版本，待更新审核后再换，避免直接升级覆盖导航。未修改此前无协议接口IPv4/IPv6地址显示修复、服务默认关闭或任何已有配置。本次仅源码与原生导航/表单模拟回归，未在实体设备或成品固件上验证。
- **首次精简迁移必须人工确认**：旧版自动恢复特意排除旧 ROM/world 中预装的包，即使勾选“恢复额外安装的软件包”，也不会恢复旧预装 OpenClash、AdGuard Home、Tailscale、Lucky。不能把此候选直接发布到旧固件的在线更新目录；先从旧设备在本地 LAN 管理入口运行 [只读预检](tools/dae-preinstall/migration-check.sh)，确认旧服务已主动停止/禁用、正常 DNS 和有线管理均可用（仅靠已有 Tailscale 远程连接不可操作），确认私有配置已单独备份，再选择手动测试镜像。若仍使用任何旧服务，继续旧版直到迁移或自行重新安装可信兼容包；OpenClash 没有已核验可用于当前固件的独立签名 APK 源，不承诺自动安装/恢复旧核心。新镜像保留旧服务标准配置路径（含 /etc/config/lucky、/etc/config/lucky.daji/ 和 /etc/lucky/）、DAE配置目录和已有 package restore；用户自定义状态/目录需在旧设备另行私密备份，新的 keep 规则不能追溯覆盖第一次升级。不得清理用户配置或自动重启旧服务。需过渡方案得到实机验证以后才能改变正式自动更新目录。

## 三、设备支持列表

全部 19 个 Profile（AN7581 15、AN7583 4）使用 Image Builder 生成日常升级镜像；不发布 recovery 镜像，因为日常基本不会去 U-Boot 刷机。正式发布的 sysupgrade 镜像采用 96 MiB 保守上限，原厂 Nokia MF 的独立 kernel 分区另外限 8 MiB。动态并行 NAND 机型的确切容量由设备实际布局决定，手动刷写前检查 UBI 实际可用空间，不能仅凭型号推断。Release 附 firmware-qa-summary.json 记录每个机型镜像大小、SHA256、内核模块校验及 ARM64 测试结果。

Actions 每天北京时间早上 8 点检查 PonWrt 更新，发现新提交后自动构建全部机型，校验通过后发布统一 Release。

| SoC | 设备 | Profile | 原厂校准/身份数据分区 |
| --- | --- | --- | --- |
| AN7581 | FiberHome AN4475 G2 | `fiberhome_an4475-g2` | `factory` |
| AN7581 | FiberHome HG5382A | `fiberhome_hg5382a` | `factory` |
| AN7581 | FiberHome HG5385F CT | `fiberhome_hg5385f-ct`、`fiberhome_hg5385f-ct-usb-sfp` | `factory` |
| AN7581 | FiberHome HG5585F CT | `fiberhome_hg5585f-ct`、`fiberhome_hg5585f-ct-usb-sfp` | `factory` |
| AN7581 | FiberHome HG5585F CU | `fiberhome_hg5585f-cu`、`fiberhome_hg5585f-cu-usb-sfp` | `factory` |
| AN7581 | Gemtek XG2010G | `gemtek_xg2010g` | `dsd` |
| AN7581 | Nokia XG-040G-MD UBI | `nokia_xg-040g-md-ubi`、`nokia_xg-040g-md-ubi-usb-sfp` | `bosa`、`ri` |
| AN7581 | Nokia XG-040G-TF UBI | `nokia_xg-040g-tf-ubi` | `bosa`、`ri` |
| AN7581 | UnionMan UNG00A | `unionman_ung00a` | `reservearea` |
| AN7581 | ZNXT ZN504XG-D | `znxt_zn504xg-d` | `reservearea` |
| AN7581 | ZNXT ZN515XG-D | `znxt_zn515xg-d` | `reservearea` |
| AN7583 | FiberHome HG5380A UBI | `fiberhome_hg5380a-ubi` | `bosa`、`ri` |
| AN7583 | FiberHome HG5580A UBI | `fiberhome_hg5580a-ubi` | `bosa`、`ri` |
| AN7583 | Nokia XG-040G-MF | `nokia_xg-040g-mf`、`nokia_xg-040g-mf-ubi` | `bosa`、`ri` |

设备列表来自 [pbs05/ponwrt](https://github.com/pbs05/ponwrt/blob/master/README_zh.md)。已实机验证 Nokia XG-040G-MD（UBI 版）。下方刷机说明适用于该版本。

## 四、首次使用

**⚠️刷本固件之前，先完成三件事**（缺一不可）：

1. 按 [Loong1996 网页 U-Boot 指南](https://loong1996.github.io/ImmortalWrt-Airoha/recovery-guide.html) 给机器刷好 **网页 U-Boot**；
2. 在备份页做一次**整片闪存备份**（`all_flash.bin`）；
3. 备份 **`bosa` 与 `ri` 两个分区**：`bosa` 是光模块校准数据，`ri` 是出厂 MAC / 序列号。
   这两个分区**每台机器唯一**，丢了无法还原原厂状态，PON 也可能无法注册。
   日常刷机不会动它们（只写 `fit` 卷），但**首次迁移/重建 UBI 前必须先备份**。

### 下载固件

**Releases** 里是已经构建好的镜像，不用自己编译。命名规则：

| 名称 | 含义 |
| --- | --- |
| Release | 每个版本集中提供全部机型固件，按文件名选择机型 |
| 版本显示 | 内核版本＋上游提交时间（北京时间） |
| `ponwrt-airoha-<soc>-<device_profile>-squashfs-sysupgrade.itb` | **正式固件**，U-Boot「日常刷机」用 |
| `*-initramfs-recovery.itb` | **试跑固件**，在基础构建 Artifact 中获取 |
| `sha256sums` | 所有镜像的 SHA256 校验值 |
| `version.json` | 全部机型的版本、下载地址与校验信息 |

例：`ponwrt-airoha-an7581-nokia_xg-040g-md-ubi-squashfs-sysupgrade.itb`
= SoC `an7581` + 设备 `nokia_xg-040g-md-ubi` 的正式固件。

### 刷机

1. 首次迁移参考指南 [网页写入三样](https://loong1996.github.io/ImmortalWrt-Airoha/recovery-guide.html#web-migrate)，重建UBI，并写入固件，然后在「按卷写入」中写回bosa和ri分区，也可以在固件启动后在 LuCI → 网络 → PON → 配置（源码候选调整为光猫 → PON 配置）最下方上传写入
2. **救砖/更新**：U-Boot 恢复页 →「日常刷机」，上传 `*-squashfs-sysupgrade.itb`
   - 只写 `fit` 卷，`bosa`（光模块校准）与 `ri`（出厂 MAC）**不会**被清掉
   - **不要勾「重建 UBI」**，除非你确实要清空整片闪存
3. 首次开机后使用 `http://10.0.0.1 `或 `http://immortalwrt.lan`登录LuCI

> ⚠️刷机可能消耗1-3分钟，若在5分钟后依然不见网络恢复，请检查设备上的指示灯（通常至少有3个）是不是停在常亮状态，此时手动开关电源即可。

### PON 注册

 网络 → PON → 配置（源码候选调整为光猫 → PON 配置）：

- 线路模式：默认或者你知道你在干嘛
- 序列号（SN）：运营商光猫的 SN
- Registration-ID：SN + Password 认证时填写的密码
- 认证方式按运营商来：
  - **LOID 认证**：在  `OMCI 设置` → `身份认证` 填 LOID 与 LOID 密码
  - **SN + Password (部分移动省份)**： 在 `Registration-ID` 填写密码
- 同时在 **系统 → 管理权** 里设置 root 密码

配置正确后 PON 状态应为 **O5 并常驻**。
相关讨论见 [right.com.cn 原帖](https://www.right.com.cn/forum/forum.php?mod=viewthread&tid=8486486)。

### PPPoE 拨号

**WAN 接口的设备默认是 `pon0`。** 如果线路是 VLAN 拨号，设备名要改成 `pon0.<你的 VLAN>`：

1. 先在**原厂光猫**里记下 PPPoE 的 **VLAN ID**（不同运营商、不同地区都不一样）；
2. LuCI → 网络 → 接口 → `wan` → **设备**：把 `pon0` 改成 `pon0.<你的 VLAN>` 比如 `pon0.81`；
3. **协议**选 `PPPoE`，填宽带账号与密码，保存并应用；
4. 如果PPPoE自动下发了 `WAN_6`，可以把自带的那个 `WAN_6` 删了。

### 桥接模式（可选）

想把 2.5G 的 `lan1` 直接透传给下游路由器：

1. 网络 → 接口 → 设备 → `br-lan`：把 `lan1` **解绑**；
2. 新建一个网桥，把 `pon0` 和 `lan1` 加进去；
3. 接口页面给这个网桥建一个**无协议（Unmanaged）**接口，并把它拉起来；
4. 下游路由器接 `lan1` 拨号即可，**所有 VLAN 都会透传**。

## 五、升级

- 手动升级用「系统 → 备份与更新 → 操作 → 更新固件」，或终端 `sysupgrade <itb>`

- `sysupgrade` 会保留 `/etc/config`（PON、PPPoE、静态租约、ZeroTier 身份等）

- 镜像里的 `uci-defaults` 只设置主题/语言/LAN 网段，不涉及 PON 与 PPPoE

  > ⚠️更新前强烈建议在同一页面最顶端 `生成备份` 

### 在线更新检查

「系统 → 备份与更新 → 操作」页面最下方新增 **在线更新检查** 面板：

| 项目 | 说明 |
|---|---|
| 当前版本 | 显示内核版本与上游提交时间 |
| 最新版本 | 显示最近一次成功检查的正式版本，可点击“立即检查”刷新 |
| 状态 | 显示最近检查的结果和时间，首次检查前显示“尚未检查” |
| 固件检查频率 | 默认每周，可选每天、每周、每 30 天或关闭，选择后自动保存 |
| GitHub 代理 | 国内访问 GitHub 不稳时可填代理，如 `http://10.0.0.5:7897` |
| 立即检查 | 手动刷新版本信息 |
| 下载固件 | 设备后台下载到临时存储。页面显示已下载大小和进度，重新打开可继续查看。下载完成后校验 SHA256 和设备兼容性。 |
| 刷写已下载固件 | 下载校验通过后可用。用户单独确认后再次校验本地镜像，再调用 `sysupgrade` 保留配置刷写。 |
| 设置代理 | 支持http代理，保存代理地址到 `/etc/ponwrt-update.proxy` |

GitHub 代理和固件检查频率会在保留配置升级时保留。旧固件没有登记代理文件的备份规则，因此首次升级到包含此修复的版本后，需要重新填写并保存一次代理地址；后续保留配置升级无需重填。选择不保留配置刷写或恢复出厂设置时，这些设置会被清除。

设备的 cron 每小时第 17 分核对是否到期。没有成功记录时进行首次检查，之后从最近一次成功检查开始计时。断网时保留上次成功结果，下一小时重试。发现与本机匹配的新固件后，登录 LuCI 的用户会看到可打开“备份与更新”的横幅。已打开的页面每分钟刷新本地提示，安装固件仍需手动确认。

  > ⚠️固件下载或刷机过程中可能出现XHR错误，通常可以忽略，设备重启重新登录后会消失

## 六、已完成的工作

- 单机型构建已生成 sysupgrade、recovery、软件包清单和 SHA-256 校验文件。[查看 #17 构建](https://github.com/Snowail/PonWrt-Firmware-with-Autoupdater/actions/runs/41230731864)
- 页面快速测试通道可单独安装和回滚 LuCI 升级页，已有固件可以直接验证页面改动。[安装与回滚说明](fast-ui/README.md)
- 更新后端支持手动检查、定时检查和登录提醒。测试机已成功查询正式发布版本。
- 公版软件包清单已接入完整构建。上方表格列出构建选择；已发布镜像的实际软件包以该版 Release 的 manifest 为准。[公版首次 Release 构建记录](https://github.com/Snowail/PonWrt-Firmware-with-Autoupdater/actions/runs/41294150019)

- 已加入多机型 matrix、精确匹配工具链缓存和各机型版本索引；待首次 CI 运行核验构建及缓存耗时。

## 七、致谢与许可

- PON 驱动与固件基础：[pbs05/ponwrt](https://github.com/pbs05/ponwrt)
- Web U-Boot 与刷机方案：[Loong1996/ImmortalWrt-Airoha](https://github.com/Loong1996/ImmortalWrt-Airoha)
- 主题：[eamonxg/luci-theme-aurora](https://github.com/eamonxg/luci-theme-aurora)（Apache-2.0）
- 上游：ImmortalWrt / OpenWrt（各自许可证）

本仓库的 workflow 与构建脚本以 MIT 许可提供；固件本身遵循各上游组件的许可证。
