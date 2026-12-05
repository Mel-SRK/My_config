# My_config

这台 ThinkPad T14 Gen4 (AMD) 上 Arch + niri + Noctalia 的配置留档。

## 预览

![预览图片.jpg](./预览图片.jpg)

仓库布局：

| 路径 | 内容 |
|---|---|
| 顶层目录（`niri/`、`alacritty/`、`noctalia/`…） | 镜像 `~/.config/` 下的同名子目录 |
| `home/` | 家目录点文件（`.zshrc`、`.gitconfig`、`.gdbinit`…） |
| `system-files/` | `/etc` 与 `/usr/local` 下手工改过的文件 |
| `archive/` | 已退役方案，只作历史留档，不要部署 |
| `tools/check-sync.sh` | 比对仓库与实机，只读 |
| `packages/` | 重装时要装的包清单（official / foreign） |
| `migrations/` | 一次性状态修复脚本 |
| `test/` | 本地测试集 |
| `MANIFEST.tsv` | 仓库路径 ↔ 安装路径映射，安装与校验脚本都读它 |

## 当前环境

- 合成器 **niri 26.04**（滚动式列布局）；桌面 Shell **Noctalia v5**（`extra/noctalia`，二进制 `noctalia`）
- 登录器 **greetd + noctalia-greeter**（`/etc/greetd/config.toml`）
- 显示：内屏 `eDP-1` 2240x1400@60.002、缩放 1.166667、启用 VRR。外接 HKC G27H2Max 2560x1440@200、缩放 1。显示参数和热插拔档位统一由 [kanshi](kanshi/config) 管理。
- 默认终端 Kitty，使用 CaskaydiaCove Nerd Font Mono 11 pt、Noctalia 配色、85% 背景不透明度和 Niri 原生模糊。Shell 使用 zsh + oh-my-zsh（`/usr/share/oh-my-zsh`）+ powerlevel10k。
- 输入法 fcitx5，当前默认 `pinyin`；X11/Java 应用走 xwayland-satellite
- 代理统一 `127.0.0.1:7897`（Clash Verge）；防火墙 firewalld（`nftables.service` 未启用）

## 键位速查

niri（`Super` 即 Mod）：

| 键 | 作用 |
|---|---|
| `Mod+E` | 打开 Nautilus 文件管理器 |
| `Mod+T` | 打开 Kitty |
| `Mod+D` / `Mod+B` | Noctalia 启动器 / 剪贴板面板 |
| `Super+Alt+L` | 锁屏；`Mod+O` overview |
| `Mod+H/J/K/L` | 焦点：左/下/上/右（加 `Ctrl` 变成移动） |
| `Mod+,` / `Mod+.` | 把右侧窗口并入当前列 / 把列底部窗口弹出为新列 |
| `Mod+[` / `Mod+]` | 上面两个动作的"智能版"：唯一窗口时并入相邻列，列里多窗口时把它拆出去 |
| `Mod+R` / `Mod+Shift+R` | 切换列宽 / 窗高预设；`Mod+F` maximize 列 |
| `Mod+V` 浮动、`Mod+W` 列内 tab 切换、`Mod+Q` 关窗 | |
| `Mod+Shift+E` / `Ctrl+Alt+Delete` | 退出 niri 会话；配置修改由 niri 自动重载 |
| `Mod+Shift+S` | 区域截图 → satty 标注，Enter 复制并存盘到 `~/Pictures/Screenshots` |
| `Mod+Shift+O` | 区域截图 → tesseract OCR（中英）→ 剪贴板 |
| `Mod+A` / `Mod+S` / `Mod+Shift+A` | Manggo 选词翻译 / 截图翻译 / 输入翻译（自动启动，无需在应用内注册热键） |
| `Print` / `Ctrl+Print` / `Alt+Print` | niri 内置：选区 / 整屏 / 窗口，直接进剪贴板 |

媒体键 `Ctrl+Alt+Left/Right` 或 `XF86AudioPrev/Next`，亮度走 `noctalia msg brightness-up/down`（不再用 brightnessctl）。

截图分两套：`Print` 系走 niri 内置，快，适合立刻要图；`Mod+Shift+S` 和 `Mod+Shift+O` 的选区也走 niri 截图 UI（选区期间冻结画面，grim + slurp 是实时画面，不冻结），选完再由 satty 标注或 tesseract 识别。`Mod+Shift+S` 存盘到 `~/Pictures/Screenshots`，只保留最近 200 张（`SCREENSHOT_KEEP` 可改，0 = 不清理），niri 自带 `Print` 存的图也计入。脚本在 `local/bin/screenshot-annotate`、`local/bin/ocr-region`。

Manggo 的截图快捷键通过本地 Tesseract 识别选区。应用内截图使用 wlr Portal，屏幕共享在 Portal 启动时按 `niri;gnome;`（Niri 优先、GNOME 后备）选择后端。手写顺序保持到明确选预设为止；选「仅 GNOME」会写入 `gnome;`，再选「Niri 优先，GNOME 后备」会写入完整的 `niri;gnome;`，不会只留一个 `niri;`。 [Manggo 安装与故障处理](docs/manggo.md) · [屏幕共享验收与回退](docs/screencast-acceptance.md)

tmux：前缀 `Ctrl+x`（连按两次透传字面 `Ctrl+x`；另有兼容前缀 `Ctrl+b`）。开启 `extended-keys`，配合 Kitty 以 CSI u 发送组合键实现无前缀高频快捷键：`Ctrl+1~9` 直切窗口、`Ctrl+Tab` / `Ctrl+Shift+Tab` 切换上/下窗口、`Alt+t` 新建窗口、`Alt+w` 关闭当前 pane、`Alt+h/j/k/l` 切换 pane、`Alt+-` / `Alt+\` 上下/左右分屏。默认开鼠标，选中即复制到系统剪贴板。

nvim：

`<leader>` 是空格。以下快捷键在普通模式使用：编辑后先按 `Esc`，再依次按空格和后续键（默认两键间隔不超过一秒，无需按住空格）。

| 类别 | 键 |
|---|---|
| 基础 | `t` 开关目录树，`<leader>e` 打开或聚焦目录树，`1`-`9` 切 buffer，`gt`/`gT` 下一个/上一个，`w`/`q` 保存/退出，`<C-_>` 注释，`<Esc>` 清搜索高亮 |
| 窗口 | `<C-h/j/k/l>` 移到左/下/上/右窗口；`<leader>ww` 循环切换，`<leader>ws`/`<leader>wv` 横分/竖分，`<leader>wc` 关闭，`<leader>wo` 只留当前窗口，`<leader>w=` 等宽等高 |
| 模糊搜索 | `<leader>ff` 文件名，`<leader>fs` 全局搜内容，`<leader>fb` buffer，`<leader>fh` 最近文件，`<leader>fg` git 改动 |
| LSP | `gd` 定义，`gr` 引用，`K` 悬停，`<leader>rn` 重命名，`<leader>ca` code action，`<leader>af` 格式化，`[g`/`]g` 诊断 |
| Git | `gn`/`gp` 上下 hunk，`<leader>gb` blame，`<leader>gp` 预览，`<leader>gr` 重置 |

Orca 内的 `Ctrl+W` 会关闭应用标签页，窗口操作使用上面的 `<leader>w…`；例如 `Esc` → 空格 → `e` 可从文件回目录树，树已关闭时也会打开。

补全 nvim-cmp + pyright；保存时 conform.nvim 调 black + isort；诊断只显示 ERROR。Markdown / rst / diff 不做全局行尾空白清理，保留有语义的空格。

## 终端与文件浏览

- `Super+T` 打开 Kitty。关闭退出确认与提示音（`enable_audio_bell no`），并将 `Ctrl+1~9` 与 `Ctrl+Tab` / `Ctrl+Shift+Tab` 以 CSI u 发给 tmux；用 `Ctrl` + 左键单击纯文本 URL 或 OSC 8 超链接，交给系统默认处理器。字体、透明度、模糊和鼠标设置在 `kitty/kitty.conf`，配色由 Noctalia 管理。 [终端切换与回退](docs/kitty-terminal.md)
- 交互式 Zsh 有 `eza` 时，`ls` 显示表头、颜色和 Nerd Font 图标，目录优先。`la` 含隐藏项，`ll` 还显示 `.` 和 `..`。`command ls` 可以直接使用 GNU `ls`。
- `Ctrl+T` 用 `fzf` 搜文件和目录。文件右侧预览前 200 行，使用 `bat` 高亮，目录则显示内容列表。已打开的 tmux 窗格用 `source ~/.zshrc` 加载更新。
- `fuck` 在第一次调用时初始化。Oh My Pi 的 `omp` 补全优先用软件包提供的版本。
- `git diff` 在交互终端用 Delta 显示行号，终端宽度达到 120 列时左右对照。Git 会查找 `PATH` 和 `~/.local/bin/delta`，找不到时输出原始差异。
- `Super+E` 用 `nautilus --new-window` 打开文件管理器窗口，可从侧栏查看、挂载和弹出可移动设备，也支持鼠标拖拽。需要在终端浏览时可以运行 `yazi`，`s` 搜文件名，`Shift+S` 搜文件内容。
- 应用通过 Portal 请求打开或保存文件时使用 GTK 对话框。 [niri Portal 路由](docs/manggo.md#niri-portal-路由)

## 装机

```shell
# 1. 装包
sudo pacman -S niri noctalia kanshi greetd extra/noctalia-greeter xwayland-satellite xorg-xwayland kitty nautilus tmux neovim \
               zsh fcitx5 fcitx5-chinese-addons fcitx5-qt fcitx5-gtk \
               swaybg firejail pwndbg qt6ct ttf-cascadia-code-nerd eza fzf bat git-delta xdg-utils
# 非官方仓库：oh-my-zsh-git（提供 /usr/share/oh-my-zsh）、fuck（= thefuck）
# powerlevel10k / zsh-autosuggestions / zsh-syntax-highlighting 放在 ~/.oh-my-zsh/custom/（git clone）

# 2. 取仓库并安装
git clone https://github.com/Mel-SRK/My_config && cd My_config
./install.sh            # 只打印计划
./install.sh --apply    # 真正写入（root 条目仍只打印 sudo 命令）

# 3. 收尾
./tool/mycfg-post           # 只打印后续步骤和计划，不改运行态
./tool/mycfg-post --apply   # 在用户图形会话中执行：修复权限与 tmux 链接、关闭 GTK 最近文件记录；Noctalia IPC 可用时定向合并顶栏入口并先备份。systemctl 命令仍需自己跑
```

`install.sh --apply` 结尾只以计划模式运行收尾，不会自动做 Noctalia IPC 合并；要落地必须在安装后单独运行 `./tool/mycfg-post --apply`。

若 `~/.tmux.conf` 或 `~/.tmux.conf.local` 已有其他配置，收尾脚本会保留原文件，执行其余收尾步骤，并提示 tmux 链接待处理。需要切换到仓库的 tmux 配置时，可以先备份并移走冲突的入口，再运行 `./tool/mycfg-post --apply`。

`install.sh` 不会碰 `archive/`。装完想确认有没有漏同步：

```shell
./tools/check-sync.sh          # 全量
./tools/check-sync.sh niri     # 只看匹配项
```

`install.sh --apply` 成功后会在 `${XDG_STATE_HOME:-$HOME/.local/state}/my_config/repo` 写入一行 `repo=本次 checkout 的绝对路径`（同目录临时文件原子替换）。已安装的 `mycfg-desktop` 和 Noctalia 面板据此定位仓库，不再默认假设 `~/Projects/My_config`。换 checkout 后重新运行新路径的 `./install.sh --apply` 即可重绑，维护页的「工作区」显示实际写入目标和来源；记录指向已移走的目录时会明确报错，不会改写到别的检出。`MYCONFIG_REPO` 仍可单次显式覆盖，旧安装没有记录时继续回退到 `~/Projects/My_config`。

安装默认保留 MANIFEST 中标记为 `state` 的已有文件（Noctalia settings、fcitx5 profile，以及 Noctalia 生成的 niri / Alacritty / Kitty 主题），缺失时才初始化。只有明确恢复留档状态时才用 `./install.sh --apply --restore-state`；该选项会覆盖现有状态。

`environment.d/` 里的变量要重新登录才对 niri 启动的应用生效。

`install.sh` 的计划和 `--apply` 都会处理默认应用：只给 `mimeapps.list` 里还没有的网页协议（`http`/`https`/`text/html`）、目录和 `mailto` 键补默认，已有用户选择和其他 MIME 组不动。网页统一用已记录在 `packages/foreign.txt` 的 Chrome，目录用 Nautilus；本机已有的 `userapp-*` Thunderbird 邮件选择保留，空环境用 `org.mozilla.Thunderbird.desktop`。没有 `xdg-mime` 时该步会提示，不影响其余安装。

greetd 的两个文件（`/etc/greetd/config.toml`、`/etc/pam.d/greetd`）装完都不需要重启 greetd：前者在 greetd 下次启动时读，后者每次认证都重读一遍。**不要在图形会话里跑 `systemctl restart greetd`** —— greeter 会去抢 `vt = 1`，把当前 niri 会话挤成 inactive：桌面消失、进程还在，再登录会被 `niri-session` 的 `A niri session is already running.` 挡在门外。真要立刻生效，等登出到登录界面之后再重启。万一已经踩了：`loginctl list-sessions` 找到自己那个 seat0 会话，切到另一块 VT 跑 `loginctl activate <会话号>`；同一块 VT 被 greeter 占着就先 `sudo systemctl stop greetd`。

## 迁移

`tool/mycfg-migrate list` 列出待办（无待办时退出码为 3），`tool/mycfg-migrate run` 只打印计划，
确认后用 `tool/mycfg-migrate run --apply` 严格按顺序执行。安装不会自动执行迁移。
成功的迁移在 `${XDG_STATE_HOME:-$HOME/.local/state}/my_config/migrations` 下记录 marker；
可用 `MYCONFIG_STATE_DIR` 覆盖整个目录。失败不记 marker，并停止后续迁移。
配置退役后需要清理旧路径、或有一次性状态修复时写一条迁移，遵守 [迁移约定](migrations/README.md)。

## 测试

运行 `./test/run` 执行 `test/cases/` 下的本地用例；`./test/run --host` 额外检查实机漂移。
可以用 `./test/run --filter manifest` 筛选文件名。失败时看输出中的日志路径，
每个用例的完整 stdout/stderr 都保留在打印的日志目录中。

## 软件包

`packages/official.txt` 是官方仓库的显式安装，`packages/foreign.txt` 是 AUR 或手工编译的，
只记包名不记版本。三档用法：

```bash
./tool/mycfg-pkgs check            # 缺哪些、哪些显式安装的包没记录
./tool/mycfg-pkgs write --apply    # 按当前机器重写清单（默认只预览 diff）
./tool/mycfg-pkgs install          # 打印补齐命令，不执行
```

已作为依赖安装的包也算已安装。未记录只统计两份清单都没列出的显式安装包。

换机器或重装时，先按说明用包管理器安装 Manggo（2026-11-30 查询 AUR 为 1.3.10-1，以安装时为准，不固定版本），再运行 `tool/mycfg-pkgs install` 并执行它打印的装包命令。最后运行 `./install.sh`，脚本结尾会提示缺包数量。 [Manggo 安装说明](docs/manggo.md)

这台机器的 `eza` 和 `delta` 目前位于 `~/.local/bin`，来自校验过的 Arch 官方包。`mycfg-pkgs check` 通过 pacman 查询软件包，因此这两个用户级安装仍显示为缺包。重装时可按清单安装官方软件包，由 pacman 管理更新。

用户级打包与 AUR 配置：`pacman/makepkg.conf` 关闭默认 `debug` 打包，`yay/config.json` 开启构建后自动清理缓存（`cleanAfter: true`，保留默认 `removemake`），只记录非默认覆盖项以避免本机路径或 yay 版本号漂移。

## 外接显示器（kanshi）

| profile | 触发 | 结果 |
|---|---|---|
| `docked-dp1` | 内屏和 DP-1 已连接 | 仅启用 `DP-1`，位置 `0,0` |
| `docked-dp2` | 内屏和 DP-2 已连接 | `DP-2` 在左 `0,0`，`eDP-1` 在右 `2560,0`，内屏启用 VRR |
| `mobile` | 仅内屏已连接 | 启用 `eDP-1`，位置 `0,0`，启用 VRR |

[`kanshi/config`](kanshi/config) 的顶层 `output` 给档位中列出的输出提供默认值。档位按已连接的整组输出匹配，关闭的内屏也参与匹配。`mobile` 显式 `enable`，从 `docked-dp1` 拔线后会重新启用内屏。niri 的 `focus-at-startup` 使启动时优先聚焦已连接的外屏。

开盖启动时，niri 先以首选模式、自动缩放和自动定位启用已接屏幕，随后由 `kanshi.service` 应用匹配档位。niri 重载时如果输出配置有改动，会清除运行时的输出设置。两份配置一起更新时，等 niri 重载成功后运行 `systemctl --user restart kanshi.service`，再用 `kanshictl status` 和 `niri msg outputs` 核对。停止 kanshi 后，已应用的输出设置仍会留在当前 niri 会话中。

## Noctalia v5

- 启动：niri `spawn-at-startup "noctalia"`；IPC 一律 `noctalia msg ...`（旧的 `qs -c noctalia-shell ipc call ...` 已失效）
- niri 启动时也运行 `swaybg` 来显示兜底壁纸，避免等待 Noctalia 加载时看到黑屏。换机器时把 [`niri/config.kdl`](niri/config.kdl) 里的图片路径改为实机路径。
- `~/.config/noctalia/config.toml`：声明式配置——backdrop、启动器/剪贴板面板里把 Tab 映射到 Up/Down、空闲时锁屏/熄屏但不自动挂起的长期默认
- `~/.local/state/noctalia/settings.toml`：运行时状态，**优先级高于 config.toml**。GUI 里改任何设置（换壁纸、调动画、开关组件）都会整份重写它，所以它一直在漂。仓库里的这份是**新装种子**：只在文件缺失时初始化，空闲默认锁屏/熄屏、不自动挂起；已有运行态不会被整份覆盖。改完设置同步进仓库：

  ```shell
  cp ~/.local/state/noctalia/settings.toml noctalia/settings.toml
  ```

- 升级已有机器时，先 `./install.sh --apply` 复制清单文件；它结尾只以计划模式运行 `tool/mycfg-post`，不会合并 Noctalia 运行态。之后单独运行 `./tool/mycfg-post --apply`，才会在 Noctalia IPC 可用时调用 `tool/mycfg-noctalia-entry apply`，只定向合并顶栏「桌面管理」入口和退役的防休眠快捷项，先写入备份再逐项校验，其他顶栏部件、顺序、布局和快捷方式不动。没有 IPC 时安装仍成功，并打印登录后要跑的命令；不会写整份旧 state。备份默认在 `${XDG_STATE_HOME:-$HOME/.local/state}/my_config/noctalia-entry/`。

- overview 背景要 `backdrop.enabled=true`（config 和 state 两处都要）+ niri 里 `match namespace="^noctalia-backdrop"`
- 声明式的值"不生效"时，先 grep state 那份
- 顶栏左端的「桌面管理」打开独立浮动面板，提供显示档位、桌面集成和维护检查。也可运行 `mycfg-desktop open`。控制中心保留 Noctalia 原生防休眠。 [部署、终端命令与回退](docs/desktop-panel.md)
- 空闲到点却没锁屏/熄屏时先看 `~/.cache/noctalia/noctalia.log`：出现 `idle behavior ... suppressed (screensaver inhibit locks=1)` 说明有程序持有 logind idle inhibitor，Noctalia 会跳过该行为，inhibitor 解除后从头重计（设置里「空闲」页的实时状态显示「已抑制空闲：外部来源」）。Chrome 播放音视频属于预期；OMP（oh-my-pi）的 `power.sleepPrevention` 默认 `idle`，agent 回合期间同样持有，`systemd-inhibit --list` 里是 `omp ... idle omp agent session block`。本机已设为 `off`（`omp config set power.sleepPrevention off`，写在 `~/.omp/agent/config.yml`，不由仓库部署，重装后手动再执行）。想立即熄屏按 `Mod+Shift+P`。

## 输入法

fcitx5。`fcitx5/profile` 的留档默认输入法是 `pinyin`，该文件按运行状态管理，普通安装保留实机已有选择；不再收录 `conf/cached_layouts` 缓存。切换键 `Ctrl+Shift`，另绑 `Alt+Shift`。
云拼音已开启，配置为 `fcitx5/conf/pinyin.conf` 中的 `CloudPinyinEnabled=True`；拼音、繁简转换和标点配置按实机留档。
环境变量在 `/etc/environment`：`QT_IM_MODULE` / `SDL_IM_MODULE` / `GLFW_IM_MODULE` / `XMODIFIERS`；`GTK_IM_MODULE` 是注释掉的——GTK 应用走原生 text-input，不需要它。

## GTK / Electron 暗色

`gtk-3.0/settings.ini` 与 `gtk-4.0/settings.ini` 用 `Adwaita` + `prefer-dark`，`environment.d/gtk-dark.conf` 再给 `GTK_THEME=Adwaita:dark`。

不要写成 `Adwaita-dark`：Electron 会把它当亮色主题，Obsidian / Sidra 就会变白（本机也没装 `gnome-themes-extra`，这个名字没有对应主题目录）。gsettings 里是 `gtk-theme='Adwaita'`、`color-scheme='prefer-dark'`。

## system-files（/etc 与 /usr/local）

只收手工改过、重装系统不会自动生成的东西：

- `/etc/greetd/config.toml` — greeter 命令与会话用户（`vt=1`、`noctalia-greeter-session`）
- `/etc/environment` — 输入法环境变量
- `/etc/pacman.conf` — multilib、blackarch（清华镜像 + `Required DatabaseOptional TrustedOnly`）、archlinuxcn、arch4edu（后两者继承全局签名策略）
- `/etc/pam.d/greetd` — 末尾追加的 `pam_gnupg` 段（登录时把密码预置给 session 阶段，供 gpg-agent 自动解锁）
- `/etc/systemd/system/clash-verge-service.service`、`/etc/systemd/system/kvm-nat-bypass-routes.service` + `/usr/local/sbin/kvm-nat-bypass-routes.sh`（后者用 `ip rule` 8800/8900 让 `192.168.122.0/24` 的 VM 流量绕开 mihomo TUN）
- `/etc/udev/rules.d/50-nuphy.rules`、`50-vgn-mouse.rules`、`90-micmute-led.rules`

**故意没收**：`/etc/fstab`、`/etc/kernel/cmdline`、`/etc/mkinitcpio.d/linux.preset`、`/etc/mkinitcpio.conf`、`/etc/locale.conf`、`/etc/vconsole.conf` —— 装系统时生成，而且夹带 UUID / PARTUUID 这类本机指纹，备份它们对恢复没有价值（换盘就变），需要时重装时重写即可。`/etc/nftables.conf` 也没收：本机 `nftables.service` 是 disabled + inactive，实际生效的是 firewalld。

## 麦克风静音 LED

ThinkPad Fn+麦克风键默认的 `audio-micmute` trigger 状态不同步，这里用脚本盯 PipeWire 事件手动控 LED：`micmute-led/micmute-led-sync.sh`（装到 `~/.local/bin/`）+ user 服务 + udev 规则。

前提：用户在 `input` 组。踩过的两个坑：

- udev 的 `GROUP=` / `MODE=` 只对 `/dev/` 节点生效，`/sys` 下的 sysfs 属性（LED 的 brightness）必须用 `RUN+=/usr/bin/chmod` + `RUN+=/usr/bin/chgrp`
- systemd 的 `StartLimitIntervalSec` 必须写在 `[Unit]` 段，写在 `[Service]` 会被忽略

## Java / X11 应用

`niri-session` 通过用户服务启动 `niri --session`。Niri 选择可用的 X11 显示编号，将 `DISPLAY` 传给它启动的程序，并在会话启动时导入用户 systemd 和 D-Bus。首次有 X11 客户端连接时，Niri 按需启动 `xwayland-satellite` 和 XWayland，因此新装需要 `xwayland-satellite` 与 `xorg-xwayland` 两个包。HMCL 的包装器和应用菜单入口都继承会话的 `DISPLAY`。`environment.d/java-awt.conf` 和包装器为 Java 设置 `_JAVA_AWT_WM_NONREPARENTING=1`，避免 Swing 窗口空白。 [Niri 的 XWayland 集成](https://niri-wm.github.io/niri/Xwayland.html) · [Niri 26.04 会话导出](https://github.com/niri-wm/niri/blob/v26.04/src/main.rs)

从有固定编号的版本升级时，先备份 `~/.local/bin/hmcl-bin` 和已有的 `~/.config/environment.d/xwayland-satellite.conf`。运行 `./install.sh --apply` 更新包装器，再按[迁移流程](#迁移)执行 `tool/mycfg-migrate run --apply`。普通安装是覆盖复制，旧文件由迁移清理。迁移仅删除与仓库退役版内容一致的普通文件。内容有改动的文件和符号链接会保留，需手动检查它们是否仍为 Niri 设置固定编号。

已有机器可用 `journalctl --user -u niri.service -b -g 'listening on X11 socket'` 查 Niri 选择的编号，用 `systemctl --user is-enabled xwayland-satellite.service` 和 `systemctl --user is-active xwayland-satellite.service` 查旧单元。若它是为 Niri 单独启用的，运行 `systemctl --user disable xwayland-satellite.service` 可取消下次启动。若仍有应用连着旧服务，等退出这些应用或结束旧会话后再停服务。其他合成器使用的服务应按其会话配置处理。

当前 Niri 会话中，可以让 Niri 的子进程用它自己的 `DISPLAY` 更新服务启动环境，无需重启合成器或已有的 X11 客户端。在该 Niri 会话的终端运行：

```shell
niri msg action spawn -- dbus-update-activation-environment --systemd DISPLAY
systemctl --user show-environment | grep '^DISPLAY='
systemd-run --user --wait --pipe --collect /usr/bin/xprop -root
```

导入命令由 Niri 异步启动。核对 systemd 中的编号与当前 Niri 日志一致后，再启动新的应用。如果只需回退包装器，复制备份到 `~/.local/bin/hmcl-bin` 即可。如果只需撤销旧单元的停用，在确认原单元曾启用、且它使用的编号可用后运行 `systemctl --user enable --now xwayland-satellite.service`。恢复备份的环境文件会在用户管理器下次读取 `environment.d` 时重新提供原值。若再次登录 Niri，会话启动仍会导出 Niri 自行选出的编号。

## CTF 样本沙箱（ctfdbg / ctfrun）

跑来路不明的二进制（题目附件、别人的 exp、AWD 里对手放的样本）等于把家目录、密钥、网络身份一起交出去。这两个是 firejail 包装器，默认只让样本看到它所在的当前目录。

```shell
cd ~/samples/bin/<题目>       # 必须先在样本目录里，别在 ~ 下跑
ctfdbg demo                   # 沙箱里用 pwndbg 调试（裸文件名自动补 ./）
ctfdbg demo -ex 'b *main'     # 后面的参数原样传给 gdb
ctfrun ./chall                # 直接跑样本
ctfrun python3 exp.py         # 跑 exp
ctfrun bash                   # 进沙箱内部看：mount / capsh --print / ls -a ~
ctfrun -n ./chall             # 放开网络（用你的 IP 出去）
```

同一用户在同一实际目录（按 `pwd -P` 解析软链接）、同一联网模式下，`ctfrun` 和 `ctfdbg` 会自动复用同一个具名沙箱；不同目录或不同联网模式使用独立沙箱。跨终端附加时，直接使用 exp 打印的沙箱内 PID：

```shell
# 终端 1：进入题目目录，启动 exp，保持目标进程存活（可在 process() 后 pause()）
ctfrun python3 ./exp_32_m.py

# 终端 2：进入同一题目目录，PID 以 exp 实际输出为准
ctfdbg -q -p 9
```

需要联网时两个命令都加 `-n`；默认断网命令不会加入联网沙箱。最后一个进程退出后沙箱结束，下次自动新建。升级前已运行的旧沙箱需要退出后重开。共享沙箱解决 PID 可见性，附加仍需满足系统 ptrace 权限。

| 参数 | 作用 | 代价 / 注意 |
|---|---|---|
| `--whitelist=$(pwd)` | 家目录换成空 tmpfs，只挂当前目录 | 看不到 `~/.ssh`、`~/.hermes`、`~/Documents` |
| `--net=none`（默认） | 只留 loopback，需要联网时加 `-n` | 断网 |
| `--private-tmp` / `--private-dev` | 私有 `/tmp`、精简 `/dev` | 样本写的临时文件退出即消失 |
| `--nodbus` | 不给 session dbus | 剪贴板 / 通知 / secret service 都用不了 |
| `--nosound` `--no3d` | 无音频 / 3D 设备 | — |
| `--caps.drop=all` / `--nonewprivs` / `--seccomp` | 丢能力、禁提权、拦危险 syscall | 极少数样本会被拦，属正常 |
| `--rlimit-nproc=2000` | 进程数上限 | 防 fork 炸弹拖死机器 |
| `--allow-debuggers` | 放行 ptrace | 必须开，否则 gdb 用不了 |

zsh 补全在 `local/completions/_ctfrun`（两个脚本共用，靠 `#compdef ctfrun ctfdbg`）。按脚本自己的解析顺序给候选：命令之前只补 `-n/--net/--no-net/-h/--help`，第一个词补当前目录里可执行的文件 + PATH 里的外部命令（`ctfrun python3 exp.py`），再往后原样透传只补文件名——`ctfrun ./chall -n` 里那个 `-n` 是给样本的，所以不会当自己的选项补出来。

系统目录（`/usr` `/lib` `/etc`）仍可见但只读——动态链接的程序必须读到 libc / ld.so 才能跑，把它们也藏起来程序根本起不来。

安全性边界：和 docker 同一批内核机制（namespace + seccomp + caps），**挡不住内核 0day**；当前目录可写，别把唯一原件放进去跑；联网档下样本以你的网络身份对外发流量。

## Hermes gateway

`systemd/user/hermes-gateway.service` 与 `.d/` 的四个 drop-in 均由 MANIFEST 管理：launch.conf 使用 `/usr/bin/hermes` wrapper，proxy.conf 配置 7897 代理，computer-use-wayland.conf 启用 Wayland，override.conf 保留 `OOMPolicy=continue`。
