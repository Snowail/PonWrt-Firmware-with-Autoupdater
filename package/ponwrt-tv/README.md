# PonWrt TV

在「服务 → IPTV → 客户端」启用独立电视客户端。先在「频道」导入有权使用的 M3U 或选择订阅，随后打开客户端入口。

- 支持分组、搜索、收藏、近期频道、键盘换台、全屏和浏览器支持的画中画。
- 组播使用已启用的 HTTP 转播；单播支持适配的 HLS/MPEG-TS，终端直接解码，不进行转码。无法播放的频道可改用 VLC、IINA 或 Kodi 等原生客户端。
- 安装为 PWA：Chrome/Edge 菜单选择安装应用；iPhone Safari 通过共享菜单添加到主屏幕。需信任设备 HTTPS 证书。
- ↑↓←→ 移动焦点；Enter 选台；PageUp/PageDown 换台；Space 暂停；M/F/P 静音、全屏、画中画；/ 搜索。
- 播放器默认关闭，面向家庭 LAN，不预置账号、绕过授权或开放公网入口。

## 源码与许可证

本包的 LICENSE 和 vendor 下的 LICENSE/NOTICE 保留对应许可。使用 [hls.js](https://github.com/video-dev/hls.js) 和 [mpegts.js](https://github.com/xqq/mpegts.js)；锁定版本及资源哈希见本包构建文件。
