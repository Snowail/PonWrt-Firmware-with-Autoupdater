# AN7581 XG-PON 诊断源码

上游 [PonWrt](https://github.com/pbs05/ponwrt/tree/c2dec6dfb81255ba739eec13f186573318316fb8)、[openwrt-pon-drivers](https://github.com/pbs05/openwrt-pon-drivers/tree/2f248394e62648800ef8d03ded623eb6d6059597)，Linux 6.18.67。提供完整对应 GPL 驱动差异；未包含原厂专有固件。

AN7581 XG-PON 可从根权限 debugfs 读取 MBI/FE/FEC 诊断快照。主动恢复候选默认关闭，现有源码硬阻塞设备写入；此版本未宣称解决 XG-PON 芯片缺陷。AN7583 不启用该诊断路径。
