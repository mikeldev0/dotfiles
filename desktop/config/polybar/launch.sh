#!/usr/bin/env bash
# Reinicia Polybar en el monitor principal, esperando a que X/monitores estén listos.
set -u

CONFIG="$HOME/.config/polybar/config.ini"
LOG_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/polybar"
LOCK="$LOG_DIR/launch.lock"
mkdir -p "$LOG_DIR"

# Evita lanzamientos simultáneos (login + desbloqueo a la vez).
exec 9>"$LOCK"
flock -w 30 9 || exit 0

# Espera a que haya un monitor primario disponible (hasta ~30 s).
for _ in $(seq 1 60); do
	MONITOR="${MONITOR:-$(xrandr --query 2>/dev/null | awk '/ primary /{print $1; exit}')}"
	[ -n "${MONITOR:-}" ] && break
	sleep 0.5
done
MONITOR="${MONITOR:-$(xrandr --query 2>/dev/null | awk '$2 == "connected" {print $1; exit}')}"
export MONITOR

killall -q polybar 2>/dev/null || true
for _ in $(seq 1 25); do
	pgrep -u "$(id -u)" -x polybar >/dev/null || break
	sleep 0.2
done

# Arranca y comprueba que sigue vivo; reintenta si muere al iniciar.
for attempt in 1 2 3 4 5; do
	polybar -q -r main -c "$CONFIG" 9>&- >"$LOG_DIR/polybar.log" 2>&1 &
	sleep 2
	pgrep -u "$(id -u)" -x polybar >/dev/null && exit 0
	sleep 2
done
