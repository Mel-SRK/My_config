# Kitty 默认终端

## 部署

新装使用 `./install.sh --apply`。已配置的机器可以只更新终端相关文件。以下路径与 `MANIFEST.tsv` 一致。

| 仓库路径 | 安装路径 | 作用 |
|---|---|---|
| `niri/config.kdl` | `~/.config/niri/config.kdl` | Win+T 启动 Kitty，Niri 启动的进程继承 `TERMINAL=kitty` |
| `environment.d/terminal.conf` | `~/.config/environment.d/terminal.conf` | 由 systemd 用户环境生成器为新用户服务设置 `TERMINAL=kitty` |
| `kitty/kitty.conf` | `~/.config/kitty/kitty.conf` | Wayland、CaskaydiaCove Nerd Font Mono 11 pt、0.85 背景不透明度、模糊、关闭退出确认与提示音、tmux CSI u 快捷键透传和鼠标绑定 |
| `kitty/themes/noctalia.conf` | `~/.config/kitty/themes/noctalia.conf` | 配色种子，仅在目标缺失时初始化，运行后由 Noctalia 更新 |
| `noctalia/settings.toml` | `~/.local/state/noctalia/settings.toml` | 新装启用 Kitty 模板，升级保留已有状态 |

在已有系统上备份 Niri 和 Kitty 的主配置，再应用 Niri 的 `environment` 和 `Mod+T` 两处改动、安装新的 `terminal.conf`。如果 Kitty 主配置只有 `include themes/noctalia.conf`，可以直接用仓库主配置替换。另有自定义时，把仓库中的选项合并到现有文件，保留一条主题 include。Kitty 通过 Wayland 的背景效果协议向 Niri 26.04 请求模糊。 [Niri 26.04 发布说明](https://github.com/niri-wm/niri/discussions/3899)

Win+D 打开 Noctalia 启动器。Noctalia 按自身进程的 `TERMINAL` 为 `Terminal=true` 的桌面项目包装命令，例如从菜单启动 btop。Kitty 也可通过软件包自带的桌面项目直接打开。 [Noctalia 5.6 启动终端应用](https://docs.noctalia.dev/noctalia/v5.6.0/configuration/shell/#launching-apps)

## 已有 Noctalia 配置

注销图形会话后，从 TTY 操作。确认 Noctalia 已退出，备份 `${XDG_STATE_HOME:-$HOME/.local/state}/noctalia/settings.toml`，在 `[theme.templates]` 的 `builtin_ids` 中移除 `"foot"` 并保留 `"kitty"`。若 Kitty 尚未启用，只补上该项。用 `noctalia config validate "${XDG_STATE_HOME:-$HOME/.local/state}/noctalia/settings.toml"` 校验。Noctalia 5.6 自带的 Foot 模板撤销脚本会删除 Foot 的主题 include 和生成配色。在 Noctalia 停止时编辑模板列表，可保留这两个文件以及其余 Noctalia 设置。

重新登录后，Noctalia 随 Niri 启动并读取新环境和模板列表。用 `noctalia msg config-get theme.templates.builtin_ids` 核对已生效的列表。新开 Kitty 读取主配置和配色，使用 Ctrl+左键单击纯文本 URL 或 OSC 8 链接时经 `xdg-open` 调用系统处理器。

## 已有会话

- `niri msg action load-config-file` 让 Win+T 和之后由 Niri 新启动的进程使用新配置。
- `systemctl --user daemon-reload` 重新运行用户环境生成器。用 `systemctl --user show-environment | grep -x TERMINAL=kitty` 核对新服务的环境。
- 已运行的 Noctalia、终端和 Shell 仍持有启动时的环境。用冷登录验证 Win+D 启动 btop 等终端应用，并在新进程中核对 `TERMINAL=kitty`。已有 tmux 服务端和窗格自有一份环境，可在 tmux 外验证，或在需要更新的窗格内执行 `export TERMINAL=kitty`。
- 新开的 Kitty 进程会读取全部配置。已有 Kitty 可用 `Ctrl+Shift+F5`（或 `pkill -USR1 -x kitty`）重读配置，让静音、键盘与鼠标绑定生效。Wayland 后端和初次启动时的背景透明度以新开的 Kitty 进程为准。
- Kitty 不响应 tmux 的 xterm `modifyOtherKeys`（`\e[>4;2m`），因此主配置通过 `send_text all` 显式把 `Ctrl+1~9` 和 `Ctrl+Tab` / `Ctrl+Shift+Tab` 以 CSI u 发给 tmux，配合 `~/.config/tmux/.tmux.conf.local` 的 `extended-keys on` 使用，不改变 `Esc` 或其他常规按键行为。

## 回退

已有 Foot 软件包和配置可继续通过 `foot` 手动使用。恢复默认入口时，恢复 Niri 前述两处配置并移除新增的 `~/.config/environment.d/terminal.conf`。如果要恢复 Foot 配色的自动更新，可以在 Noctalia 已退出时将 `"foot"` 加回原模板列表。重新加载 Niri 配置和 systemd 用户环境，并在下一次图形登录验证 Win+T 和 Win+D。

## 验收记录

使用本机的 Kitty 0.51.1、Niri 26.04 和 Noctalia 5.6.0。交互验证使用私有 Labwc 和嵌套 Niri、独立 D-Bus、临时 HOME、虚拟指针与键盘。

| 检查 | 结果 |
|---|---|
| `niri validate -c niri/config.kdl`，以及对隔离安装路径执行同一命令 | 通过 |
| `kitty +runpy` 调用 Kitty 的 `kitty.config.load_config` 解析安装后的主配置 | 新装和升级均无解析错误，读到预期的字体、透明度、Wayland、模糊、关闭退出确认与提示音和配色设置；键鼠改动局限于上述鼠标绑定与 11 个 tmux CSI u 快捷键映射 |
| 实机端到端验证 Kitty CSI u 字节流直灌 `.tmux.conf.local`（`tmux 3.8`） | `Ctrl+1~9`、`Ctrl+Tab`、`Ctrl+Shift+Tab` 11 个快捷键全部准确切窗；`Alt+t/w/h/j/k/l/-/\` 正常工作 |
| 临时 HOME 运行 `./install.sh --apply`，再对已有状态运行相同命令 | 新装加载初始配色。升级从仅含主题 include 的 Kitty 主配置更新，保留生成配色、Noctalia 状态及原 Foot 文件 |
| `noctalia config validate` 校验种子和编辑后的升级状态 | 两份均通过。升级样本的模板列表仅移除 `foot`，保留 `kitty` 和其他设置。单独启动升级后的 Noctalia，IPC 读到新列表，Foot 文件逐字节一致 |
| 运行 systemd 的 `30-systemd-environment-d-generator`，在嵌套 Niri 执行 `niri msg action load-config-file` | 用户环境生成器输出 `TERMINAL=kitty`。Niri 同一进程重读后，新启动的子进程读到 `TERMINAL=kitty` |
| 在嵌套 Niri 按 Win+T，并在 Noctalia 启动器打开测试的 `Terminal=true` 项目 | 两条路径均启动原生 Wayland Kitty。测试程序记录 `TERM=xterm-kitty` 和 `TERMINAL=kitty`，Niri 收到 Kitty 的 Wayland 模糊区域请求 |
| 私有 Wayland 中点击纯文本 HTTPS 地址和 OSC 8 标签 | 普通模式和应用抓取鼠标时，Ctrl+左键单击都向记录型 `xdg-open` 传入准确地址。普通、Shift 和 Ctrl+Shift 单击均无调用。抓取模式下，普通和 Ctrl+Shift 单击的按下及松开成对到达应用。普通拖选和抓取时的 Shift 拖选均成功 |
| `test/run` | 15 个用例通过 |

实机应用后需做一次冷登录，核对当前用户服务环境、Win+T、Win+D 的真实桌面应用、系统浏览器接收链接以及壁纸上的视觉模糊效果。
