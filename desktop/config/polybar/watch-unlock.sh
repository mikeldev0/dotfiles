#!/usr/bin/env bash
# Relanza polybar al desbloquear la pantalla o cuando cambian los monitores.
LAUNCH="$HOME/.config/polybar/launch.sh"
dbus-monitor --session "type='signal',interface='org.cinnamon.ScreenSaver',member='ActiveChanged'" 2>/dev/null |
while read -r line; do
	if [[ "$line" == *"boolean false"* ]]; then
		sleep 2
		"$LAUNCH" &
	fi
done
