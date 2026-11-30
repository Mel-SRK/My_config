# Manggo：niri 下的中英翻译

本机 `pacman -Q manggo` 记录为 `manggo 1.3.10-1`；`-1` 是 Arch 包的发布号，不是应用自己的版本号。命令为小写的 `manggo`，入口 `/usr/bin/manggo` 指向 `/usr/lib/manggo/manggo`。包由 pacman 记录和升级。截至 2026-11-30 查询 AUR 为 1.3.10-1，这里只作当日记录，普通装机不按固定版本处理。 [AUR manggo](https://aur.archlinux.org/packages/manggo) · [Manggo 更新清单](https://manggo.pylogmon.cn/assets/update-linux-amd64.json)

## 安装与恢复

正常装机路径是包管理器，不再使用仓库里的旧版本地 `PKGBUILD`：

```sh
sudo pacman -S --needed xdg-desktop-portal xdg-desktop-portal-gtk \
    xdg-desktop-portal-gnome xdg-desktop-portal-wlr wl-clipboard libnotify \
    tesseract tesseract-data-chi_sim tesseract-data-eng
yay -S --needed manggo          # 2026-11-30 查询 AUR 为 1.3.10-1；以安装时为准
pacman -Q manggo                # manggo 1.3.10-1；-1 是 Arch 包发布号
manggo --version                # 上游应用版本；不保证带 Arch 的 -1
command -v manggo               # /usr/bin/manggo
```

随后按仓库根目录的装机流程运行 `./install.sh --apply`。MANIFEST 包含 niri 快捷键、截图翻译脚本、Portal 路由和 Manggo 自启文件。若之前用过本地配方，先按本节装回 AUR 包，避免 pacman 同时保留旧的 `/opt/manggo` 文件和新的 AUR 包。

### 旧版本地配方（回退）

[`packages/manggo/PKGBUILD`](../packages/manggo/PKGBUILD) 固定为 1.3.9-0.1，已落后于上文当日查询的 AUR 1.3.10-1，只用于复现旧版或离线回退，不作为正常安装路径。它按上游 1.3.9 的目录把文件装到 `/opt/manggo/`，`/usr/bin/manggo` 是那里的符号链接；配方会下载并校验该版本的发布包。

```sh
(cd packages/manggo && makepkg -si)
# 或已有 manggo-1.3.9-0.1-x86_64.pkg.tar.zst 时：
sudo pacman -U manggo-1.3.9-0.1-x86_64.pkg.tar.zst
```

回退结束后重新安装 AUR 包即可回到 `/usr/lib/manggo/` 的包管理器布局。

在 Manggo 内设置翻译服务和目标语言。本机使用简体中文为默认目标语言、英语为备用目标语言。应用设置和服务凭据由 Manggo 管理，恢复时在应用内配置。

## 退役 Crow Translate

翻译入口已统一为 Manggo，仓库的快捷键、包清单和自启配置均不再引用 Crow Translate。本机原有的 `~/.config/crow-translate` 已移出配置目录。软件包由用户手动卸载：

```sh
sudo pacman -Rns crow-translate
```

该命令由 pacman 一并处理不再需要的依赖。Manggo 和截图所需的 Portal 配置继续保留。

## 快捷键

`Super` 是 Win 键，niri 配置中写作 `Mod`。

| 按键 | 操作 | 处理方式 |
|---|---|---|
| `Super+A` | 选中文字后翻译 | 优先读取 Wayland 主选区，必要时交给 `selection-translation` |
| `Super+S` | 框选屏幕区域后翻译 | 冻结画面，使用本地 Tesseract 识别中英文字，再交给 Manggo |
| `Super+Shift+A` | 打开输入翻译窗口，输入或粘贴文字 | `input-translation` |

这些键由 niri 注册，通过 `manggo --action <动作>` 调用。Manggo 未运行时会自动启动，已运行时转发给现有实例。应用内无需重复注册热键。

截图翻译会优先使用 `~/.local/bin/still` 或 `PATH` 里的 `still`，并要求同时安装 `grim` 和 `slurp`。缺少这些工具时，脚本会使用 niri 自带的冻结选区。niri 会把截图放入剪贴板，按 Esc 后脚本最多等待 60 秒。两条路径都可通过 `OCR_LANG` 指定识别语言。 [still 项目](https://github.com/faergeek/still)

`Super+Shift+O` 通过 niri 截图，并把 Tesseract 识别结果复制到剪贴板。`Super+Shift+S` 用于截图标注。

## 登录自启

在 Manggo 内开启开机自启后，应用生成 `~/.config/autostart/com.pylogmon.Manggo.desktop`。niri 会话通过 `xdg-desktop-autostart.target` 加载它，systemd 生成 `app-com.pylogmon.Manggo@autostart.service`。

仓库保存的自启种子使用 `/usr/bin/manggo`，1.3.9 的本地配方和 1.3.10-1 的 AUR 包都有这个入口。MANIFEST 把它标记为 `state`：普通安装只在文件缺失时初始化，已有的应用生成文件、`Exec` 路径和 `X-GNOME-Autostart-enabled` 选择都保留。只有 `./install.sh --apply --restore-state` 才用种子覆盖。之后在 Manggo 内开关自启，仍由应用管理该文件。

如需登录后只在托盘运行，在 Manggo 设置中关闭启动时打开设置窗口的选项。

自启配置在下次登录时加载，检查方法：

```sh
cat ~/.config/autostart/com.pylogmon.Manggo.desktop
systemctl --user is-active niri.service xdg-desktop-autostart.target
# 下次登录后检查实际的自启服务：
systemctl --user status app-com.pylogmon.Manggo@autostart.service
```

## niri Portal 路由

配置文件是 [`xdg-desktop-portal/niri-portals.conf`](../xdg-desktop-portal/niri-portals.conf)，安装到 `~/.config/xdg-desktop-portal/niri-portals.conf`。

| 接口 | 后端 | 用途 |
|---|---|---|
| FileChooser | GTK | 应用通过 Portal 打开或保存文件 |
| Screenshot | wlr | Manggo 等应用请求桌面截图 |
| ScreenCast | niri → GNOME | 屏幕共享与录屏，含单窗口共享 |
| Access | GTK | 桌面访问授权对话框 |
| Notification | GTK | 桌面通知 |

原配置把 Screenshot 和 Access 交给 GNOME，当前 niri 会话因此出现 `Unknown method 'InteractiveScreenshot'`、`Failed to show access dialog`，Manggo 提示“桌面拒绝了截图请求，或截图失败”。修复后 Screenshot 使用 wlr，Access 使用 GTK。ScreenCast 单独按描述文件选后端。 [屏幕共享验收与回退](screencast-acceptance.md)

Portal 前端在启动时读取路由，下次登录 niri 时生效。要在当前会话加载，先结束进行中的屏幕共享和其他 Portal 请求，再重启前端。

```sh
systemctl --user restart xdg-desktop-portal.service
```

可以从 Manggo 界面发起一次截图来检查 Portal。`Super+S` 使用上文的本地截图链路。查看 Portal 错误日志：

```sh
journalctl --user -b -u xdg-desktop-portal.service \
    -u xdg-desktop-portal-wlr.service -u xdg-desktop-portal-gtk.service
```

翻译结果取决于应用内配置的翻译服务。
