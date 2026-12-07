#!/usr/bin/env bash
# Instala CodexBar para Linux (github.com/steipete/CodexBar): icono en la bandeja de Polybar con
# los límites de Claude, Codex, Gemini, OpenCode y más, Quick View y ventana de uso y gasto.
# Sigue los pasos oficiales de Integrations/Linux/README.md (Ubuntu 24.04 / Linux Mint 22).
# Uso:  bash ~/.config/polybar/scripts/instalar-codexbar.sh
set -eu

echo "==> Paquetes necesarios (Qt 6, curl, python3). Pedirá tu contraseña de sudo."
sudo apt update
sudo apt install -y curl python3 qml6-module-qtquick qml6-module-qtquick-controls \
  qml6-module-qtquick-layouts qml6-module-qtquick-templates qml6-module-qtquick-window \
  qml6-module-qtqml-workerscript libqt6widgets6t64 libqt6svg6

echo "==> Descargando la última versión de CodexBar y comprobando sus sumas SHA-256"
(
set -eu
arch=$(uname -m)
case "$arch" in x86_64|aarch64) ;; *) echo "Arquitectura no soportada: $arch" >&2; exit 1 ;; esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
api=https://api.github.com/repos/steipete/CodexBar/releases/latest
curl -fsSL "$api" -o release.json
version=$(python3 -c 'import json; print(json.load(open("release.json"))["tag_name"])')
echo "    versión $version"
base="https://github.com/steipete/CodexBar/releases/download/$version"
cli="CodexBarCLI-$version-linux-$arch.tar.gz"
desktop="CodexBarDesktop-$version-linux-$arch.tar.gz"
for archive in "$cli" "$desktop"; do
  curl -fSL "$base/$archive" -o "$archive"
  curl -fSL "$base/$archive.sha256" -o "$archive.sha256"
  sha256sum -c "$archive.sha256"
done
cli_dir="$HOME/.local/lib/codexbar-cli"
mkdir -p "$cli_dir" "$HOME/.local/bin"
tar -xzf "$cli" -C "$cli_dir"
ln -sfn "$cli_dir/codexbar" "$HOME/.local/bin/codexbar"
"$HOME/.local/bin/codexbar" --version
tar -xzf "$desktop"
cd "${desktop%.tar.gz}"
python3 Integrations/Linux/install.py --cli "$HOME/.local/bin/codexbar"
)

echo "==> Activando tus proveedores"
for p in claude codex gemini opencode; do
  "$HOME/.local/bin/codexbar" config enable --provider "$p" >/dev/null 2>&1 || echo "    (no se pudo activar $p; hazlo en Ajustes)"
done

echo "==> Abriendo CodexBar"
nohup "$HOME/.local/bin/codexbar-linux" >/dev/null 2>&1 &
echo
echo "Listo. Su icono aparece en la bandeja de tu Polybar y arranca solo al iniciar sesión."
echo "Ajustes: ~/.local/bin/codexbar-linux --settings"
echo "Prueba en terminal: codexbar --provider all"
