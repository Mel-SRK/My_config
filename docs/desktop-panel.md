# Noctalia 桌面管理

面向 Noctalia 5.6、kanshi 1.9 和 Niri 26.04。面板使用 Noctalia 自带的颜色、控件和本地 Luau 插件 API。

## 安装和启用

在日常使用的 My_config checkout 审核 `./install.sh` 的计划，然后运行 `./install.sh --apply`。清单会将 `mycfg/desktop` 放进 `~/.local/share/noctalia/plugins/`，并安装 `~/.local/bin/mycfg-desktop`。已有图形会话从该会话的终端运行以下命令，使 Noctalia 读入新配置并更新已有运行时状态中的插件开关。

```shell
noctalia msg config-reload
noctalia msg plugins enable mycfg/desktop
mycfg-desktop open
```

控制中心首页用右键点击「防休眠 · 管理」打开面板。左键仍调用 Noctalia 的防休眠切换，以 Noctalia 的开关提示为准。5.6 的首页只有六个位置，因此默认给防休眠快捷项增加第二个手势。已在 Noctalia 设置中自定义快捷项时，从「设置 → 控制中心」把对应的防休眠项换成「防休眠 · 桌面管理」。有空位时，也可以直接添加单独的「桌面管理」快捷项。 [Noctalia 5.6 插件说明](https://docs.noctalia.dev/noctalia/v5.6.0/plugins/) · [控制中心快捷项](https://docs.noctalia.dev/noctalia/v5.6.0/control-center/shortcuts/)

已安装的命令使用 `~/Projects/My_config`。仓库位于别处时，在命令的环境中设 `MYCONFIG_REPO` 为绝对路径，面板使用启动 Noctalia 时继承的同一变量。也可从该仓库直接执行 `./local/bin/mycfg-desktop`。显示和 Portal 的实机路径沿用 `MANIFEST.tsv`。

## 三页的行为

- **显示**读取 kanshi 的活动档位及 Niri 的实际模式、缩放、位置、旋转和 VRR。档位编辑写入已有的 `kanshi/config`，只改所选档位和连接器的参数。位置使用逻辑像素。已连接的屏幕使用 Niri 列出的同尺寸刷新率，离线屏幕使用配置中已有的同尺寸模式。每个档位必须保留一个启用输出，启用输出的位置不能重叠。
- **桌面集成**读取 niri 的 Portal 路由和已安装后端声明。文件选择与屏幕共享分别保存。wlr 提供整屏共享，当前 GNOME 后端声明支持单窗口。保存后等待 Portal 前端下次启动，正在使用的对话框或共享可以正常结束。面板提供可见的活动请求和共享线索。前端启动时间可用时，面板会显示它与配置写入的先后。实际交互由发起请求的应用验证。PDF、PNG 和纯文本的默认应用写入用户 MIME 配置，旧应用保留在回退顺序中。「主题设置」打开 Noctalia 自带设置。 [Portal 路由规则](https://flatpak.github.io/xdg-desktop-portal/docs/portals.conf.html)
- **维护**运行现有同步、软件包和待迁移检查，显示漂移条目及显示、Portal 的文件差异。这里的回退入口会打开对应页，供你查看状态和确认回退。

## 终端和回退

```shell
mycfg-desktop open integration       # display / integration / maintenance
mycfg-desktop display-status
mycfg-desktop portal-status
mycfg-desktop mime-status
mycfg-desktop maintenance
mycfg-desktop --help
```

命令以 JSON 返回结果。修改时使用对应 `*-status` 的 `revision`，例如 `mycfg-desktop display-apply REVISION mobile eDP-1 on 60002 1.25 --position=0,0`。刷新率单位为毫赫兹。预览会让现有 kanshi 重载实机文件，并核对 Niri 实际参数。默认 20 秒内可用 `display-confirm ID` 保留并同步回仓库，或用 `display-cancel ID` 回退。`ID` 取自预览结果，也可从 `display-status` 查看。取消、超时和应用失败会恢复文件并重载 kanshi。一次性 systemd 用户定时器独立于面板运行。「恢复上一份」或 `display-restore REVISION` 同样先预览。

`portal-set REVISION FileChooser gtk` 或 `portal-set REVISION ScreenCast gnome` 保存一个接口，`portal-restore REVISION` 回退最近一次保存。判断生效时以新启动的 Portal 和应用的实际对话框或共享结果为准。`mime-set REVISION text/plain APP.desktop` 保存一个默认应用，随后用 `xdg-mime` 核对。

遇到并发改动，维护页会显示实机与仓库的差异。先核对两边并合并到所需版本，再刷新面板。自动回退冲突时错误消息附有恢复记录路径，原始和预览内容保存在 `${XDG_STATE_HOME:-$HOME/.local/state}/my_config/desktop/`。需要停用面板时，先在「设置 → 控制中心」把该快捷项换回 Noctalia 的「防休眠」，再运行 `noctalia msg plugins disable mycfg/desktop`。
