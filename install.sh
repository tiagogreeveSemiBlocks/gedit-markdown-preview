#!/usr/bin/env bash
# Install the Markdown Preview plugin for gedit.
# Usage: ./install.sh [--system]
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_PKG="markdown_preview"
PLUGIN_FILE="markdown-preview.plugin"

fail() { echo "ERROR: $*" >&2; exit 1; }

command -v python3 >/dev/null || fail "python3 is required"

PYTHON=""
for cand in python3 /usr/bin/python3; do
  if "$cand" -c "import gi" 2>/dev/null; then
    PYTHON="$cand"
    break
  fi
done

if [[ -z "$PYTHON" ]]; then
  echo "WARNING: no Python on PATH has PyGObject (python3-gi)."
  echo "gedit's own Python may still provide it, so installing anyway."
else
  "$PYTHON" -c "import markdown" 2>/dev/null \
    || echo "NOTE: python3-markdown not found; the fallback renderer will be used."
  "$PYTHON" -c "import docutils" 2>/dev/null \
    || echo "NOTE: python3-docutils not found; reStructuredText previews need it (sudo apt install python3-docutils)."
  "$PYTHON" -c "import matplotlib" 2>/dev/null \
    || echo "NOTE: python3-matplotlib not found; rst math will render via bundled MathJax instead of crisp SVG (sudo apt install python3-matplotlib)."
fi

if [[ "${1:-}" == "--system" ]]; then
  PLUGIN_DIR="/usr/local/share/gedit/plugins"
  [[ -w "$PLUGIN_DIR" || -w "$(dirname "$PLUGIN_DIR")" ]] \
    || fail "no write access to $PLUGIN_DIR (try sudo)"
else
  if flatpak info org.gnome.gedit >/dev/null 2>&1; then
    PLUGIN_DIR="$HOME/.var/app/org.gnome.gedit/data/gedit/plugins"
  else
    PLUGIN_DIR="$HOME/.local/share/gedit/plugins"
  fi
fi

mkdir -p "$PLUGIN_DIR"
rm -rf "$PLUGIN_DIR/$PLUGIN_PKG"
cp -r "$REPO_DIR/$PLUGIN_PKG" "$PLUGIN_DIR/$PLUGIN_PKG"
cp "$REPO_DIR/$PLUGIN_FILE" "$PLUGIN_DIR/$PLUGIN_FILE"

CONFIG_DIR="$HOME/.config/gedit/markdown-preview"
if flatpak info org.gnome.gedit >/dev/null 2>&1; then
  CONFIG_DIR="$HOME/.var/app/org.gnome.gedit/config/gedit/markdown-preview"
fi

if [[ -f "$CONFIG_DIR/config.json" ]]; then
  python3 - "$CONFIG_DIR/config.json" <<'PYEOF'
import json, sys

DEFAULTS = {
    "renderer": "auto",
    "render_mode": "auto",
    "markdown_extensions": ["extra", "sane_lists", "toc", "codehilite"],
    "theme": "auto",
    "refresh_ms": 250,
    "sync_scroll": True,
    "open_mode": "panel",
    "panel_side": "bottom",
    "allow_file_access": True,
    "clear_on_non_markdown": True,
    "sphinx_mode": "auto",
    "sphinx_build_cmd": "",
}

path = sys.argv[1]
try:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        data = {}
except Exception:
    data = {}

missing = [key for key in DEFAULTS if key not in data]
data.update({key: value for key, value in DEFAULTS.items() if key not in data})
with open(path, "w", encoding="utf-8") as fh:
    json.dump(data, fh, indent=2)
    fh.write("\n")
if missing:
    print("Added missing config keys: " + ", ".join(missing))
PYEOF
else
  mkdir -p "$CONFIG_DIR"
  cat > "$CONFIG_DIR/config.json" <<'EOF'
{
  "renderer": "auto",
  "render_mode": "auto",
  "markdown_extensions": ["extra", "sane_lists", "toc", "codehilite"],
  "theme": "auto",
  "refresh_ms": 250,
  "sync_scroll": true,
  "open_mode": "panel",
  "panel_side": "bottom",
  "allow_file_access": true,
  "clear_on_non_markdown": true,
  "sphinx_mode": "auto",
  "sphinx_build_cmd": ""
}
EOF
  echo "Created config: $CONFIG_DIR/config.json"
fi

echo "Installed to: $PLUGIN_DIR"
echo
echo "Next steps:"
echo "  1. Restart gedit"
echo "  2. Preferences -> Plugins -> enable 'Markdown Preview'"
echo "  3. Open a .md file and press Ctrl+Alt+M (preview), Ctrl+Alt+P (settings)"
