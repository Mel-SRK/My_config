legacy="$HOME/.config/environment.d/xwayland-satellite.conf"

if [[ ! -e "$legacy" && ! -L "$legacy" ]]; then
  echo "旧 XWayland 环境文件已不存在：$legacy"
  exit 0
fi
if [[ ! -f "$legacy" || -L "$legacy" ]] || ! checksum=$(sha256sum < "$legacy") ||
   [[ "${checksum%% *}" != 'd778e818cd875ebce7b46b37260065c5b6c0c1b418ab100cd22af01670c98585' ]]; then
  echo "旧 XWayland 环境文件与仓库版本不匹配，保留：$legacy"
  exit 0
fi
rm -- "$legacy"
echo "已清理旧 XWayland 环境文件：$legacy"
