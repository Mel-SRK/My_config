#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../lib/base-test.sh"

if command -v niri >/dev/null 2>&1; then
  require_command niri
  niri validate -c "$ROOT/niri/config.kdl" || fail 'niri 配置语法'
  pass 'niri 配置语法'
else
  skip 'niri 配置语法' '缺少命令：niri'
fi
require_command git
files=$(git -C "$ROOT" ls-files '*.sh') || fail '取得 git 跟踪的 shell 文件'
while IFS= read -r file; do
  case "$file" in ''|archive/*) continue ;; esac
  bash -n "$ROOT/$file" || fail 'bash 语法' "$file"
  pass "bash 语法：$file"
done <<< "$files"
# tool/ 和 local/bin 下的脚本没有 .sh 后缀，git ls-files '*.sh' 扫不到
for file in "$ROOT"/tool/mycfg-* "$ROOT"/local/bin/*; do
  [[ -f "$file" ]] || continue
  case "$(head -n 1 -- "$file")" in
    *python*)
      python3 -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' "$file" ||
        fail 'python 语法' "${file#"$ROOT"/}"
      pass "python 语法：${file#"$ROOT"/}"
      ;;
    *)
      bash -n "$file" || fail 'bash 语法' "${file#"$ROOT"/}"
      pass "bash 语法：${file#"$ROOT"/}"
      ;;
  esac
done
if command -v zsh >/dev/null 2>&1; then
  for file in home/.zshrc p10k/.p10k.zsh; do
    zsh -n "$ROOT/$file" || fail 'zsh 语法' "$file"
    pass "zsh 语法：$file"
  done
else
  skip 'zsh 语法' '缺少命令：zsh'
fi
for file in "$ROOT/kanshi/config" "$ROOT"/systemd/user/*.service; do
  [[ -f "$file" && -s "$file" ]] || fail '配置存在且非空' "$file"
  pass "配置存在且非空：${file#"$ROOT/"}"
done
if command -v python3 >/dev/null 2>&1; then
  python3 -c '
import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    data = json.load(f)
assert isinstance(data, dict), "not a JSON object"
clean_after = data.get("cleanAfter")
assert clean_after is True, f"unexpected cleanAfter: {clean_after!r}"
assert "removemake" not in data, "removemake should stay default"
assert "version" not in data and "buildDir" not in data, "avoid host/version-specific keys"
' "$ROOT/yay/config.json" || fail 'yay 配置 JSON 语法与极简约束' 'yay/config.json'
  pass 'yay 配置 JSON 语法与极简约束：yay/config.json'
else
  skip 'yay 配置 JSON 语法与极简约束' '缺少命令：python3'
fi
