#!/usr/bin/env bash
# Linux Mint — Terminal bootstrap script
# Author: Mikel
# Purpose: Idempotent, minimal‑noise development environment provisioner.

set -Eeuo pipefail
IFS=$'\n\t'

DOTFILES_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)

trap 'echo -e "\033[0;31m❌ Error en línea $LINENO. Consulta el registro.\033[0m" >&2' ERR

log() { printf "\033[0;32m%s\033[0m\n" "$*"; }

log "🔧 Iniciando setup en Linux Mint…"

export DEBIAN_FRONTEND=noninteractive

log "📦 Actualizando sistema…"
sudo apt update -y -qq > /dev/null 2>/dev/null # Redirigir stderr
sudo apt upgrade -y -qq > /dev/null 2>/dev/null # Redirigir stderr

log "📥 Instalando paquetes base…"
PKGS=(
  zsh curl git fzf fd-find bat ripgrep htop ncdu docker.io docker-compose
  tig python3-pip neofetch unzip lsd tree jq rename net-tools nmap
  xclip wl-clipboard zoxide
  polybar rofi kitty plank flameshot papirus-icon-theme playerctl diodon dconf-cli
  fonts-ubuntu mint-cursor-themes mint-backgrounds-wallpapers python3-gi gir1.2-gtk-3.0
  bluez blueman rfkill pulseaudio-utils pavucontrol network-manager-gnome
  gnome-calendar baobab dbus-bin x11-xserver-utils fontconfig btop gh
)

sudo apt install -y --no-install-recommends "${PKGS[@]}"

# La configuración de Zsh instala Zinit y sus plugins al abrir la primera sesión.
#─── Docker ───────────────────────────────────────────────────────────────

log "🐳 Configurando Docker…"
sudo systemctl enable --now docker >/dev/null 2>&1
sudo usermod -aG docker "$USER" || true

#─── NVM ───────────────────────────────────────────────────────────────────

if [[ ! -d "$HOME/.nvm" ]]; then
  log "📦 Instalando NVM…"
  curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.7/install.sh | bash >/dev/null 2>&1
fi

#─── Pyenv ────────────────────────────────────────────────────────────────

if [[ ! -d "$HOME/.pyenv" ]]; then
  log "🐍 Instalando Pyenv…"
  # Instalar dependencias para construir Python
  sudo apt install -y -qq build-essential libssl-dev zlib1g-dev libbz2-dev \
  libreadline-dev libsqlite3-dev wget curl llvm libncurses5-dev libncursesw5-dev \
  xz-utils tk-dev libffi-dev liblzma-dev python3-openssl git > /dev/null
  curl https://pyenv.run | bash >/dev/null 2>&1
fi

#─── Nerd Font ────────────────────────────────────────────────────────────

link_config() {
  local source=$1 destination=$2 backup
  if [[ -L "$destination" && $(readlink -- "$destination") == "$source" ]]; then
    return
  fi
  if [[ -e "$destination" || -L "$destination" ]]; then
    backup=$(mktemp -d "${destination}.backup.XXXXXXXX")
    mv -- "$destination" "$backup/"
    log "Copia previa guardada en $backup"
  fi
  ln -sT -- "$source" "$destination"
}

work_dir=$(mktemp -d)
trap 'find "$work_dir" -depth -delete' EXIT
FONT_DIR="$HOME/.local/share/fonts"
if [[ ! -f "$FONT_DIR/HackNerdFont-Regular.ttf" ]]; then
  log "🔤 Instalando Hack Nerd Font…"
  mkdir -p "$FONT_DIR"
  curl -fL --retry 3 -o "$work_dir/Hack.zip" \
    https://github.com/ryanoasis/nerd-fonts/releases/latest/download/Hack.zip
  unzip -qo "$work_dir/Hack.zip" -d "$FONT_DIR"
  fc-cache -f
fi

# Mint 22 distribuye Neovim 0.9. NvChad y los plugins requieren una versión moderna.
if ! PATH="$HOME/.local/bin:$PATH" nvim --headless -u NONE \
     '+if !has("nvim-0.11") | cquit | endif' +qa >/dev/null 2>&1; then
  log "📥 Instalando Neovim 0.12.2…"
  case "$(uname -m)" in
    x86_64) arch=x86_64; digest=31cf85945cb600d96cdf69f88bc68bec814acbff50863c5546adef3a1bcef260 ;;
    aarch64) arch=arm64; digest=f697d4e4582b6e4b5c3c26e76e06ce26efa08ba1768e03fd2733fcc422bb0490 ;;
    *) printf 'Instala Neovim 0.11 o superior para esta arquitectura.\n' >&2; exit 1 ;;
  esac
  archive="$work_dir/nvim-linux-$arch.tar.gz"
  curl -fL --retry 3 -o "$archive" \
    "https://github.com/neovim/neovim/releases/download/v0.12.2/nvim-linux-$arch.tar.gz"
  printf '%s  %s\n' "$digest" "$archive" | sha256sum -c
  nvim_dir="$HOME/.local/opt/nvim-0.12.2"
  mkdir -p "$nvim_dir" "$HOME/.local/bin"
  tar -xzf "$archive" --strip-components=1 -C "$nvim_dir"
  link_config "$nvim_dir/bin/nvim" "$HOME/.local/bin/nvim"
fi

#─── Shell predeterminada ─────────────────────────────────────────────────

ZSH_PATH=$(command -v zsh)
if ! grep -qxF "$ZSH_PATH" /etc/shells; then
  echo "$ZSH_PATH" | sudo tee -a /etc/shells >/dev/null
fi
[[ "$(getent passwd "$USER" | cut -d: -f7)" == "$ZSH_PATH" ]] || chsh -s "$ZSH_PATH"

#─── Dotfiles y escritorio ─────────────────────────────────────────────


mkdir -p "$HOME/.config"
link_config "$DOTFILES_DIR/zsh/.zshrc" "$HOME/.zshrc"
link_config "$DOTFILES_DIR/zsh/.p10k.zsh" "$HOME/.p10k.zsh"
link_config "$DOTFILES_DIR/git/.gitconfig" "$HOME/.gitconfig"
link_config "$DOTFILES_DIR/nvim" "$HOME/.config/nvim"
"$DOTFILES_DIR/scripts/install-desktop.sh"

log "✅ Setup completado. Reinicia la sesión para aplicar el escritorio y Zsh."
