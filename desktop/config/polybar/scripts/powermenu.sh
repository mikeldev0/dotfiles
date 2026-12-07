#!/usr/bin/env bash
# Menú de energía con Rofi.
THEME="$HOME/.config/rofi/powermenu.rasi"
opciones=$'󰌾  Bloquear\n󰍃  Cerrar sesión\n󰜉  Reiniciar\n󰤄  Suspender\n󰐥  Apagar'
sel=$(printf '%s\n' "$opciones" | rofi -dmenu -i -no-custom -p "Energía" -theme "$THEME" 2>/dev/null) || exit 0
case "$sel" in
*Bloquear*) cinnamon-screensaver-command -l ;;
*"Cerrar sesión"*) cinnamon-session-quit --logout --no-prompt ;;
*Reiniciar*) systemctl reboot ;;
*Suspender*) systemctl suspend ;;
*Apagar*) systemctl poweroff ;;
esac
