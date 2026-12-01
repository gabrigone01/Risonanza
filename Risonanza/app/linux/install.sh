#!/bin/sh
# Installa Risonanza per l'utente corrente: ~/.local/opt/risonanza + voce nel menu delle applicazioni.
# Requisiti: QLC+ 4 (es. sudo apt install qlcplus) e PortAudio (es. sudo apt install libportaudio2).
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/opt/risonanza"
mkdir -p "$DEST" "$HOME/.local/share/applications"
cp -R "$SRC"/. "$DEST"/
sed "s|@DIR@|$DEST|g" "$SRC/risonanza.desktop" > "$HOME/.local/share/applications/risonanza.desktop"
chmod +x "$DEST/Risonanza"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" || true
echo "Risonanza installato in $DEST (lo trovi nel menu delle applicazioni)."
command -v qlcplus >/dev/null 2>&1 || echo "Attenzione: QLC+ non trovato. Installalo (es. sudo apt install qlcplus) o da www.qlcplus.org."
