#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../lib/base-test.sh"

require_command python3
python3 "$ROOT/test/lib/repo-binding-test.py" "$ROOT"
