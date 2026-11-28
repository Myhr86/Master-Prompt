#!/bin/bash
# Dobbeltklikk (Mac) eller kjør (Linux) for å starte CAD-verkstedet i nettleseren.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v uv >/dev/null; then
  echo "uv er ikke installert. Installer det fra https://docs.astral.sh/uv/getting-started/installation/"
  read -r -p "Trykk Enter for å lukke." _
  exit 1
fi
echo "Starter CAD-verkstedet. Første gang tar det litt tid (laster ned CadQuery)."
uv run ui/server.py
