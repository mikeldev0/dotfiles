#!/usr/bin/env bash
# Restaura la personalización de Linux Mint desde este repositorio.
set -Eeuo pipefail

repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
desktop_dir="$repo_dir/desktop"
umask 077
backup_dir=$(mktemp -d "$HOME/.dotfiles-desktop-backup.XXXXXXXX")
trap 'rmdir -- "$backup_dir" 2>/dev/null || true' EXIT

install_file() {
  local source=$1 relative=$2 destination="$HOME/$2"
  local rendered mode home_replacement
  rendered=$(mktemp "$backup_dir/render.XXXXXXXX")
  mode=$(stat -c '%a' "$source")
  if grep -IqF '{{HOME}}' "$source"; then
    home_replacement=${HOME//\\/\\\\}
    home_replacement=${home_replacement//&/\\&}
    home_replacement=${home_replacement//|/\\|}
    sed "s|{{HOME}}|$home_replacement|g" "$source" > "$rendered"
  else
    cp -- "$source" "$rendered"
  fi
  if [[ ! -L "$destination" && -f "$destination" ]] &&
     cmp -s -- "$rendered" "$destination" && [[ $(stat -c '%a' "$destination") == "$mode" ]]; then
    rm -- "$rendered"
    return
  fi
  if [[ -e "$destination" || -L "$destination" ]]; then
    if [[ -d "$destination" && ! -L "$destination" ]]; then
      printf 'Se esperaba un archivo en %s\n' "$destination" >&2
      return 1
    fi
    mkdir -p -- "$(dirname -- "$backup_dir/$relative")"
    cp -a -- "$destination" "$backup_dir/$relative"
  fi
  mkdir -p -- "$(dirname -- "$destination")"
  chmod "$mode" "$rendered"
  mv -fT -- "$rendered" "$destination"
}

while IFS= read -r -d '' source; do
  relative=${source#"$desktop_dir/"}
  case "$relative" in
    config/*) install_file "$source" ".config/${relative#config/}" ;;
    bin/*) install_file "$source" ".local/$relative" ;;
    cinnamon/*) install_file "$source" ".local/share/$relative" ;;
  esac
done < <(find "$desktop_dir/config" "$desktop_dir/bin" "$desktop_dir/cinnamon" -type f -print0)

install_file "$repo_dir/btop/btop.conf" ".config/btop/btop.conf"
install_file "$repo_dir/gh/config.yml" ".config/gh/config.yml"

if command -v dconf >/dev/null && [[ -n ${DBUS_SESSION_BUS_ADDRESS:-} ]]; then
  for profile in cinnamon nemo plank interface; do
    case "$profile" in
      cinnamon) path=/org/cinnamon/ ;;
      nemo) path=/org/nemo/ ;;
      plank) path=/net/launchpad/plank/ ;;
      interface) path=/org/gnome/desktop/interface/ ;;
    esac
    dconf dump "$path" > "$backup_dir/$profile.dconf"
    dconf load "$path" < "$desktop_dir/dconf/$profile.ini"
  done
else
  printf 'Ajustes de dconf pendientes. Ejecuta este script desde tu sesión gráfica.\n' >&2
fi

if [[ -n $(ls -A -- "$backup_dir") ]]; then
  printf 'Copia previa del escritorio guardada en %s\n' "$backup_dir"
fi
