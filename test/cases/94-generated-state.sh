#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../lib/base-test.sh"

for cmd in mktemp cmp grep; do require_command "$cmd"; done
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
repo="$tmp/repo with spaces"
mkdir -p "$repo"/{autostart,niri,alacritty/themes,kitty/themes,tool,tools} "$tmp/home dir" "$tmp/work"
cp -- "$ROOT/install.sh" "$repo/install.sh"
cp -- "$ROOT/tools/check-sync.sh" "$repo/tools/check-sync.sh"
cp -- "$ROOT/autostart/com.pylogmon.Manggo.desktop" "$repo/autostart/"
cp -- "$ROOT/niri/noctalia.kdl" "$repo/niri/"
cp -- "$ROOT/alacritty/alacritty.toml" "$repo/alacritty/"
cp -- "$ROOT/alacritty/themes/noctalia.toml" "$repo/alacritty/themes/"
cp -- "$ROOT/kitty/kitty.conf" "$repo/kitty/"
cp -- "$ROOT/kitty/themes/noctalia.conf" "$repo/kitty/themes/"
printf '#!/usr/bin/env bash\nexit 0\n' > "$repo/tool/mycfg-post"
printf '#!/usr/bin/env bash\nexit 3\n' > "$repo/tool/mycfg-migrate"
printf '#!/usr/bin/env bash\nexit 0\n' > "$repo/tool/mycfg-pkgs"
chmod +x "$repo/tool/mycfg-post" "$repo/tool/mycfg-migrate" "$repo/tool/mycfg-pkgs"
cat > "$repo/MANIFEST.tsv" <<'EOF'
niri/noctalia.kdl	~/.config/niri/noctalia.kdl	user	generated niri theme	state
autostart/com.pylogmon.Manggo.desktop	~/.config/autostart/com.pylogmon.Manggo.desktop	user	Manggo autostart seed	state
alacritty/alacritty.toml	~/.config/alacritty/alacritty.toml	user	alacritty config
alacritty/themes/noctalia.toml	~/.config/alacritty/themes/noctalia.toml	user	generated alacritty theme	state
kitty/kitty.conf	~/.config/kitty/kitty.conf	user	kitty config
kitty/themes/noctalia.conf	~/.config/kitty/themes/noctalia.conf	user	generated kitty theme	state
EOF

awk -F '\t' '
  $1 == "niri/noctalia.kdl" { niri = $5 }
  $1 == "alacritty/themes/noctalia.toml" { alacritty = $5 }
  $1 == "kitty/kitty.conf" && $2 == "~/.config/kitty/kitty.conf" && $3 == "user" && $5 == "" { kitty_config = 1 }
  $1 == "kitty/themes/noctalia.conf" && $2 == "~/.config/kitty/themes/noctalia.conf" { kitty_theme = $5 }
  $2 ~ /^~\/\.config\/foot(\/|$)/ { foot = 1 }
  $1 == "autostart/com.pylogmon.Manggo.desktop" { autostart = $5 }
  $1 == "alacritty/" { directory = 1 }
  END { exit !(niri == "state" && alacritty == "state" && kitty_config &&
               kitty_theme == "state" && autostart == "state" && !directory && !foot) }
' "$ROOT/MANIFEST.tsv" || fail '真实 MANIFEST 分开部署 Kitty 配置与生成主题，保留运行状态，不部署 Foot'
pass '真实 MANIFEST 把生成主题和自启种子标为 state'

export HOME="$tmp/home dir"
run() { (cd "$tmp/work" && "$repo/install.sh" "$@"); }
autostart="$HOME/.config/autostart/com.pylogmon.Manggo.desktop"
niri_theme="$HOME/.config/niri/noctalia.kdl"
alacritty_config="$HOME/.config/alacritty/alacritty.toml"
alacritty_theme="$HOME/.config/alacritty/themes/noctalia.toml"
kitty_config="$HOME/.config/kitty/kitty.conf"
kitty_theme="$HOME/.config/kitty/themes/noctalia.conf"

run > "$tmp/plan.log" || fail '首次计划成功'
[[ -z "$(find "$HOME" -mindepth 1 -print -quit)" ]] || fail '计划模式不写入 HOME'
grep -q '计划  niri/noctalia.kdl' "$tmp/plan.log" || fail '计划包含缺失的 niri 主题'
pass '计划模式不写生成主题或自启种子'

run --apply > "$tmp/first.log" || fail '首次安装成功'
grep -q '^Exec="/usr/bin/manggo" --mygo-opened-at-login$' "$autostart" ||
  fail '自启种子使用两种打包都有的 /usr/bin/manggo'
pass '自启种子使用 /usr/bin/manggo'
! grep -q '/opt/manggo' "$autostart" || fail '自启种子不再引用 /opt/manggo'
cmp -s "$repo/niri/noctalia.kdl" "$niri_theme" || fail '首次安装初始化 niri 主题'
cmp -s "$repo/alacritty/themes/noctalia.toml" "$alacritty_theme" || fail '首次安装初始化 alacritty 主题'
cmp -s "$repo/kitty/themes/noctalia.conf" "$kitty_theme" || fail '首次安装初始化 Kitty 主题'
cmp -s "$repo/kitty/kitty.conf" "$kitty_config" || fail '首次安装写入 Kitty 声明式配置'
cmp -s "$repo/alacritty/alacritty.toml" "$alacritty_config" || fail '首次安装写入 alacritty 声明式配置'
pass '首次安装初始化三个生成主题和声明式配置'

printf '[custom]\nkept = true\n' > "$niri_theme"
printf '[custom]\nkept = true\n' > "$alacritty_theme"
printf 'background #123456\n' > "$kitty_theme"
printf 'include themes/noctalia.conf\n' > "$kitty_config"
cat > "$autostart" <<'EOF'
[Desktop Entry]
Type=Application
Name=Manggo
Exec="/custom/manggo" --mygo-opened-at-login
Terminal=false
X-GNOME-Autostart-enabled=false
EOF
printf 'user edited alacritty\n' > "$alacritty_config"
run --apply > "$tmp/second.log" || fail '重复安装成功'
cmp -s <(printf '[custom]\nkept = true\n') "$niri_theme" || fail '普通重装保留已有 niri 主题'
cmp -s <(printf '[custom]\nkept = true\n') "$alacritty_theme" || fail '普通重装保留已有 alacritty 主题'
cmp -s <(printf 'background #123456\n') "$kitty_theme" || fail '普通重装保留已有 Kitty 主题'
cmp -s "$repo/kitty/kitty.conf" "$kitty_config" || fail '普通重装仍安装 Kitty 声明式配置'
grep -q 'Exec="/custom/manggo"' "$autostart" && grep -q 'X-GNOME-Autostart-enabled=false' "$autostart" ||
  fail '普通重装保留应用生成的自启路径和关闭选择'
pass '普通重装保留生成主题和应用管理的自启设置'
cmp -s "$repo/alacritty/alacritty.toml" "$alacritty_config" || fail '普通重装仍安装 alacritty 声明式配置'
pass '普通重装仍安装 alacritty 声明式配置'

(cd "$tmp/work" && "$repo/tools/check-sync.sh" > "$tmp/sync-drift.log") ||
  fail '生成主题漂移不计同步失败'
grep -q '^drift .*alacritty/themes/noctalia.toml' "$tmp/sync-drift.log" ||
  fail '同步检查把 alacritty 主题漂移标为状态漂移'
grep -q '^drift .*niri/noctalia.kdl' "$tmp/sync-drift.log" || fail '同步检查把 niri 主题漂移标为状态漂移'
grep -q '^drift .*kitty/themes/noctalia.conf' "$tmp/sync-drift.log" || fail '同步检查把 Kitty 主题漂移标为状态漂移'
pass '同步检查区分生成主题漂移与声明式配置'

printf 'user edited again\n' > "$alacritty_config"
status=0
(cd "$tmp/work" && "$repo/tools/check-sync.sh" > "$tmp/sync-diff.log") || status=$?
assert_eq 1 "$status" '声明式 alacritty 配置漂移让同步检查失败'
grep -q '^DIFF .*alacritty/alacritty.toml' "$tmp/sync-diff.log" || fail '同步检查报告 alacritty 配置差异'

run --apply --restore-state > "$tmp/restore.log" || fail '显式恢复状态成功'
cmp -s "$repo/niri/noctalia.kdl" "$niri_theme" || fail '显式恢复覆盖 niri 主题'
cmp -s "$repo/alacritty/themes/noctalia.toml" "$alacritty_theme" || fail '显式恢复覆盖 alacritty 主题'
cmp -s "$repo/kitty/themes/noctalia.conf" "$kitty_theme" || fail '显式恢复覆盖 Kitty 主题'
cmp -s "$repo/autostart/com.pylogmon.Manggo.desktop" "$autostart" || fail '显式恢复覆盖自启种子'
cmp -s "$repo/alacritty/alacritty.toml" "$alacritty_config" || fail '显式恢复时仍安装声明式配置'
pass '显式恢复状态覆盖生成主题与自启种子'
