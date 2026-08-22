# Guía rápida de Neovim

El `Leader` es la **barra espaciadora**. Si mantienes pulsada una tecla como `space`, `g` o `z`, Neovim muestra sugerencias con Which-Key.

## Lo que usarás casi siempre

| Acción | Atajo |
|---|---|
| Guardar | `Ctrl+s` |
| Cerrar Neovim | `Ctrl+q` |
| Buscar archivo | `Ctrl+p` o `Space ff` |
| Buscar texto en el proyecto | `Space /` |
| Explorador de archivos | `Space e` |
| Archivos recientes | `Space fr` |
| Paleta de comandos | `Space fc` |
| Formatear archivo | `Space F` |
| Git visual | `Space gg` |
| Lista de problemas | `Space xx` |
| Agente OpenCode lateral | `Space aa` |
| Agente Codex lateral | `Space ac` |
| Agente Gemini lateral | `Space ag` |
| Terminal lateral normal | `Ctrl+\` |
| Guía rápida | `Space hh` |

## Código y LSP

| Acción | Atajo |
|---|---|
| Ir a definición | `gd` |
| Referencias | `gr` |
| Documentación flotante | `K` |
| Renombrar variable/símbolo | `Space rn` |
| Acciones rápidas / Quick Fix | `Space ca` |
| Diagnóstico del error actual | `Space d` |
| Error siguiente / anterior | `]d` / `[d` |

## Ventanas, buffers y edición

| Acción | Atajo |
|---|---|
| Moverse entre ventanas | `Ctrl+h/j/k/l` |
| Buffer siguiente / anterior | `]b` / `[b` |
| Cerrar buffer | `Space bd` |
| Cerrar otros buffers | `Space bo` |
| Comentar líneas | `gcc` (línea) o `gc` + movimiento |
| Seleccionar con Treesitter | `Ctrl+Space` |
| Salir del modo insertar | `Esc` o `j k` rápido |

## Instalar servidores de lenguaje

Ejecuta `:Mason` dentro de Neovim. Escribe el nombre del servidor (por ejemplo `rust_analyzer`, `gopls`, `clangd`) y pulsa `i` para instalarlo. Después reinicia Neovim.

Si usas un proyecto nuevo con TypeScript/Python/etc., abre un archivo del proyecto y comprueba el LSP con `:LspInfo`.

## Agentes IA

El agente se abre a la derecha en un terminal persistente: puedes ocultarlo y volver a mostrarlo sin perder la conversación.

- `Espacio aa`: OpenCode (recomendado aquí)
- `Espacio ac`: Codex CLI
- `Espacio ag`: Gemini CLI

Para salir del terminal hacia el código usa `Esc Esc`; para moverte entre ventanas usa `Ctrl+w` seguido de `h`, `j`, `k` o `l`.
