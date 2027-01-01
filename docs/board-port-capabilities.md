# Graphite 各机型物理端口与能力表

由 19 个实际编译的 r4 DTB 与对应 OpenWrt board.d 网络声明核对。网口速率为板级标称值，实际协商/连接状态取自运行时；标称速率并非转发性能承诺。

| 固件 profile | LAN1 管理口 | 其他实体 LAN（标称） | 辅助接口（不作为物理 WAN2） | WAN2 候选 | 镜像端口（方向见 JSON） |
|---|---|---|---|---|---|
| fiberhome_an4475-g2 | LAN1 2.5G（组合口） / Realtek 2.5G C22 @7 (exact model unverified) | LAN2 1G、LAN3 1G、LAN4 1G、LAN5 1G | — | LAN2、LAN3、LAN4、LAN5 / USB（二选一） | LAN2、LAN3、LAN4、LAN5 → LAN2、LAN3、LAN4、LAN5；同一物理端口不可自镜像 |
| fiberhome_hg5382a | LAN1 2.5G / GPY211 | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| fiberhome_hg5385f-ct | LAN1 2.5G / GPY211C | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| fiberhome_hg5385f-ct-usb-sfp | LAN1 2.5G / GPY211C | LAN2 1G、LAN3 1G、LAN4 1G | LAN5（USB 后端别名，非独立铜口） | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| fiberhome_hg5585f-ct | LAN1 2.5G / GPY211C | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| fiberhome_hg5585f-ct-usb-sfp | LAN1 2.5G / GPY211C | LAN2 1G、LAN3 1G、LAN4 1G | LAN5（USB 后端别名，非独立铜口） | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| fiberhome_hg5585f-cu | LAN1 1G / Integrated C22 PHY | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN1、LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| fiberhome_hg5585f-cu-usb-sfp | LAN1 1G / Integrated C22 PHY | LAN2 1G、LAN3 1G、LAN4 1G | LAN5（原生 SFP）、LAN6（USB 后端别名，非独立铜口） | LAN2、LAN3、LAN4 / USB（二选一） | LAN1、LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| gemtek_xg2010g | LAN1 10G / RTL8261N | LAN2 10G、LAN3 2.5G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | 无同交换域端口对 |
| nokia_xg-040g-md-ubi | LAN1 2.5G / EN8811H | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| nokia_xg-040g-md-ubi-usb-sfp | LAN1 2.5G / EN8811H | LAN2 1G、LAN3 1G、LAN4 1G | LAN5（USB 后端别名，非独立铜口） | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| nokia_xg-040g-tf-ubi | LAN1 2.5G / EN8811H | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| unionman_ung00a | LAN1 2.5G / EN8811H | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| znxt_zn504xg-d | LAN1 2.5G / EN8811H | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| znxt_zn515xg-d | LAN1 2.5G / EN8811H | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| fiberhome_hg5380a-ubi | LAN1 2.5G / YT8821（板级 DTS 标签，C22） | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| fiberhome_hg5580a-ubi | LAN1 2.5G / YT8821（板级 DTS 标签，C22） | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| nokia_xg-040g-mf | LAN1 2.5G / EN8811H | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |
| nokia_xg-040g-mf-ubi | LAN1 2.5G / EN8811H | LAN2 1G、LAN3 1G、LAN4 1G | — | LAN2、LAN3、LAN4 / USB（二选一） | LAN2、LAN3、LAN4 → LAN2、LAN3、LAN4；同一物理端口不可自镜像 |

## 约束与证据

- **LAN1** 是所有19个机型/变体的统一管理与恢复目标：保留在普通 LAN 中，不能选作 WAN2 或镜像目标。U-Boot 的实际恢复端口由独立引导验证确定，本表不宣称19个机型均已实机通过。
- LAN1 的实际速度不同：多数 2.5G，HG5585F CU 为集成交换机 1G，Gemtek XG2010G 10G。AN4475-G2 的 LAN5 是真实 GE 铜口；CT/MD USB-SFP 版 LAN5 是 USB 后端别名，CU USB-SFP LAN5 为额外原生 SFP、LAN6 USB 别名。
- WAN2：每台设备仅选一个有线候选或 USB 上网设备。动态校验物理 netdev、br-lan 布局、已拔线、保留管理口、现有防火墙及路由/镜像配置；设备别名及SFP变体附加端口不进入当前物理 WAN2。
- 硬件镜像候选：仅集成 Airoha DSA 同芯片端口；当前 WAN2 和不在普通 LAN bridge 的端口排除。LAN1 可作为来源（仅 CU 的集成 DSA LAN1），不能作为目标。驱动启用必须确认 TC in_hw；没有硬件支持时不会降级为纯软件镜像。
- 端口聚合：当前 mt7530 驱动无 port_lag_join/leave/change，全部19个 profile 的 aggregation.supported=false。候选同芯片端口域仅供将来研究，不代表已支持。
- 机器可读表：overlay/usr/share/ponwrt/board-ports.json（schema graphite-board-port-capabilities-v1），逐profile含 DTB SHA256、Linux netdev、DSA物理寄存器索引、PHY/MAC路径、标称速率、WAN2/镜像资格与聚合证据。
- 证据源：实际 r4 native proof native_profiles 记录和对应已校验 DTB；OpenWrt target/linux/airoha/{an7581,an7583}/base-files/etc/board.d/02_network；Linux drivers/net/dsa/mt7530.c 的 mirror hooks、硬件判断。表中标称 PHY 由 DTB phandle、board.d 确认；精确芯片未确认的 PHY 标为 generic C22。HG5380A/HG5580A 的 C22 PHY 在原始板级 DTS 中明确标名 yt8821，AN4475-G2 的 C22 PHY 有 Realtek 属性但具体型号未确定；未进行实际 PHY ID 实机探测。
