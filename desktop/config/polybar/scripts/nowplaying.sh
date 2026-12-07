#!/usr/bin/env bash
# Tema en reproducción (vacío si no hay nada).
command -v playerctl >/dev/null 2>&1 || exit 0
status=$(playerctl status 2>/dev/null) || exit 0
case "$status" in Playing|Paused) ;; *) exit 0 ;; esac
artist=$(playerctl metadata --format '{{artist}}' 2>/dev/null)
title=$(playerctl metadata --format '{{title}}' 2>/dev/null)
[ -z "${title// /}" ] && exit 0
text="$title"; [ -n "${artist// /}" ] && text="$artist — $title"
col='#1ED760'; [ "$status" = Paused ] && col='#7C8794'
printf '%%{F%s}󰝚%%{F-}  %s' "$col" "${text:0:46}"
