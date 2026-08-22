# Dotfiles Repository

Configuración y scripts para dejar un entorno Linux (Fedora, Ubuntu, Mint,
macOS) listo para productividad, incluyendo la pila de IA (Codex, OpenCode y el
proxy opencodex).

## Estructura

```
.dotfiles/
├── README.md                  # Este archivo
├── CHEATSHEET.txt             # Ayuda rápida de aliases (ayuda / tips)
├── install.sh                 # Paquetes + symlinks base (zsh, git)
├── universal_install.sh       # Instalador multi-distro
├── scripts/
│   └── install-configs.sh     # Aplica configs de Codex/OpenCode/opencodex
├── zsh/                       # Zsh: .zshrc, aliases, funciones, p10k
├── git/                       # .gitconfig global
├── codex/                     # Config de Codex (~/.codex), plantilla {{HOME}}
├── opencode/                  # Config de OpenCode (~/.config/opencode)
├── opencodex/                 # Plantilla del proxy local (sin claves) + unit systemd
├── codex-desktop/             # Flags de Codex Desktop (Electron)
├── environment.d/             # Variables de entorno (NVIDIA offload)
├── btop/ htop/                # Monitores de sistema
├── gh/                        # Config de GitHub CLI (sin tokens)
├── vscode/ cursor/            # Settings de editores
├── nvim/                       # Configuración de Neovim (NvChad) + agentes IA
└── scripts/install-configs.sh # Aplica y enlaza todo lo anterior
```

## Uso

1. Clona y ejecuta los scripts:

   ```bash
   git clone https://github.com/mikeldev0/dotfiles.git ~/.dotfiles
   cd ~/.dotfiles
   ./universal_install.sh   # o install.sh según distro
   ./scripts/install-configs.sh
   ```

2. `install-configs.sh` renderiza los `{{HOME}}` de `codex/`, enlaza la config
   de OpenCode/Codex Desktop/entorno y copia la plantilla del proxy opencodex
   (sin claves) la primera vez.

3. Reinicia la terminal (y Codex/OpenCode si estaban abiertos).

## Neovim

La configuración vive en `nvim/` y se enlaza a `~/.config/nvim`:

```bash
ln -sfn "$HOME/.dotfiles/nvim" "$HOME/.config/nvim"
```

Al abrir Neovim por primera vez, `lazy.nvim` instalará los plugins. Los
servidores de lenguaje pueden gestionarse con `:Mason`; la guía completa está en
`nvim/CHEATSHEET.md` y dentro del editor con `<Space>hh`.

Los agentes IA se abren en un terminal lateral persistente:

```text
<Space>aa  # OpenCode
<Space>ac  # Codex
<Space>ag  # Gemini
```

## Privacidad

Este repo es público: **no se versionan secretos**. Tokens de GitHub, `apiKey`s
del proxy, `auth.json` de Codex y `hosts.yml` de gh quedan fuera. Las variables
locales (tokens, URLs de BD) se definen en `~/.config/environment.d` o en
archivos no versionados.

### Contribuciones

Pull requests bienvenidas para mejorar aliases, scripts o añadir herramientas.
