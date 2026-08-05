# OpenCode config

Config global de OpenCode (`~/.config/opencode`), enlazada desde el repo con
`scripts/install-configs.sh`.

| Archivo | Qué es |
|---|---|
| `opencode.json` | MCP servers (postgres, playwright, codegraph), proveedores (ollama/omnirouter, desactivados) y plugin warp |
| `AGENTS.md` | Instrucciones globales para OpenCode (CodeGraph) |
| `package.json` | Dependencia de plugins (`@opencode-ai/plugin`) para regenerar `node_modules` |

Notas:

- La URL de postgres es de desarrollo local; la de Ollama apunta a un host de la
  LAN (`spark-bio.local`): ajústala por máquina.
- Los `node_modules` no se versionan.
- En el repo también hay `~/.opencode/` (instalación global con el binario), que
  no es config: se reinstala con el gestor de paquetes de cada máquina.
