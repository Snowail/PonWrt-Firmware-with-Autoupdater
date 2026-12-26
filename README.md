# PonWrt Firmware (Airoha AN7581 / AN7583) with Autoupdater

本仓库用 GitHub Actions 自动构建 **pbs05/ponwrt** 固件（ImmortalWrt + Airoha AN7581/AN7583 的 PON 支持），并添加了Aurora 主题、简体中文、常用插件、修改了固定 LAN 网段 (10.0.0.2/24)。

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

- **LuCI 简体中文** + **Aurora 主题**（首次启动自动设为默认主题与中文）
- **默认 LAN：`10.0.0.1/24`**，DHCP 池 `10.0.0.100–10.0.0.249`

### 额外软件包

| 用途 | 内置项目 |
|---|---|
| 界面、升级 | `luci-theme-aurora`、LuCI 简体中文、`luci-compat`、`luci-app-ponwrt-update`、`curl`、`jsonfilter`、`ca-bundle` |
| DNS | `adguardhome`、`luci-app-adguardhome` |
| 代理 | `luci-app-openclash` 0.48.002、Mihomo v1.19.36 ARM64、必要用户态依赖 |
| DDNS、FRP、网络唤醒与公网服务 | `lucky`、`luci-app-lucky` |
| UPnP | `luci-app-upnp`、`miniupnpd-nftables` |
| 远程组网 | `zerotier`、`luci-app-zerotier`、`tailscale`、`luci-app-tailscale-community`、`wireguard-tools`、`kmod-wireguard`、`luci-proto-wireguard` |
| NPU 与 SoC 监控 | `luci-app-airoha-npu`（Airoha NPU、PPE、CPU 状态，只读监控） |
| 文件与存储 | `openssh-sftp-server`、`fdisk`、`e2fsprogs`、`resize2fs` |
| 诊断 | `iperf3`、`bind-dig`、`ethtool-full`、`htop` |

全新安装默认关闭 AdGuard Home、Lucky、UPnP、Tailscale 和 OpenClash。由用户在 LuCI 中选择是否启用。保留配置升级时沿用已保存的服务设置。完整固件的实际依赖与版本见该次 Release 附带的 `.manifest`。

### 独立软件源与 LuCI 修复

- **Lucky 独立 APK 软件源**：新固件（AN7581 / AN7583）内置签名软件源及公钥，支持通过 LuCI「系统 → 软件包」或 `apk update`、`apk upgrade lucky luci-app-lucky luci-i18n-lucky-zh-cn` 单独升级，无需重新刷机，保留现有配置。默认关闭 Lucky。[软件源](https://raw.githubusercontent.com/Snowail/PonWrt-Firmware-with-Autoupdater/lucky-apk-v1/aarch64_cortex-a53/packages.adb) · [版本与 ABI 配置](lucky-feed.json) · [维护者签名初始化](tools/lucky/bootstrap.ps1)。不要执行全量 `apk upgrade` 或关闭验签。
- **Lucky 每日独立更新**：Actions 每天北京时间 08:00（UTC 00:00）检查官方稳定版和 LuCI 配方发布号。仅版本确实前进且官方 ARM64 SHA-256、固定 ABI 与配方提交全部校验通过时编译；沿用既有公钥与独立签名源，签名及实际下载测试通过后原子更新索引和版本锁，不触发固件 Release。无变化不编译，预发布、配方不匹配、网络或编译失败不切换旧索引；可在 Actions 手动运行同一检查。
- **LuCI 接口状态修复**：无协议（`none`）接口在 netifd 未返回 IPv4/IPv6 地址时，显示底层设备的实际地址（例如 ZeroTier），过滤 IPv6 链路本地地址（`fe80::/10`）；不影响其他协议、已存在的接口地址与网络配置。

- **LuCI 缓存修复**：Image Builder 重用同一 APK 数据库时间时，按锁定 LuCI 源码及最终页面、共享脚本、模板和权限配置内容生成确定性的 `pon-<16位哈希>-<APK更新时间>` 资源版本。修改后的接口状态、备份与更新、软件包等页面不再因同一 APK 时间戳加载旧 JS；保留浏览器正常缓存，内容不变则继续复用。 修复通过 GitHub Contents API 获取的公开页面文件权限；正式构建从最终固件提取 rootfs，使用实际 ARM64 uhttpd 验证带版本参数的主要 LuCI JS 返回 HTTP 200，防止 403 回归。
- **统一 APK 代理（全部支持机型）**：系统 → 软件包，在「配置 apk」后选择「设置代理」，与系统 → 备份与更新共用 `/etc/ponwrt-update.proxy`。两页均直接显示代理输入框，无需切换显示/隐藏。配置后，LuCI 和 SSH 的所有 HTTP(S) APK 请求优先走该代理；留空沿用原网络后端，代理下载失败时尝试直连。HTTPS 证书与 APK 签名均保持校验。该下载层使用经过定制的 apk-openssl 3.0.5-r6，后续升级系统 apk 包可能覆盖此定制。
- **可选恢复额外软件包（全部支持机型）**：在线更新刷写确认框新增「恢复额外安装的软件包」，默认不选；只记录用户额外主动安装的包名，与旧固件预装包及自动依赖区分，不复制旧 APK 数据库、world、包文件或版本固定。新固件启动后等待软件源可用，使用新软件源、共享代理及原有签名/TLS 校验逐包安装，已预装的包不重复安装。内核/核心系统包、来源或版本受限的包、需要替换现有系统组件的包不自动恢复；不可用的包留在失败清单，等待手动重试，自动尝试有限且不阻塞开机。手动上传/清空配置刷写不新增恢复行为。在线更新对 FIT/UBI 机型在刷写前读取实际可回收 FIT、rootfs_data 与空闲 UBI LEB 容量，排除校准及引导卷，并预留至少 16 MiB 写入区，容量不明或不足则阻止刷写。
- **OpenClash（全部支持机型）**：服务 → OpenClash，内置[官方 OpenClash 0.48.002](https://github.com/vernesong/OpenClash/releases/tag/v0.48.002)及[官方稳定 Mihomo v1.19.36 ARM64](https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.36)核心（`/etc/openclash/core/clash_meta`）。默认不启用、不预置代理订阅，未启用时不启动核心或改动 DNS、防火墙、路由；保留用户已有配置。没有新增未经核验的 OpenClash 运行时软件源。全部 19 个 Profile 同样内置，默认关闭；当前仅 Nokia MD UBI 已实机验证，其余机型通过对应 Image Builder、容量门限和实际 ARM64 用户态回归。

- **Airoha NPU/SoC 状态监控**：状态 → SoC 状态。基于 [rchen14b/luci-app-airoha-npu](https://github.com/rchen14b/luci-app-airoha-npu/tree/561263eb624912cd427f3f4a09f3994a76f2ec6a) 官方源码，内置中文的本地只读版 1.0.1-r3。支持 AN7581/AN7583 的 NPU、PPE、CPU 状态和可用 WiFi 计数；缺少对应 debugfs/sysfs 数据时显示不可用。移除原来的 nlbwmon、luci-app-nlbwmon 及其语言包。为避免错误写入硬件寄存器，不提供上游直接 PLL 超频/频率写入 RPC，不修改既有内核或 /dev/mem 配置。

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

1. 首次迁移参考指南 [网页写入三样](https://loong1996.github.io/ImmortalWrt-Airoha/recovery-guide.html#web-migrate)，重建UBI，并写入固件，然后在「按卷写入」中写回bosa和ri分区，也可以在固件启动后在 LuCI → 网络 → PON → 配置 最下方上传写入
2. **救砖/更新**：U-Boot 恢复页 →「日常刷机」，上传 `*-squashfs-sysupgrade.itb`
   - 只写 `fit` 卷，`bosa`（光模块校准）与 `ri`（出厂 MAC）**不会**被清掉
   - **不要勾「重建 UBI」**，除非你确实要清空整片闪存
3. 首次开机后使用 `http://10.0.0.1 `或 `http://immortalwrt.lan`登录LuCI
**⚠️刷机可能消耗1-3分钟，若在5分钟后依然不见网络恢复，请检查设备上的指示灯（通常至少有3个）是不是停在常亮状态，此时手动开关电源即可。

### PON 注册

 网络 → PON → 配置：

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
