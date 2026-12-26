# IPTV 播放器与游戏设备屏蔽，仅测试源代码

- IPTV 配置与播放器各自独立，使用既有 IPTV HTTP 三模式及回滚；只支持用户自有合法组播 M3U。保存轮换密钥、清除撤销密钥。客户端下载列表指向已确认的私网 LAN udpxy，不提供外部源。
- 网页播放使用本地 MPEG-TS.js、MSE 浏览器解码；同源 CGI 只能连接当前已确认的 udpxy LAN 数字地址和已保存组播路径，不使用 DNS、重定向或 HTTP 代理。浏览器不支持 MPEG-2/HEVC 等编码或 uhttpd CGI 超时，请使用 VLC/IINA/Kodi。现有 HTTP guard 改为仅允许 LAN 与本机回环，其他接口继续拒绝；已使用旧版本受管 HTTP 模式的用户应在保存网络配置后重新预览/确认 HTTP 模式，确保回环规则更新。
- 游戏机屏蔽为独立页面，平台标签 Switch/PS/Xbox/Steam/Epic/自定义；Steam 与 Epic 提供来自官方连接要求的可审阅候选，其他平台自填。域名是后续解析的近似匹配，不保证精确分类；不自动导入共享 CDN。
- DNS-only 默认为关闭，必须明确同意所有使用本机 dnsmasq 的本地客户端（包括其他使用该 DNS 的局域网段）一起生效。仅在既有本地 dnsmasq 的有效、root 保护的 `/tmp/dnsmasq.d` 下创建独立临时文件，采用 `local=/域名/` 与 `address=/域名/#` 规则，并显式确认后重启 DNS。PPE 可继续启用；DAE/透明代理运行或本地监听范围无法确证时拒绝启用。不修改全局 UCI / 代理/加速。重启设备后试行规则失效，可随时通过页面撤销。直连 IP、已有 DNS 缓存/PPE 连接、DoH/DoT、动态域名可绕过，不能承诺全部厂商或全部游戏。
- 严格模式仅生成独立 nftables 表、按目标 MAC 限制 br-lan 外部双栈转发、按域名生成 dnsmasq nftset 映射的只读预览，真机验证流量排除前不执行；不关闭 PPE/软件卸载。DAE 模式仅导出经过输入校验的 `mac('...') && domain(suffix:...) -> block` 规则，用户可自行放入现有 routing{}，置于宽泛 direct/fallback 前；不自动启用或修改 DAE。该模式仅作用于 DAE 捕获、可识别 MAC 和域名的流量，不能约束已经绑定 PPE 的连接。
- 源代码仅：未运行实际光猫、未更改真实网络配置、未启动固件构建/Release。
