plugin_dir="${XDG_DATA_HOME:-$HOME/.local/share}/noctalia/plugins/mycfg-desktop"
legacy="$plugin_dir/caffeine.luau"

if [[ ! -e "$legacy" && ! -L "$legacy" ]]; then
  echo "旧防休眠脚本已不存在：$legacy"
  exit 0
fi
if [[ ! -f "$legacy" || -L "$legacy" ]] || ! checksum=$(sha256sum -- "$legacy") ||
   [[ "${checksum%% *}" != '94ca88ef3dda16bc96f20ed738f3ecc6151e8d10537a8b2c74a398e7fa79a594' ]]; then
  echo "旧防休眠脚本内容不匹配，保留不动：$legacy"
  exit 0
fi
if ! cmp -s -- "$MYCONFIG_REPO/noctalia/plugins/mycfg-desktop/plugin.toml" "$plugin_dir/plugin.toml"; then
  echo '请先安装当前桌面管理插件，再清理旧防休眠脚本' >&2
  exit 1
fi
rm -- "$legacy"
echo "已清理退役脚本：$legacy"
