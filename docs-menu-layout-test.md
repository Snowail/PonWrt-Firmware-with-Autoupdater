# LuCI 功能菜单（源码候选，未组装）

## 核对范围

上一版真实 Nokia XG-040G-MD UBI、XG-040G-MF stock DAE **内核测试**镜像（Actions 51939351476，artifact 17919860022 / 17919700934）菜单 JSON 一致。MD 镜像离线 APK 测试额外添加的 DDNS/NATMap/xfrpc 与原镜像区分。原镜像含 Lucky、OpenClash、AdGuard Home、Tailscale；以下候选移除这四个预装入口，仍支持安装可选包。新候选含 DAE、远程访问、USB、新 NPU、统一 IPTV、播放器、游戏屏蔽等源码，尚未构建出实际新镜像，不能认为已刷入设备。DAE 官方 APK 菜单/依赖与 SHA256、签名均独立验证，PON 原菜单与锁定 pbs05 源相符；NPU 源归属与 SHA256 验证。

## 推荐菜单树

`*` 表示依设备硬件、当前 UCI、实际安装的包/文件与 ACL 显示；所有页面仍受原权限控制。状态查询与网络配置不混为同一表单。

- **状态**：概览；路由（原生两种实现按 ip 工具互斥）；防火墙（nftables/iptables 按工具互斥）；系统日志（系统/内核）；进程；实时图表（负载/流量/无线* /连接）；无线信道分析*；SoC 状态（NPU/PPE/CPU/动态拓扑、流量、队列及受保护高级操作）；WireGuard 状态*。
- **光猫**（新顶级）：首次配置向导（独立只读状态 ACL、仅可标记完成/跳过）、光猫状态、PON 配置、硬件身份*（运行时板型标记）、光猫诊断*（原 debug 工具及各自原 PON ACL/UCI 条件）。向导仅在明确全新安装时于概览提示，无自动恢复或校准写入。
- **系统**：系统（常规/原生时间同步及局域网 NTP）；管理（设备密码、密码策略、SSH、SSH 密钥、HTTP(S)、软件源公钥）；插件；软件包（现有代理设置/可信源）；启动项；计划任务；挂载点*；LED*；备份与更新（固件/包恢复、更新代理、U-Boot 安全卡片）；USB 扩展（4G·5G / USB 设备、USB 打印机共享*）；重启；Argon 外观配置*。
- **服务**：远程访问（DDNS 动态域名、NATMap、xfrpc、ZeroTier 配置/接口信息*）；DAE*（官方原生页面、默认禁用）；网络唤醒 WoL；UPnP IGD & PCP*（原生页面）。原先服务下的独立 udpxy 高级设置移入网络→IPTV；只安装原生 udpxy 而无统一 IPTV 时自动显示独立兼容入口。自选服务仍可显示原包菜单。
- **网络**：接口（含 IPv4/IPv6、WireGuard、USB QMI/MBIM 等实际可用协议*）；交换机/VLAN*；无线*；路由；DHCP*；DNS*；诊断；防火墙（区域/端口转发/规则/NAT/IP 集合/自定义规则*）；IPTV（配置、原生高级 HTTP 转播 udpxy*）；IPTV 播放器（独立）；游戏机屏蔽。
- **VPN、NAS**：保留原生分类，无实际可访问子入口时由 LuCI 隐去，按用户自选软件出现；ZeroTier 已迁到远程访问。无线信道/接口、VLAN、LED、挂载、光猫身份等不强制假定所有型号具备。退出独立保留。

原生 USB 驱动及 NPU/DAE 候选要下一次匹配的新内核构建，不把 USB UI 误认为真实硬件即插即用。无线/网口能力取决于具体设备及现场 UCI 配置；无原生无线的 Nokia 不显示无线菜单（未创建 wifi-device）。

### 19 个现有正式机型差异（用公开 Release 的实际 manifest 核对）

19/19 均含 `luci-app-pon 0.1.0-r3` 与 `airoha-pon-debug`，可提供光猫状态/配置/诊断；硬件身份仍须运行时的 `/tmp/pon-board-identity.available`，manifest 本身不保证。具有 MT7915e/MT7916 驱动和 wpad 的 7 个 profile：HG5385F CT（含 USB-SFP）、HG5585F CT/CU（含各自 USB-SFP）、ZN515XG-D；AN4475-G2 有 hostapd/wpad，但无上述 MT7915e 组件，是否存在 `wifi-device` 以实机为准。其余 11 个 profile 的正式 manifest 不含 wpad/hostapd；不因为预装 LuCI 强制显示无线入口。

挂载点 (`block-mount`，11 个)：HG5385F CT 两款、HG5585F CT/CU 四款、Nokia MD UBI 两款、MF stock/UBI、ZN515XG-D。其余 8 个（AN4475-G2、HG5380A UBI、HG5382A、HG5580A UBI、Gemtek XG2010G、Nokia TF UBI、UNG00A、ZN504XG-D）原正式 manifest 不含 block-mount，除非未来实际安装，否则挂载点不出现。新 USB 驱动与设备端口能力必须按新匹配的内核和实机来验证，不能凭旧 manifest 宣称有硬件。PON、无线、交换机/VLAN、LED 等原生依赖完全保留。

## 兼容、安全与测试

- 保留 `admin/network/pon` 及其四页的无标题别名，原根链接仍直达状态，不会误进向导；新路径 `admin/pon/{status,config,hardware,diagnostics}`。向导新路径 `admin/pon/setup`（旧系统路径保留无标题别名），独立 ACL，不要求原 PON 权限。不改原生 JS、RPC、ACL、UCI、PON/校准动作。原有 URL、设备依赖和只读角色仍受原生 dispatcher 检查。
- 系统 USB 仍使用原 USB 检测/备用接口草稿与打印表单，旧 `admin/system/{ponwrt_usb,p910nd}` 路径可用。文件和 UCI 条件未满足则隐藏对应入口。没有合并不同表单或开机服务。
- `admin/network/iptv` 的默认配置页现在是 `admin/network/iptv/config`，旧首页仍 firstchild 进入原配置；`admin/network/iptv/advanced` 使用原生 udpxy 页面/ACL。保留旧 `admin/services/udpxy`；缺失统一 IPTV 时 `admin/services/udpxy-native` 自动显示，仍指向旧原生页。高级手动配置与统一管理互斥，UI 提醒用户；不新增防火墙或后台写入。
- PON (`0.1.0-r3`、A53) 与 udpxy LuCI (`26.288.69563~17f97c0`、noarch) 只从经校验的匹配 base APK 或此前导入的官方签名独立 feed 读取原始 menu，锁定实际菜单哈希/包版本。新菜单保留 APK 所有权，若未来直接升级 LuCI 包可能替换菜单，须重新审核；不限制独立 daemon 更新。最终 rootfs 验证菜单哈希、模式 0644、包版本、重复路径及缓存生成。在组装前使用测试分支校验，不改变生产 feed、公钥、固件或 Release。
- 两份真实旧镜像静态菜单比较、真实官方 udpxy APK 摘取、PON 真实菜单的临时 fixture APK（非生产包）通过。131,072 组 UCI/文件/ACL 条件（包括独立向导权限及缺少 PON 配置）与旧地址回归，直接执行锁定 LuCI `getChildren` 和 Aurora 原生渲染方法；原先 IPTV、远程访问、本地工具安全逻辑保持。权限不相交的只读角色可能看到父分组但没有可访问子标签；不会借分组放宽权限。未运行真实固件完整 dispatcher/硬件或做浏览器交互，待后续经授权的构建和实机测试。
