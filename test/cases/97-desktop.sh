#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../lib/base-test.sh"
require_command python3
require_command xdg-mime
python3 "$ROOT/test/lib/desktop-test.py" "$ROOT"
if command -v noctalia >/dev/null 2>&1; then
  noctalia plugins lint "$ROOT/noctalia/plugins/mycfg-desktop"
  noctalia config validate "$ROOT/noctalia/config.toml"
  noctalia config validate "$ROOT/noctalia/settings.toml"
  pass 'Noctalia 已装版本的插件 lint 和声明式配置验证'
fi
