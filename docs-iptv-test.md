# IPTV 测试固件（仅 Actions Artifact，不发布 Release）

固定 AN7581/AN7583 基座已具备 IPv4/IPv6 multicast routing、bridge IGMP snooping、802.1Q 与 firewall4/nft bridge。IPTV 此次仅新增官方签名的 `igmpproxy`（IPv4 路由式组播）和 `udpxy`、LuCI udpxy 与中文包（组播 UDP → HTTP），两服务默认不启动、不配置特定运营商 WAN/VLAN/防火墙。实际启用前按运营商 VLAN、IPTV 上联、下联和已知源地址配置，需要时从系统启动项显式启用服务；udpxy 启用前指定可信 LAN 监听地址，勿暴露至 WAN。未引入重叠且仍含 fw3 zone 查询的 omcproxy。未改内核，因而未引入 DAE/BTF，也未更改生产软件源、版本索引或 Release。
