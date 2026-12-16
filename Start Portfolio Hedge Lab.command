#!/bin/zsh
set -eu
cd -- "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if curl --max-time 2 -fsS http://127.0.0.1:8050/ | /usr/bin/grep -q '<title>Portfolio Hedge Lab</title>'; then
  open http://127.0.0.1:8050/
  exit 0
fi
uv sync --inexact
exec uv run --no-sync python app.py --open
