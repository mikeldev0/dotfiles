#!/usr/bin/env bash
# Estado de Bluetooth para Polybar: apagado / encendido / dispositivo conectado (+ batería).
command -v bluetoothctl >/dev/null 2>&1 || exit 0

powered=$(timeout 2 bluetoothctl show 2>/dev/null | awk '/Powered:/{print $2; exit}')
if [ "$powered" != "yes" ]; then
	printf '%%{F#4A5058}󰂲%%{F-}'
	exit 0
fi

mapfile -t macs < <(timeout 2 bluetoothctl devices Connected 2>/dev/null | awk '/^Device/{print $2}')
if [ "${#macs[@]}" -eq 0 ]; then
	printf '%%{F#D7DEE8}󰂯%%{F-}'
	exit 0
fi

info=$(timeout 2 bluetoothctl info "${macs[0]}" 2>/dev/null)
name=$(printf '%s\n' "$info" | sed -n 's/^\s*Alias: //p' | head -n1)
[ -z "$name" ] && name=$(printf '%s\n' "$info" | sed -n 's/^\s*Name: //p' | head -n1)
bat=$(printf '%s\n' "$info" | sed -n 's/.*Battery Percentage: .*(\([0-9]*\)).*/\1/p' | head -n1)
[ "${#name}" -gt 16 ] && name="${name:0:15}…"

out="%{F#8FD694}󰂱%{F-}  ${name}"
[ -n "$bat" ] && out="${out}  %{F#7C8794}󰁹${bat}%{F-}"
[ "${#macs[@]}" -gt 1 ] && out="${out} %{F#7C8794}+$(( ${#macs[@]} - 1 ))%{F-}"
printf '%s' "$out"
