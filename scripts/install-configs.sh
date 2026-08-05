#!/usr/bin/env bash
# Aplica desde ~/.dotfiles las configs de Codex, OpenCode, opencodex (proxy),
# Codex Desktop y environment.d. Reemplaza {{HOME}} y crea symlinks. Idempotente.
set -euo pipefail

DOTFILES="${DOTFILES_DIR:-$HOME/.dotfiles}"

render() { sed "s|{{HOME}}|$HOME|g" "$1"; }
info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }

# ── Codex (~/.codex) ──────────────────────────────────────────────
mkdir -p "$HOME/.codex"
if [[ -f "$HOME/.codex/config.toml" && ! -f "$HOME/.codex/config.toml.bak" ]]; then
  cp "$HOME/.codex/config.toml" "$HOME/.codex/config.toml.bak"
  info "Backup previo en ~/.codex/config.toml.bak"
fi
render "$DOTFILES/codex/config.toml" > "$HOME/.codex/config.toml"
cp "$DOTFILES/codex/deep.config.toml" "$HOME/.codex/deep.config.toml"
cp "$DOTFILES/codex/fast.config.toml" "$HOME/.codex/fast.config.toml"
cp "$DOTFILES/codex/model.json" "$HOME/.codex/model.json"
render "$DOTFILES/codex/ollama-launch.config.toml" > "$HOME/.codex/ollama-launch.config.toml"
render "$DOTFILES/codex/opencodex.config.toml" > "$HOME/.codex/opencodex.config.toml"
info "Codex: config.toml renderizada ({{HOME}} -> $HOME)"

# ── OpenCode (~/.config/opencode) ─────────────────────────────────
mkdir -p "$HOME/.config/opencode"
ln -sf "$DOTFILES/opencode/opencode.json" "$HOME/.config/opencode/opencode.json"
ln -sf "$DOTFILES/opencode/AGENTS.md" "$HOME/.config/opencode/AGENTS.md"
ln -sf "$DOTFILES/opencode/package.json" "$HOME/.config/opencode/package.json"
info "OpenCode: config enlazada"

# ── Codex Desktop (~/.config/codex-desktop) ───────────────────────
mkdir -p "$HOME/.config/codex-desktop"
ln -sf "$DOTFILES/codex-desktop/electron-flags.conf" "$HOME/.config/codex-desktop/electron-flags.conf"
ln -sf "$DOTFILES/codex-desktop/linux-features.json" "$HOME/.config/codex-desktop/linux-features.json"
info "Codex Desktop: flags enlazados"

# ── NVIDIA offload env (~/.config/environment.d) ──────────────────
mkdir -p "$HOME/.config/environment.d"
ln -sf "$DOTFILES/environment.d/nvidia.conf" "$HOME/.config/environment.d/nvidia.conf"
info "environment.d/nvidia.conf enlazado"

# ── opencodex proxy (~/.opencodex) ────────────────────────────────
# La plantilla NO lleva claves: solo se copia la primera vez y se editan las apiKey.
if [[ ! -f "$HOME/.opencodex/config.json" ]]; then
  mkdir -p "$HOME/.opencodex"
  cp "$DOTFILES/opencodex/config.json.example" "$HOME/.opencodex/config.json"
  info "Plantilla opencodex copiada: edita las apiKey en ~/.opencodex/config.json"
else
  info "~/.opencodex/config.json ya existe (no se toca: contiene claves privadas)"
fi

info "Listo. Reinicia Codex/OpenCode si estaban abiertos."
