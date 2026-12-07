#!/usr/bin/env bash
# GPU NVIDIA: uso, VRAM y temperatura (rojo si > 80 °C).
command -v nvidia-smi >/dev/null 2>&1 || exit 0
IFS=',' read -r util mem temp < <(nvidia-smi --query-gpu=utilization.gpu,memory.used,temperature.gpu --format=csv,noheader,nounits 2>/dev/null)
[ -z "${util:-}" ] && exit 0
util=${util// /}; mem=${mem// /}; temp=${temp// /}
col='#8FD694'; [ "$temp" -ge 70 ] && col='#F2CC60'; [ "$temp" -ge 80 ] && col='#F38BA8'
printf '%%{F#8FD694}GPU%%{F-}  %s%%  %%{F#7C8794}%s.%s G%%{F-}  %%{F%s}%s°%%{F-}' \
  "$util" "$((mem/1024))" "$(( (mem%1024)*10/1024 ))" "$col" "$temp"
