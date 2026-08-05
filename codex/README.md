# Codex config

Config portable de Codex (`~/.codex`). Las rutas absolutas usan el placeholder
`{{HOME}}` y se renderizan al instalar con `scripts/install-configs.sh`.

| Archivo | Qué es |
|---|---|
| `config.toml` | Config principal: modelo por defecto (a través del proxy opencodex), política de aprobación, sandbox, TUI, plugins, MCP servers y proyectos de confianza |
| `deep.config.toml` / `fast.config.toml` | Perfiles de razonamiento rápido/profundo |
| `model.json` | Catálogo local de modelos (Ollama) |
| `ollama-launch.config.toml` | Proveedor Ollama local |
| `opencodex.config.toml` | Fallback del proxy opencodex (config raíz que apunta `openai_base_url` a `127.0.0.1:10100`) |

Notas:

- `opencodex-catalog.json` se genera automáticamente desde el proxy y no se versiona.
- El `config.toml` versionado no contiene claves. `auth.json`, sesiones, logs y
  caches de `~/.codex` son privados y quedan fuera del repo.
- Los MCP servers usan credenciales de desarrollo local (`postgres:postgres` en
  `127.0.0.1`); en otra máquina se editan tras renderizar.
- El proxy inyecta `openai_base_url` y `model_catalog_json` en `config.toml`;
  la plantilla ya los incluye para que la instalación quede igual.
