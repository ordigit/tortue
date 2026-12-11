#!/usr/bin/env bash
# Installe Tortue pour l'utilisateur courant : lanceur dans ~/.local/bin, icône et entrée de menu.
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

mkdir -p "$BIN" "$APPS" "$ICONS"
ln -sf "$DIR/bin/tortue" "$BIN/tortue"
cp "$DIR/data/tortue.svg" "$ICONS/tortue.svg"
cat > "$APPS/tortue.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Tortue
GenericName=Terminal
Comment=Terminal avec boîte de saisie style IDE
Exec=$BIN/tortue
Icon=tortue
Terminal=false
Categories=System;TerminalEmulator;
Keywords=terminal;shell;console;command;prompt;
StartupNotify=true
StartupWMClass=tortue
Actions=new-window;

[Desktop Action new-window]
Name=Nouvelle fenêtre
Exec=$BIN/tortue
EOF
gtk-update-icon-cache -q -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
update-desktop-database -q "$APPS" 2>/dev/null || true
echo "Tortue installé : menu Applications → Système → Tortue (ou commande « tortue »)."
