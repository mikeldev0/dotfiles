#!/usr/bin/env bash
# Icono según nivel + porcentaje del altavoz por defecto.
command -v pactl >/dev/null 2>&1 || exit 0
mute=$(pactl get-sink-mute @DEFAULT_SINK@ 2>/dev/null | awk '{print $2}')
vol=$(pactl get-sink-volume @DEFAULT_SINK@ 2>/dev/null | grep -oE '[0-9]+%' | head -n1 | tr -d '%')
[ -z "${vol:-}" ] && exit 0
if [ "$mute" = "yes" ]; then
	printf '%%{F#F38BA8}󰝟 mute%%{F-}'
	exit 0
fi
if   [ "$vol" -ge 60 ]; then i='󰕾'
elif [ "$vol" -ge 25 ]; then i='󰖀'
else i='󰕿'; fi
printf '%%{F#8FD694}%s%%{F-}  %s%%' "$i" "$vol"
