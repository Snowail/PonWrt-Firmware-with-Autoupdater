# DAE 配置与升级迁移

DAE 2.1.3 及 GeoIP/GeoSite、SmartDNS 随固件提供；DAE 默认关闭，内置直通配置用于学习和按需编辑。填写实际 LAN/WAN 接口、节点和分流规则，再进行配置校验、启动。SmartDNS 的全部流量须直通，首条有效 routing 规则：

```text
pname(smartdns) -> must_direct
```

升级前备份设备设置及额外服务的私有配置。旧版本预装的 OpenClash/Mihomo、AdGuard Home、Tailscale、Lucky 不会作为额外 APK 自动恢复；确认有线管理、DNS 和公网访问可用后再升级，按需手动安装组件。不要覆盖已有自定义配置。DAE 页面支持 GeoIP/GeoSite 同步更新，Doona 提供独立管理入口。

## 对应来源

[DAE](https://github.com/daeuniverse/dae)、[MetaCubeX](https://github.com/MetaCubeX/meta-rules-dat)。本目录 inputs.json 固定用户态包、签名公钥、归档及索引哈希；geodata-licenses 保留随数据提供的许可证。
