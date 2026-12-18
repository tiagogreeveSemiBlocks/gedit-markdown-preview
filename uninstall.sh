#!/usr/bin/env bash
# Uninstall the Markdown Preview plugin.
# Usage: ./uninstall.sh [--system]
set -euo pipefail

PLUGIN_PKG="markdown_preview"
PLUGIN_FILE="markdown-preview.plugin"

if [[ "${1:-}" == "--system" ]]; then
  PLUGIN_DIR="/usr/local/share/gedit/plugins"
else
  if flatpak info org.gnome.gedit >/dev/null 2>&1; then
    PLUGIN_DIR="$HOME/.var/app/org.gnome.gedit/data/gedit/plugins"
  else
    PLUGIN_DIR="$HOME/.local/share/gedit/plugins"
  fi
fi

rm -rf "$PLUGIN_DIR/$PLUGIN_PKG" "$PLUGIN_DIR/$PLUGIN_FILE"
echo "Removed plugin from: $PLUGIN_DIR"

CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/gedit/markdown-preview"
if [[ -d "$CACHE_DIR" ]]; then
  rm -rf "$CACHE_DIR"
  echo "Removed cache: $CACHE_DIR"
fi
