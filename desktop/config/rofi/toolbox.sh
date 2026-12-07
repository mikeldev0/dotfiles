#!/usr/bin/env bash
# Rofi script-mode: menú de herramientas.
declare -A CMD

CMD['Claude Code']='kitty --title Claude zsh -ic claude'
CMD['OpenCode']='kitty --title OpenCode zsh -ic opencode'
CMD['Codex']='kitty --title Codex zsh -ic codex'
CMD['Gemini CLI']='kitty --title Gemini zsh -ic gemini'
CMD['Ollama: modelos']='kitty --title Ollama zsh -ic '\''ollama list; ollama ps; exec zsh'\'''
CMD['btop']='kitty --title btop -e btop'
CMD['GPU (nvidia-smi)']='kitty --title nvidia-smi -e watch -n1 nvidia-smi'
CMD['Docker']='kitty --title Docker -e watch -n2 '\''docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"'\'''
CMD['Lazygit']='kitty --directory ~/Repos --title lazygit zsh -ic lazygit'
CMD['Neovim']='kitty --title nvim -e nvim'
CMD['Fastfetch']='kitty --title fastfetch zsh -ic '\''fastfetch; exec zsh'\'''
CMD['Captura de pantalla']='flameshot gui'
CMD['Mezclador de audio']='pavucontrol'
CMD['Red']='nm-connection-editor'
CMD['Actualizaciones']='mintupdate'
CMD['Archivos']='nemo'
CMD['Recargar barra']="$(printf %q "$HOME/.config/polybar/launch.sh")"
CMD['Editar barra']="kitty --title polybar -e nvim $(printf %q "$HOME/.config/polybar/config.ini")"
CMD['Energía']="$(printf %q "$HOME/.config/polybar/scripts/powermenu.sh")"

ORDER=("Claude Code" "OpenCode" "Codex" "Gemini CLI" "Ollama: modelos" "btop" "GPU (nvidia-smi)" "Docker" "Lazygit" "Neovim" "Fastfetch" "Captura de pantalla" "Mezclador de audio" "Red" "Actualizaciones" "Archivos" "Recargar barra" "Editar barra" "Energía")
declare -A ICON=(["Claude Code"]="utilities-terminal" ["OpenCode"]="utilities-terminal" ["Codex"]="utilities-terminal" ["Gemini CLI"]="utilities-terminal" ["Ollama: modelos"]="applications-science" ["btop"]="utilities-system-monitor" ["GPU (nvidia-smi)"]="nvidia" ["Docker"]="docker" ["Lazygit"]="git" ["Neovim"]="nvim" ["Fastfetch"]="computer" ["Captura de pantalla"]="flameshot" ["Mezclador de audio"]="multimedia-volume-control" ["Red"]="preferences-system-network" ["Actualizaciones"]="mintupdate" ["Archivos"]="system-file-manager" ["Recargar barra"]="view-refresh" ["Editar barra"]="accessories-text-editor" ["Energía"]="system-shutdown")

if [ -z "${1:-}" ]; then
  printf "\0prompt\x1fHerramientas\n"
  for n in "${ORDER[@]}"; do printf "%s\0icon\x1f%s\n" "$n" "${ICON[$n]}"; done
  exit 0
fi
c="${CMD[$1]:-}"
[ -n "$c" ] && setsid -f bash -c "$c" >/dev/null 2>&1
exit 0
