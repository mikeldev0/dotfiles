#!/usr/bin/env bash
# Reloj en español: icono + día + fecha + hora.
fecha=$(LC_TIME=es_ES.UTF-8 date '+%a %d %b')
hora=$(date '+%H:%M')
printf '%%{F#7C8794}%s%%{F-}   %%{F#D7DEE8}%s%%{F-}' "$fecha" "$hora"
