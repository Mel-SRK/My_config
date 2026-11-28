# 屏幕共享验收与回退

当前默认使用 `ScreenCast=gnome;`。`niri-screenshare` 已在隔离环境通过普通单窗口和整屏验证，可作为实机试用候选。暂时保留默认路由，因为候选少了虚拟来源能力，常用应用的实机验收也还待完成。

## 隔离验收

2026-11-29 使用无网络的 KVM 虚拟机、虚拟 DRM 显示器、独立 D-Bus 与 PipeWire。用户态使用 Niri 26.04-1、PipeWire 1.6.12、Portal 1.22.1-2、GNOME 后端 51.0-2、GTK 后端 1.15.3-2、wlr 0.8.4-1 和 Noctalia 5.6.0-1。接收端只处理测试窗口，通过 Portal 的 `OpenPipeWireRemote` 取到本地视频流。

| 后端 | `AvailableSourceTypes` | 结果 |
| --- | --- | --- |
| GNOME | 7 · 屏幕、窗口、虚拟来源 | 已核对声明，作为当前默认 |
| niri-screenshare v0.2.5 | 3 · 屏幕、窗口 | 两次单窗口和一次整屏均收到预定尺寸和交替颜色的帧。取消和关闭请求均未开流，停止后节点消失并且接收端退出。 |
| wlr | 1 · 本机为整屏 | Noctalia dmenu 显式选屏与取消通过，两次整屏均收到正确首帧并能停止。直连接收与 GStreamer 复测都只收到首帧，作为备用前需在实机复核持续播放。 |

配置候选时分别验证了 GTK 文件选择请求和一张真实的 wlr 截图。在候选的测试周期内，Niri、PipeWire 和 Portal 进程保持运行，未复现上游提到的部分 1.22.1 构建的会话启动崩溃。虚拟 GPU 上的 GStreamer GL 管线未协商成功，表中的候选帧由直接 PipeWire 接收端验证。实机还需用常用应用和独立测试窗口检查本地接收画面、取消、停止与重复开流，并在外屏接入后验证 DP-1、DP-2 的选屏。 [ScreenCast 接口](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html) · [候选上游](https://github.com/pantarune/niri-screenshare/tree/v0.2.5)

## 试用与回退

1. 用 AUR `niri-screenshare 0.2.5-1` 打包。其 `PKGBUILD` 从上游 GitHub 取 x86_64 发行件，依赖 `xdg-desktop-portal`、`pipewire`、`niri`、`gtk4` 和 `libadwaita`。离线构建和提取包内二进制复验均通过，发行归档 SHA-256 为 `708814e710a9ce460498eaa54588f75f72b49b7ad10485181121258b0101834f`。 [AUR 打包源](https://github.com/archlinux/aur/blob/niri-screenshare/PKGBUILD) · [v0.2.5 发行件](https://github.com/pantarune/niri-screenshare/releases/tag/v0.2.5)
2. 在候选首次激活前，通过 `niri-screenshare.service` 的用户级 override 设置 `Environment=NIRI_SCREENSHARE_NO_PORTAL_CONFIG=1`。测试时正是靠该变量保留了由 My_config 管理的 niri 专属路由。手动运行候选时也传入该变量，保留默认的显式分享选择框。 [候选的配置代码](https://github.com/pantarune/niri-screenshare/blob/v0.2.5/src/portal_config.rs)
3. 在[桌面管理面板](desktop-panel.md)只切换 ScreenCast 到 `niri`，沿用 GTK 文件选择、wlr 截图和 `default=gnome;gtk;`。等已有共享与 Portal 请求结束后，让 Portal 前端在下次登录时加载。先完成上面的实机验收，再决定是否推广。 [当前路由](../xdg-desktop-portal/niri-portals.conf)
4. 回退时将 ScreenCast 选回 `gnome`，也可执行 `mycfg-desktop portal-set REVISION ScreenCast gnome`，其中 `REVISION` 来自 `portal-status`。以新启动前端后的实际选择框和接收画面复核。仅需整屏时，可另试 `wlr`，在 `xdg-desktop-portal-wlr/config` 的 `[screencast]` 中使用 `chooser_type=dmenu` 和 `chooser_cmd=noctalia dmenu -p '选择要共享的屏幕'`。 [wlr 选屏设置](https://man.archlinux.org/man/extra/xdg-desktop-portal-wlr/xdg-desktop-portal-wlr.5.en) · [Noctalia dmenu](https://docs.noctalia.dev/noctalia/v5.6.0/launcher/#dmenu-mode)

试用期间保留 GNOME 后端，当前已装的其他后端没有声明 GNOME 提供的 Background、Clipboard、GlobalShortcuts、InputCapture、RemoteDesktop、USB 和 Wallpaper。将来若要卸载 GNOME 后端，先用 `sudo pacman -D --asexplicit nautilus` 保留作为依赖安装的 Nautilus，并用 `pacman -Qi xdg-desktop-portal-gnome nautilus` 和 `pactree -r xdg-desktop-portal-gnome` 核对相依包及其 `xdg-desktop-portal-impl` 需求。
