# 校准与身份分区备份

普通首次向导和专业「PON 参数与诊断」按设备及真实分区几何识别本机校准存储。全新使用请先离机保存原厂完整备份；不要跨设备、跨型号使用校准身份原件。对应备份为原始 .bin 或包含卷名及长度的 .pwb；可由本目录 inspect-backup.py 离线提取。

| 存储布局 | 对应机型 | 标准分区长度 |
|---|---|---|
| factory UBI | FiberHome HG5382A、HG5385F CT、HG5585F CT/CU（含 USB-SFP） | 1 MiB |
| factory UBI | FiberHome AN4475-G2、Gemtek XG2010G | 2 MiB |
| factory UBI | UnionMan UNG00A、ZNXT ZN504XG-D / ZN515XG-D | 2.25 MiB |
| bosa + ri UBI | Nokia MD / MD USB-SFP、TF、MF UBI | 262144 B |
| bosa + ri UBI | FiberHome HG5380A、HG5580A | 380928 B |
| bosa + ri MTD | Nokia MF 原厂布局 | 262144 B |

实际动态 UBI 容量可能不同，以界面核对的卷几何为准。18 个 UBI Profile 支持同机原件高级恢复：保留有效身份，核对铭牌，先保存并复核离机备份，断开光纤、停用 PON，稳定供电后按界面确认。优先备用卷与原子换名；空间不足时仅健康且匹配的动态卷可经额外确认直接写入。Nokia MF 原厂原始 MTD 提供完整只读备份；请使用与原厂分区布局匹配的独立恢复环境，避免把 UBI 恢复办法用于 raw MTD。
