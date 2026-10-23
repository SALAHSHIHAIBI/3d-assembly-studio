#!/bin/sh
# Assembly Studio command line (macOS / Linux). Run ./asm with no arguments for help.
DIR="$(cd "$(dirname "$0")" && pwd)"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "uv is not installed yet. Run: setup/install-mac.sh"
  exit 1
fi
[ $# -eq 0 ] && set -- --help
exec uv run --quiet --project "$DIR" python "$DIR/pipeline/cli.py" "$@"
