# 屏幕共享验收与回退

仓库默认 `ScreenCast=niri;gnome;`，供下一次 Portal 启动优先试用 `niri-screenshare`。两种后端都通过了客机的 Firefox 对照。候选还通过了实机单窗口、eDP-1 直连收帧，以及独立 Portal 上的物理 DP-1 Firefox 收帧。

Portal 启动时按顺序查找声明 ScreenCast 的已安装 `.portal` 文件，未安装 `niri-screenshare` 时选 GNOME。这份优先列表只参与启动选路，运行时不自动切换后端。 [Portal 路由规则](https://flatpak.github.io/xdg-desktop-portal/docs/portals.conf.html)

候选只声明屏幕和窗口两类。需要虚拟来源时选择 GNOME。

生产路由启用后仍需用常用应用验证选择、收帧和停止。物理 DP-2 未连接，实机 Firefox 经生产前端的共享和 Telegram 等应用的实际共享未验收。

## 隔离验收

2026-11-29 使用无网络的 KVM 虚拟机、虚拟 DRM 显示器、独立 D-Bus 与 PipeWire。用户态使用 Niri 26.04-1、PipeWire 1.6.12、Portal 1.22.1-2、GNOME 后端 51.0-2、GTK 后端 1.15.3-2、wlr 0.8.4-1 和 Noctalia 5.6.0-1。接收端只处理测试窗口，通过 Portal 的 `OpenPipeWireRemote` 取到本地视频流。

| 后端 | `AvailableSourceTypes` | 结果 |
| --- | --- | --- |
| GNOME | 7 · 屏幕、窗口、虚拟来源 | 已核对声明，Firefox 单窗口和整屏见下文。 |
| niri-screenshare v0.2.5 | 3 · 屏幕、窗口 | 两次单窗口和一次整屏均收到预定尺寸和交替颜色的帧。取消和关闭请求均未开流，停止后节点消失并且接收端退出。 |
| wlr | 1 · 本机为整屏 | Noctalia dmenu 显式选屏与取消通过，两次整屏均收到正确首帧并能停止。直连接收与 GStreamer 复测都只收到首帧，作为备用前需在实机复核持续播放。 |

配置候选时分别验证了 GTK 文件选择请求和一张真实的 wlr 截图。在候选的测试周期内，Niri、PipeWire 和 Portal 进程保持运行，未复现上游提到的部分 1.22.1 构建的会话启动崩溃。虚拟 GPU 上的 GStreamer GL 管线未协商成功，表中的候选帧由直接 PipeWire 接收端验证。 [ScreenCast 接口](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html) · [候选上游](https://github.com/pantarune/niri-screenshare/tree/v0.2.5)

## Firefox 对照

在同一断网客机里分别以一次性配置运行宿主已装的 Firefox 161.0-1。测试网页从客机回环地址调用 `getDisplayMedia`，在 Firefox 选「使用操作系统设置」，随后在真实 Portal 选择框中确认。D-Bus 发送者 PID 对应 Firefox，记录了 `CreateSession`、`SelectSources`、`Start` 和 `OpenPipeWireRemote`，返回的节点与 Niri 报告的共享来源一致。

| 后端 | 单窗口、整屏、再次开启 | 取消与停止 |
| --- | --- | --- |
| niri-screenshare v0.2.5 | 460×322 目标窗口、1280×800 的 `Virtual-1`、再次选择同一窗口。每次都收到四帧交替颜色，整屏中还识别到第二个合成窗口。 | Portal 取消返回 1，页面收到 `NotAllowedError`，没有开启流。每次停止后轨道结束、Portal 会话关闭、PipeWire 节点移除。 |
| GNOME 51.0-2 | 同一网页、分辨率、采样点和步骤均通过。 | 取消、停止和再次开启均通过。 |

Firefox 这轮只请求屏幕和窗口来源，浏览器对照期间相关进程保持运行。

## 实机 eDP-1

2026-11-29 在当前 Niri 登录会话并行运行候选，使用临时 `XDG_CONFIG_HOME` 和禁写变量。原生选择器经用户显式点选，复测将候选的来源枚举限于合成窗口和 eDP-1。接收端直连候选的 `impl.ScreenCast` 与它返回的 PipeWire 节点。整屏开流前让合成窗口覆盖内屏，每次仅在内存读取中心 9×9 取样区。

单窗口和再次开启均收到 560×392 帧，eDP-1 收到 2240×1400 帧。三次均确认了四帧交替蓝绿。缩放 1.166667 时，候选返回的逻辑尺寸分别为 480×336 和 1919×1200，接收端按 PipeWire 实际公布的格式协商。三次关闭后均移除了节点，测试程序也全部退出。真实 Portal 前端与 GNOME 的进程、路由和已有会话对象在验收前后一致。

实机的 Cancel 按钮仍待验收。取消、停止和再次开启已在客机使用 Firefox 验证。

## 实机 DP-1 Firefox

2026-11-29 使用 `docked-dp1`，物理 DP-1 为 2560×1440、200 Hz、缩放 1，eDP-1 关闭。一次性 Firefox 161.0-1 在只有回环接口的网络命名空间中访问本地 `getDisplayMedia` 页面。私有 D-Bus 上运行实际 xdg-desktop-portal 1.22.1-2，配置副本只将 `ScreenCast` 改为 `niri`。桥接把该前端的 ScreenCast 会话和关闭请求转给真实用户总线上临时启动的 `niri-screenshare` 0.2.5-1。Documents 使用挂载点夹具，Portal 自己通过 `OpenPipeWireRemote` 向 Firefox 交付真实宿主 PipeWire 的文件描述符，视频数据不经过 D-Bus 桥。

用户在候选原生选择器确认 DP-1。开流前检查合成窗口的不透明全屏覆盖、焦点与工作区。Firefox 的 PID、D-Bus 调用和实际视频链接对应 Niri 的 DP-1 共享，Portal 返回和 PipeWire 协商均为 2560×1440。浏览器轨道为 15 fps，在约 6.9 秒内观察到 104 帧，并在中心 9×9 区域的 7 次取样中确认了六张蓝绿交替帧。只保留取样指标。预检文件描述符可枚举其他媒体节点，实际 Firefox 视频输入只连接到获准的 DP-1 节点。

页面停止后轨道变为 `ended`，Portal 会话关闭，PipeWire 视频节点移除，Niri 共享数归零。私有前端改回 GNOME 后读取实际 GNOME 的来源掩码 7。生产 Portal 与 GNOME 的 PID、路由文件哈希和可见会话指纹前后一致，生产前端未重启，候选测试进程释放了总线名。本轮 DP-1 实测一轮开启和停止，未在生产前端上切换后端或做 GNOME 收帧对照，DP-2 当时未连接。

## 候选服务激活

包内 D-Bus 描述指向 `SystemdService=niri-screenshare.service`，并提供 `Exec=/usr/lib/niri-screenshare`。轻量客机通过 `dbus-daemon` 走了 `Exec`。设置 `NIRI_SCREENSHARE_NO_PORTAL_CONFIG=1` 时既没有新建通用 `portals.conf`，也保留了预置文件。去掉该变量的隔离对照会写入候选路由。

另一次断网客机启动使用真实的 systemd 262.2-1 用户管理器、dbus-broker 和包内 `niri.service`。实际 Portal 前端触发了候选用户单元，D-Bus 名称拥有者与单元的 `MainPID` 一致，GTK 与 wlr 用户单元也同时运行。用户级 override 中的变量传进了进程，通用配置哈希保持一致。`niri-shutdown.target` 停止了候选并释放 D-Bus 名称。

## 试用与回退

1. 用 AUR `niri-screenshare 0.2.5-1` 打包。其 `PKGBUILD` 从上游 GitHub 取 x86_64 发行件，依赖 `xdg-desktop-portal`、`pipewire`、`niri`、`gtk4` 和 `libadwaita`。离线构建和提取包内二进制复验均通过，发行归档 SHA-256 为 `708814e710a9ce460498eaa54588f75f72b49b7ad10485181121258b0101834f`。 [AUR 打包源](https://github.com/archlinux/aur/blob/niri-screenshare/PKGBUILD) · [v0.2.5 发行件](https://github.com/pantarune/niri-screenshare/releases/tag/v0.2.5)
2. 安装清单提供 `~/.config/systemd/user/niri-screenshare.service.d/10-mycfg-no-portal-config.conf`，只为可选服务设置 `Environment=NIRI_SCREENSHARE_NO_PORTAL_CONFIG=1`。用 `systemctl --user daemon-reload` 让用户管理器在候选首次启动前读入覆盖。手动运行候选时也传入该变量，并使用默认的显式分享选择框。 [仓库中的覆盖文件](../systemd/user/niri-screenshare.service.d/10-mycfg-no-portal-config.conf) · [候选的配置代码](https://github.com/pantarune/niri-screenshare/blob/v0.2.5/src/portal_config.rs)
3. 部署仓库的 `niri-portals.conf`，沿用 GTK 文件选择、wlr 截图和 `default=gnome;gtk;`。保留已有 Portal 会话，等前端自然重启或下次登录时加载，再用常用应用复验。 [当前路由](../xdg-desktop-portal/niri-portals.conf)
4. 应用共享失败时，在桌面管理面板手工选回 `gnome` 并保存。也可执行 `mycfg-desktop portal-set REVISION ScreenCast gnome`，其中 `REVISION` 来自 `portal-status`。前端下次启动后，以实际选择框和接收画面复核。仅需整屏时，可另试 `wlr`，在 `xdg-desktop-portal-wlr/config` 的 `[screencast]` 中使用 `chooser_type=dmenu` 和 `chooser_cmd=noctalia dmenu -p '选择要共享的屏幕'`。 [桌面管理面板](desktop-panel.md) · [wlr 选屏设置](https://man.archlinux.org/man/extra/xdg-desktop-portal-wlr/xdg-desktop-portal-wlr.5.en) · [Noctalia dmenu](https://docs.noctalia.dev/noctalia/v5.6.0/launcher/#dmenu-mode)

试用期间保留 GNOME 后端，当前已装的其他后端没有声明 GNOME 提供的 Background、Clipboard、GlobalShortcuts、InputCapture、RemoteDesktop、USB 和 Wallpaper。将来若要卸载 GNOME 后端，先用 `sudo pacman -D --asexplicit nautilus` 保留作为依赖安装的 Nautilus，并用 `pacman -Qi xdg-desktop-portal-gnome nautilus` 和 `pactree -r xdg-desktop-portal-gnome` 核对相依包及其 `xdg-desktop-portal-impl` 需求。
