# Graphite 1.0 对应源码与内核构建

## 原生基线

- 上游 OpenWrt/PonWrt 固定提交 `c2dec6dfb81255ba739eec13f186573318316fb8`；PON 驱动、用户态及其他 feed 固定版本见 `sources.lock.json` 和各组件的输入声明。
- 内核 Linux 6.18.67-r11，AN7581 与 AN7583 使用独立目标配置 上游源码目录的 `configs/an7581.config`、`configs/an7583.config`。同一目标的系统镜像、内核、BTF 和 kmod 必须为同一 ABI。
- r11 实际功能内核源提交 `b5c78c2e7d8ea401ebf9bebfd1ffe10cc222ca1c`，其后正式发行的版本、用户界面、文档和构建元数据修改不表示重新编译原生内核；发行证明分别记录实际功能内核源和最终组装源码。所有所用内核补丁的公开路径、顺序、原始/实际应用 SHA-256 见 [kernel-patch-selection-r11.json](kernel-patch-selection-r11.json)。对应原始可修改源码均保留。
- `999-z23` 为组合补丁上下文适配，映射文件记录精确的三个上下文行替换；实际新增/删除的代码行保持一致。其余 14 个补丁按原始字节使用。不要将整个 optional 目录直接复制进内核补丁目录。

在已按锁定上游/feeds 准备完成的 OpenWrt 源码目录，运行以下检查。`--apply` 仅复制已验证的精确必要补丁；不构建、不刷写。

```sh
python3 tools/release-v1/kernel/apply-r11.py --openwrt /path/to/openwrt
python3 tools/release-v1/kernel/apply-r11.py --openwrt /path/to/openwrt --apply
```

标准 Nokia MD UBI 另有独立 DT 源码衍生补丁，用于 native cpufreq 超频档位 (1250/1300/1350/1400 MHz)，不改变原生内核 Image、BTF、ABI 或模块。基于已准备好的精确 r11 标准 MD DTS 运行 `python3 tools/release-v1/kernel/apply-md-turbo-opp.py --openwrt /path/to/openwrt`；确认后增加 `--apply`。补丁与旧/新 DTS 摘要见脚本，其余 18 款设备树字节保持不变。

按目标配置分别构建原生内核及其所有匹配 kmod、ImageBuilder，再组装相应 Profile。原生用户态经过锁定补丁的 ponctl / pond、PON LuCI、omcproxy 与 PADI VLAN 探测包按 [组件来源及签名核对](../../tools/release-v1/native-components/README.md) 验证；不要混用不同目标或版本的内核模块。整机镜像应完成所有原始 APK 签名、求解得到的包清单、最终嵌入 Image/DTB、SquashFS 模块字节、APK 锁和容量核对。

## 机型能力与实际验证

- 标准 XG-040G-MD UBI 具有可选硬件终端计量的 DT 属性，其余 18 个 Profile 不包含计量或实验 DT 开关，保持正常流量转发。新安装默认不启用可选计量；用户可在支持机型页面启用。
- 标准 MD 通过实际光路、千兆宽带、分段 PON 接收下行卸载计数验收。其他机型通过各自的编译、签名、镜像与隔离用户态检查，实机光路和运营商适配依靠社区反馈。
- Nokia XG-040G-MF 原厂分区 Profile 单独使用 8 MiB 内核分区约束与 LZMA FIT、原厂 TAR 升级和对应 factory 组合。MF UBI 不能与原厂布局文件互换。

所有上游内核补丁按原 GPL 许可和作者署名提供；构建脚本和组件许可见仓库相应文件。
