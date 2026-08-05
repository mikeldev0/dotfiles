# opencodex (proxy local de Codex)

`opencodex` es el proxy que Codex usa en `http://127.0.0.1:10100/v1` para rutear
modelos (OpenAI real, OpenCode Zen/Go, etc.). Estado en esta máquina:

- Instalación global (npm): `@bitkyc08/opencodex`
- Config en `~/.opencodex/config.json` (**privada**: contiene `apiKey`s y el
  `admin-api-token`; no se versiona)
- `config.json.example` es la plantilla sin claves de este repo: cópiala a
  `~/.opencodex/config.json` y rellena las `apiKey` (`sk-REPLACE_ME`)
- En `codex/opencodex.config.toml` está el fallback de configuración raíz que
  apunta Codex al proxy
- El catálogo de modelos generado (`~/.codex/opencodex-catalog.json`) y los
  logs/estado (`usage.jsonl`, `service.log`, `responses-state.json`) no se versionan
- `opencodex-proxy.service` es el unit de systemd (user) que mantiene el proxy
  vivo: se renderiza con `{{HOME}}` y se instala en
  `~/.config/systemd/user/opencodex-proxy.service`

Instalación típica:

```bash
npm install -g @bitkyc08/opencodex
cp ~/.dotfiles/opencodex/config.json.example ~/.opencodex/config.json
# editar apiKeys y arrancar el servicio (codexAutoStart: true lo mantiene vivo)
systemctl --user daemon-reload
systemctl --user enable --now opencodex-proxy
```
