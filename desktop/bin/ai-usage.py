#!/usr/bin/env python3
"""Uso de IA en Polybar: Claude, Codex, Gemini y OpenCode.

  ai-usage.py bar     -> línea para Polybar (tail = true). SIGUSR1 = actualizar ya.
  ai-usage.py popup   -> desplegable con detalles (clic otra vez / Esc / clic fuera = cerrar).
  ai-usage.py print   -> resumen en la terminal (para depurar).

Límites reales:
  · Claude y Codex: los pide ~/.local/bin/polybar-claude-usage (lo lanza este script en segundo
    plano) a sus propias CLIs; Codex además deja sus límites en ~/.codex/sessions.
  · Gemini CLI: no publica su cuota; se estima con las peticiones de hoy frente al límite diario.
  · OpenCode: no tiene límite propio; se muestra lo gastado (coste que guarda OpenCode).
Costes: estimados a precio de API con los tokens de los registros locales.
"""
from __future__ import annotations

import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HOME = Path.home()
CACHE = Path(os.environ.get("XDG_CACHE_HOME", HOME / ".cache")) / "ai-usage"
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "ai-usage" / "config.json"
SUMMARY = CACHE / "summary.json"
SCAN = CACHE / "scan.json"
BAR_PID = CACHE / "bar.pid"
POPUP_PID = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "ai-usage-popup.pid"
LIMITS_TOOL = HOME / ".local/bin/polybar-claude-usage"
LIMITS_CACHE = HOME / ".cache/polybar-claude-usage"

H5, D1, D7, D30 = 5 * 3600, 86400, 7 * 86400, 30 * 86400

DEFAULT_CONFIG = {
    "_nota": "Precio de la suscripción al mes (0 = no mostrar comparación) y límites estimados.",
    "suscripcion_mensual": {"claude": 0, "codex": 20, "gemini": 0, "opencode": 0},
    "moneda_suscripcion": "$",
    "gemini_peticiones_dia": 1000,
    "servicios": ["claude", "codex", "gemini", "opencode"],
}

COLORS = {
    "claude": "#E76624", "codex": "#338CED", "gemini": "#D28E05", "opencode": "#00A888",
    "ok": "#8FD694", "warn": "#F2CC60", "crit": "#F38BA8", "dim": "#7C8794", "fg": "#D7DEE8",
}
NAMES = {"claude": "Claude", "codex": "Codex", "gemini": "Gemini", "opencode": "OpenCode"}
LETTER = {"claude": "C", "codex": "X", "gemini": "G", "opencode": "O"}

# ── Precios API (USD por millón de tokens): entrada, salida, escritura caché, lectura caché ──
PRICES = [
    (r"opus-4-[01]|opus-3|claude-3-opus", (15, 75, 18.75, 1.5)),
    (r"opus|fable|mythos", (5, 25, 6.25, 0.5)),
    (r"sonnet", (3, 15, 3.75, 0.3)),
    (r"haiku", (1, 5, 1.25, 0.1)),
    (r"gpt-5.*mini|codex-mini|o4-mini", (0.25, 2, 0, 0.025)),
    (r"gpt-5.*nano", (0.05, 0.4, 0, 0.005)),
    (r"gpt|codex|o3|o1", (1.25, 10, 0, 0.125)),
    (r"gemini.*flash-lite", (0.1, 0.4, 0, 0.025)),
    (r"gemini.*flash", (0.3, 2.5, 0, 0.075)),
    (r"gemini", (1.25, 10, 0, 0.31)),
]


def price(model: str, inp: float, out: float, cw: float, cr: float) -> float:
    m = (model or "").lower()
    for pattern, (pi, po, pw, pr) in PRICES:
        if re.search(pattern, m):
            return (inp * pi + out * po + cw * pw + cr * pr) / 1e6
    return (inp * 3 + out * 15 + cw * 3.75 + cr * 0.3) / 1e6  # desconocido: tarifa media


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        user = json.loads(CONFIG.read_text())
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    except FileNotFoundError:
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False) + "\n")
        except OSError:
            pass
    except (OSError, ValueError):
        pass
    return cfg


def parse_ts(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return v / 1000 if v > 1e12 else float(v)
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# ═══════════════════════ Lectura incremental de registros ═══════════════════════
# Cada evento: [ts, modelo, entrada, salida, escritura_caché, lectura_caché, clave, coste|None]

def _read_new_lines(path: Path, entry: dict) -> list[str]:
    size = path.stat().st_size
    off = entry.get("off", 0)
    if size < off:  # archivo reescrito
        off, entry["ev"] = 0, []
    if size == off:
        return []
    with open(path, "rb") as f:
        f.seek(off)
        chunk = f.read()
    end = chunk.rfind(b"\n")
    if end < 0:
        return []
    entry["off"] = off + end + 1
    return chunk[: end + 1].decode("utf-8", "replace").splitlines()


def claude_dirs() -> list[Path]:
    dirs = [HOME / ".claude/projects", HOME / ".config/claude/projects"]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        dirs += [Path(p) / "projects" for p in os.environ["CLAUDE_CONFIG_DIR"].split(",")]
    return [d for d in dirs if d.is_dir()]


def scan_claude(line: str):
    if '"usage"' not in line:
        return None
    try:
        d = json.loads(line)
    except ValueError:
        return None
    msg = d.get("message") if isinstance(d.get("message"), dict) else None
    if not msg or not isinstance(msg.get("usage"), dict):
        return None
    u = msg["usage"]
    ts = parse_ts(d.get("timestamp"))
    if ts is None:
        return None
    key = f"{msg.get('id')}:{d.get('requestId')}"
    return [ts, msg.get("model", ""), u.get("input_tokens", 0) or 0, u.get("output_tokens", 0) or 0,
            u.get("cache_creation_input_tokens", 0) or 0, u.get("cache_read_input_tokens", 0) or 0, key,
            d.get("costUSD")]


def scan_codex(line: str, state: dict):
    if '"token_usage_record"' in line:
        try:
            d = json.loads(line)
        except ValueError:
            return None
        p = d.get("payload") or {}
        u = p.get("usage") or {}
        ts = parse_ts(d.get("timestamp"))
        if ts is None:
            return None
        cached = u.get("cached_input_tokens", 0) or 0
        return [ts, p.get("model", ""), max((u.get("input_tokens", 0) or 0) - cached, 0),
                u.get("output_tokens", 0) or 0, u.get("cache_write_input_tokens", 0) or 0, cached,
                p.get("response_id") or f"{ts}", None]
    if '"rate_limits"' in line and '"token_count"' in line:
        try:
            d = json.loads(line)
        except ValueError:
            return None
        rl = (d.get("payload") or {}).get("rate_limits")
        ts = parse_ts(d.get("timestamp"))
        if isinstance(rl, dict) and ts and ts > state.get("codex_rl_ts", 0) and rl.get("limit_id", "codex") == "codex":
            state["codex_rl_ts"], state["codex_rl"] = ts, rl
    return None


def scan_gemini_file(path: Path) -> list:
    """Los chats de Gemini se reescriben; se leen enteros y se deduplican por id."""
    msgs: dict[str, dict] = {}
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return []
    docs = []
    if path.suffix == ".json":
        try:
            docs = [json.loads(text)]
        except ValueError:
            return []
    else:
        for line in text.splitlines():
            try:
                docs.append(json.loads(line))
            except ValueError:
                pass

    def collect(obj):
        if isinstance(obj, dict):
            if obj.get("type") in ("gemini", "model", "assistant") and isinstance(obj.get("tokens"), dict):
                msgs[str(obj.get("id") or len(msgs))] = obj
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    collect(v)
        elif isinstance(obj, list):
            for v in obj:
                collect(v)

    for d in docs:
        collect(d)
    ev = []
    for mid, m in msgs.items():
        t = m["tokens"]
        ts = parse_ts(m.get("timestamp"))
        if ts is None:
            continue
        cached = t.get("cached", 0) or 0
        ev.append([ts, m.get("model", "gemini"), max((t.get("input", 0) or 0) - cached, 0),
                   (t.get("output", 0) or 0) + (t.get("thoughts", 0) or 0), 0, cached, mid, None])
    return ev


def opencode_events(since: float) -> list:
    db = HOME / ".local/share/opencode/opencode.db"
    if not db.exists():
        return []
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=3)
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if "message" not in tables:
            return []
        cols = [r[1] for r in con.execute("pragma table_info(message)")]
        dcol = "data" if "data" in cols else None
        if not dcol:
            return []
        tcol = next((c for c in ("time_created", "created_at", "timeCreated") if c in cols), None)
        if tcol:
            mx = con.execute(f"select max({tcol}) from message").fetchone()[0] or 0
            lim = since * 1000 if mx > 1e12 else since
            rows = con.execute(f"select {dcol} from message where {tcol} >= ?", (lim,))
        else:
            rows = con.execute(f"select {dcol} from message where json_extract({dcol},'$.time.created') >= ?",
                               (since * 1000,))
        ev = []
        for (raw,) in rows:
            try:
                d = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if d.get("role") != "assistant":
                continue
            t = d.get("tokens") or {}
            c = t.get("cache") or {}
            ts = parse_ts((d.get("time") or {}).get("created"))
            if ts is None:
                continue
            ev.append([ts, f"{d.get('providerID', '')}/{d.get('modelID', '')}", t.get("input", 0) or 0,
                       (t.get("output", 0) or 0) + (t.get("reasoning", 0) or 0), c.get("write", 0) or 0,
                       c.get("read", 0) or 0, d.get("id", ""), d.get("cost")])
        con.close()
        return ev
    except sqlite3.Error:
        return []


def collect_events() -> dict:
    """Devuelve {servicio: [eventos]} de los últimos 30 días, leyendo solo lo nuevo de cada archivo."""
    now = time.time()
    since = now - D30
    try:
        scan = json.loads(SCAN.read_text())
    except (OSError, ValueError):
        scan = {}
    files = scan.setdefault("files", {})
    state = scan.setdefault("state", {})
    seen = set()

    def walk(root: Path, pattern: str):
        if root.is_dir():
            for p in root.rglob(pattern):
                try:
                    if p.stat().st_mtime >= since:
                        yield p
                except OSError:
                    pass

    sources = [("claude", p) for d in claude_dirs() for p in walk(d, "*.jsonl")]
    sources += [("codex", p) for p in walk(HOME / ".codex/sessions", "*.jsonl")]
    for svc, path in sources:
        key = str(path)
        seen.add(key)
        entry = files.setdefault(key, {"svc": svc, "off": 0, "ev": []})
        try:
            lines = _read_new_lines(path, entry)
        except OSError:
            continue
        for line in lines:
            e = scan_claude(line) if svc == "claude" else scan_codex(line, state)
            if e:
                entry["ev"].append(e)

    for path in walk(HOME / ".gemini/tmp", "*.json*"):
        if "chats" not in path.parts:
            continue
        key = str(path)
        seen.add(key)
        st = path.stat()
        entry = files.get(key)
        if not entry or entry.get("sig") != [st.st_size, st.st_mtime]:
            files[key] = {"svc": "gemini", "sig": [st.st_size, st.st_mtime], "ev": scan_gemini_file(path)}

    for key in list(files):
        if key not in seen:
            del files[key]
            continue
        files[key]["ev"] = [e for e in files[key]["ev"] if e[0] >= since]

    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = SCAN.with_suffix(".tmp")
        tmp.write_text(json.dumps(scan))
        os.replace(tmp, SCAN)
    except OSError:
        pass

    out = {"claude": {}, "codex": {}, "gemini": {}}
    for entry in files.values():
        bucket = out[entry["svc"]]
        for e in entry["ev"]:
            bucket[e[6]] = e  # deduplica (Claude repite mensajes al reanudar sesiones)
    result = {k: list(v.values()) for k, v in out.items()}
    result["opencode"] = opencode_events(since)
    result["_state"] = state
    return result


def daily(events: list, days: int = 30) -> dict:
    """Coste y tokens por día natural (hora local), del más antiguo al de hoy."""
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    start = today.timestamp() - (days - 1) * D1
    cost, tok = [0.0] * days, [0.0] * days
    for ts, model, i, o, cw, cr, _k, c in events:
        if ts < start:
            continue
        idx = min(int((ts - start) // D1), days - 1)
        cost[idx] += c if isinstance(c, (int, float)) and c > 0 else price(model, i, o, cw, cr)
        tok[idx] += i + o + cw + cr
    dates = [datetime.fromtimestamp(start + n * D1 + 3600).strftime("%d/%m") for n in range(days)]
    return {"coste": cost, "tokens": tok, "dias": dates}


def stats(events: list, now: float) -> dict:
    s = {}
    for label, win in (("5h", H5), ("dia", D1), ("7d", D7), ("30d", D30)):
        tok = cost = 0.0
        n = 0
        models: dict[str, float] = {}
        for ts, model, i, o, cw, cr, _k, c in events:
            if ts >= now - win:
                n += 1
                tok += i + o + cw + cr
                cc = c if isinstance(c, (int, float)) and c > 0 else price(model, i, o, cw, cr)
                cost += cc
                models[model] = models.get(model, 0) + cc
        top = sorted(models.items(), key=lambda kv: -kv[1])[:3]
        s[label] = {"tokens": tok, "coste": cost, "peticiones": n, "modelos": top}
    return s


# ═══════════════════════ Límites ═══════════════════════

def limits_state(name: str) -> dict | None:
    try:
        return json.loads((LIMITS_CACHE / name).read_text())
    except (OSError, ValueError):
        return None


CODEXBAR = HOME / ".local/bin/codexbar"
CODEXBAR_CACHE = CACHE / "codexbar.json"
CODEXBAR_EVERY = 60  # segundos entre lecturas de CodexBar
WINDOW_IDS = {300: ("five_hour", "Session"), 10080: ("seven_day", "Weekly"), 1440: ("day", "Hoy")}


def _codexbar_parse(raw: str) -> dict:
    """Convierte la salida JSON de `codexbar` en {servicio: {medidores, plan, actualizado}}."""
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    items = data if isinstance(data, list) else data.get("providers", [data]) if isinstance(data, dict) else []
    out = {}
    for it in items:
        if not isinstance(it, dict) or it.get("error"):
            continue
        svc = str(it.get("provider", "")).lower()
        usage = it.get("usage") or {}
        meters = []
        for slot in ("primary", "secondary", "tertiary"):
            w = usage.get(slot)
            if not isinstance(w, dict) or w.get("usedPercent") is None:
                continue
            mins = int(w.get("windowMinutes") or 0)
            mid, title = WINDOW_IDS.get(mins, (f"window_{mins}" if mins else slot, f"{mins // 60} h" if mins else slot))
            if any(m["id"] == mid for m in meters):
                mid += "_" + slot
            meters.append({"id": mid, "titulo": title, "pct": float(w["usedPercent"]),
                           "reset": parse_ts(w.get("resetsAt"))})
        if meters:
            out[svc] = {"medidores": meters, "plan": (usage.get("identity") or {}).get("loginMethod")
                        or usage.get("loginMethod"), "actualizado": parse_ts(usage.get("updatedAt")) or time.time()}
    return out


CODEXBAR_LINUX = HOME / ".local/bin/codexbar-linux"


def codexbar_snapshot() -> dict:
    """Lee la app de escritorio de CodexBar (ya está sondeando): sin lanzar más consultas."""
    if not CODEXBAR_LINUX.exists():
        return {}
    try:
        p = subprocess.run([str(CODEXBAR_LINUX), "--snapshot", "--with-spending"], capture_output=True,
                           text=True, timeout=20)
        data = json.loads(p.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("schemaVersion") != 1:
        return {}
    upd = parse_ts(data.get("updated")) or time.time()
    spend = {str(r.get("provider", "")).lower(): r for r in data.get("spending") or [] if isinstance(r, dict)}
    out = {}
    for e in data.get("entries") or []:
        if not isinstance(e, dict):
            continue
        svc = str(e.get("provider", "")).lower()
        meters = []
        for w in e.get("windows") or []:
            if not isinstance(w, dict) or not isinstance(w.get("remaining"), (int, float)):
                continue
            mins = int(w.get("minutes") or 0)
            mid, title = WINDOW_IDS.get(mins, (str(w.get("key") or f"window_{mins}"), w.get("label") or f"{mins // 60} h"))
            if w.get("scoped") or any(m["id"] == mid for m in meters):
                mid, title = str(w.get("key") or mid + "_x"), w.get("label") or title
            meters.append({"id": mid, "titulo": title, "pct": 100 - float(w["remaining"]),
                           "reset": parse_ts(w.get("resetsAt") or None), "ritmo": w.get("pace") or ""})
        item = {"medidores": meters, "plan": e.get("plan") or None,
                "actualizado": parse_ts(e.get("updatedAt")) or upd}
        sp = spend.get(svc)
        if sp and not sp.get("error"):
            item["gasto_codexbar"] = {"hoy": sp.get("today"), "30d": sp.get("month")}
        if meters or "gasto_codexbar" in item:
            out[svc] = item
    return out


CODEXBAR_PREFS = {
    "showTray": False,            # ya está en la barra (módulo ai); sin icono duplicado en la bandeja
    "compactQuickView": True,
    "refreshOnOpen": True,
    "quotaDisplay": "used",       # % usado, igual que la barra
    "resetDisplay": "countdown",
    "showCosts": True,
    "showPace": True,
    "warningColors": True,
    "notifications": True,        # aviso del sistema cuando quede poco
    "notifyThreshold": 10,
    "refreshSeconds": 300,
    "followOmarchyTheme": True,   # usa la paleta de tu Polybar (colors.toml de abajo)
    "provider": "custom",         # solo tus 4 IAs: si una falla, las demás siguen actualizándose
    "providerOrder": ["claude", "codex", "gemini", "opencode"],
}
POLYBAR_THEME = """# Paleta de la Polybar para CodexBar (generado por ai-usage.py)
background = "#161A1F"
lighter_background = "#232A33"
foreground = "#D7DEE8"
dark_foreground = "#7C8794"
accent = "#8FD694"
"""
PREFS_MARK = CACHE / "codexbar-prefs-v2"


def link_ai_clis() -> bool:
    """Las CLIs instaladas con nvm/bun no están en el PATH de las apps de escritorio, así que CodexBar
    no las encuentra. Crea enlaces en ~/.local/bin (que sí está en el PATH de la sesión)."""
    import glob
    made = False
    roots = sorted(glob.glob(str(HOME / ".nvm/versions/node/*/bin")), reverse=True) + [
        str(HOME / ".npm-global/bin"), str(HOME / ".bun/bin"), str(HOME / ".opencode/bin"), str(HOME / ".local/share/pnpm")]
    for name in ("claude", "codex", "gemini", "opencode"):
        dest = HOME / ".local/bin" / name
        if dest.exists() or dest.is_symlink():
            continue
        for root in roots:
            src = Path(root) / name
            if src.exists():
                try:
                    dest.symlink_to(src)
                    made = True
                except OSError:
                    pass
                break
    return made


def apply_codexbar_prefs() -> None:
    """Una sola vez: ajusta CodexBar para que encaje con la barra (tema, sin bandeja, % usado)."""
    linked = link_ai_clis()
    if linked and CODEXBAR_LINUX.exists():
        try:
            subprocess.run([str(CODEXBAR_LINUX), "--refresh"], capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if PREFS_MARK.exists() or not CODEXBAR_LINUX.exists():
        return
    state = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state")
    theme = state / "omarchy/current/theme/colors.toml"
    try:
        if not theme.exists():
            theme.parent.mkdir(parents=True, exist_ok=True)
            theme.write_text(POLYBAR_THEME)
        r = subprocess.run([str(CODEXBAR_LINUX), "--configure", json.dumps(CODEXBAR_PREFS)],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            CACHE.mkdir(parents=True, exist_ok=True)
            PREFS_MARK.write_text(r.stdout or "ok")
            subprocess.run([str(CODEXBAR_LINUX), "--refresh"], capture_output=True, timeout=10)
        else:
            sys.stderr.write(f"ai-usage: CodexBar no aceptó los ajustes: {r.stdout}{r.stderr}\n")
    except (OSError, subprocess.TimeoutExpired):
        pass


def codexbar_data(force: bool = False) -> dict:
    """Límites reales vía CodexBar (si está instalado). Se cachea unos minutos."""
    if not CODEXBAR.exists():
        return {}
    try:
        cached = json.loads(CODEXBAR_CACHE.read_text())
        if not force and time.time() - cached.get("t", 0) < CODEXBAR_EVERY:
            return cached.get("d", {})
    except (OSError, ValueError):
        cached = {}
    result = codexbar_snapshot()
    for svc in ([] if result else ("claude", "codex", "gemini", "opencode")):
        try:
            p = subprocess.run([str(CODEXBAR), "--provider", svc, "--format", "json", "--json-only", "--no-color"],
                               capture_output=True, text=True, timeout=60)
            result.update(_codexbar_parse(p.stdout))
        except (OSError, subprocess.TimeoutExpired):
            pass
    if not result and cached.get("d"):
        result = cached["d"]
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        CODEXBAR_CACHE.write_text(json.dumps({"t": time.time(), "d": result}))
    except OSError:
        pass
    return result


def meters_from_tool(state: dict | None) -> tuple[list, float | None, str | None]:
    if not state:
        return [], None, None
    snap = state.get("snapshot") or {}
    err = (state.get("error") or {}).get("message") or (state.get("error") or {}).get("kind")
    meters = [{"id": m["id"], "titulo": m.get("title", m["id"]), "pct": m.get("percent", 0),
               "reset": m.get("resets_at")} for m in snap.get("meters", [])]
    return meters, snap.get("fetched_at"), err


TRANSLATE = {"Session": "5 horas", "Weekly": "Semana"}


def tr(title: str) -> str:
    for en, es in TRANSLATE.items():
        title = title.replace(en, es)
    return title


FORCE = {"now": False}


def build_summary() -> dict:
    now = time.time()
    cfg = load_config()
    ev = collect_events()
    st = ev.pop("_state")
    out = {"generado": now, "version": SUMMARY_VERSION, "servicios": {}}

    # Claude
    meters, fetched, err = meters_from_tool(limits_state("state.json"))
    out["servicios"]["claude"] = {"medidores": meters, "actualizado": fetched, "error": err,
                                  "plan": None, "stats": stats(ev["claude"], now)}
    # Codex: lo más reciente entre la herramienta y los propios registros de Codex
    meters, fetched, err = meters_from_tool(limits_state("codex-state.json"))
    rl, rl_ts = st.get("codex_rl"), st.get("codex_rl_ts")
    plan = rl.get("plan_type") if rl else None
    if rl and (fetched is None or rl_ts > fetched):
        meters = []
        for slot, mid, title in (("primary", "five_hour", "Session"), ("secondary", "seven_day", "Weekly")):
            w = rl.get(slot) or {}
            if "used_percent" in w:
                reset = w.get("resets_at")
                # Si el registro es antiguo y la ventana ya pasó, está a 0 %.
                pct = 0.0 if reset and reset < now else w["used_percent"]
                meters.append({"id": mid, "titulo": title, "pct": pct, "reset": reset if reset and reset > now else None})
        fetched, err = rl_ts, None
    out["servicios"]["codex"] = {"medidores": meters, "actualizado": fetched, "error": err, "plan": plan,
                                 "stats": stats(ev["codex"], now)}
    # Gemini: estimación con las peticiones de hoy
    today0 = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    g = ev["gemini"]
    limit = max(int(cfg.get("gemini_peticiones_dia", 1000)), 1)
    today = sum(1 for e in g if e[0] >= today0)
    out["servicios"]["gemini"] = {
        "medidores": [{"id": "day", "titulo": f"Hoy · {today}/{limit} peticiones (estimado)",
                       "pct": min(100, today * 100 / limit), "reset": today0 + D1}],
        "actualizado": max((e[0] for e in g), default=None), "error": None, "plan": "gratuito",
        "stats": stats(g, now)}
    # OpenCode
    o = ev["opencode"]
    out["servicios"]["opencode"] = {"medidores": [], "actualizado": max((e[0] for e in o), default=None),
                                    "error": None, "plan": None, "stats": stats(o, now)}
    # CodexBar, si está instalado, manda: da los límites reales (incluida la cuota real de Gemini).
    for svc, cb in codexbar_data(force=FORCE["now"]).items():
        if svc in out["servicios"]:
            cur = out["servicios"][svc]
            if cb.get("medidores"):
                cur["medidores"], cur["error"] = cb["medidores"], None
            if cb.get("gasto_codexbar"):
                cur["gasto_codexbar"] = cb["gasto_codexbar"]
            cur["plan"] = cb.get("plan") or cur.get("plan")
            cur["actualizado"] = cb.get("actualizado") or cur.get("actualizado")
            cur["fuente"] = "CodexBar"
    FORCE["now"] = False
    for svc, key in (("claude", "claude"), ("codex", "codex"), ("gemini", "gemini"), ("opencode", "opencode")):
        out["servicios"][svc]["diario"] = daily(ev[key])
    out["config"] = cfg
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = SUMMARY.with_suffix(".tmp")
        tmp.write_text(json.dumps(out))
        os.replace(tmp, SUMMARY)
    except OSError:
        pass
    return out


SUMMARY_VERSION = 2


def read_summary() -> dict:
    try:
        data = json.loads(SUMMARY.read_text())
        if data.get("version") == SUMMARY_VERSION:
            return data
    except (OSError, ValueError):
        pass
    return build_summary()  # falta o es de una versión anterior del script


# ═══════════════════════ Formato ═══════════════════════

def level_color(pct: float) -> str:
    return COLORS["crit"] if pct >= 90 else COLORS["warn"] if pct >= 70 else COLORS["ok"]


def fmt_money(v: float) -> str:
    if v >= 100:
        return f"${v:,.0f}"
    if v >= 10:
        return f"${v:.1f}"
    return f"${v:.2f}"


def fmt_tokens(v: float) -> str:
    if v >= 1e9:
        return f"{v / 1e9:.1f}B"
    if v >= 1e6:
        return f"{v / 1e6:.1f}M"
    if v >= 1e3:
        return f"{v / 1e3:.0f}k"
    return f"{v:.0f}"


def fmt_dur(sec: float) -> str:
    sec = max(int(sec), 0)
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m = r // 60
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m:02d}m"
    return f"{m}m"


BLOCKS = "▁▂▃▄▅▆▇█"


def bar_line(summary: dict) -> str:
    cfg = summary.get("config") or DEFAULT_CONFIG
    parts = []
    for svc in cfg.get("servicios", DEFAULT_CONFIG["servicios"]):
        s = summary["servicios"].get(svc)
        if not s:
            continue
        letter = f"%{{F{COLORS[svc]}}}{LETTER[svc]}%{{F-}}"
        m = next((m for m in s["medidores"] if m["id"] in ("five_hour", "day")), None) \
            or (s["medidores"][0] if s["medidores"] else None)
        if m is not None:
            pct = m["pct"]
            blk = BLOCKS[min(int(pct / 100 * len(BLOCKS)), len(BLOCKS) - 1)]
            parts.append(f"{letter} %{{F{level_color(pct)}}}{blk}{pct:.0f}%{{F-}}")
        elif svc == "opencode":
            c = s["stats"]["5h"]["coste"]
            col = COLORS["fg"] if c > 0 else COLORS["dim"]
            parts.append(f"{letter} %{{F{col}}}{fmt_money(c)}%{{F-}}")
        else:
            parts.append(f"{letter} %{{F{COLORS['dim']}}}–%{{F-}}")
    return "  ".join(parts)


# ═══════════════════════ Modo barra ═══════════════════════

def run_bar() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    # Mostrar algo al instante: el primer escaneo de registros puede tardar un rato.
    try:
        print(bar_line(json.loads(SUMMARY.read_text())), flush=True)
    except Exception:
        print(f"%{{F{COLORS['dim']}}}IA …%{{F-}}", flush=True)
    import threading
    threading.Thread(target=apply_codexbar_prefs, daemon=True).start()
    BAR_PID.write_text(str(os.getpid()))
    child = None
    if LIMITS_TOOL.exists():
        def _die_with_parent():
            try:
                import ctypes
                ctypes.CDLL("libc.so.6").prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
            except Exception:
                pass
        child = subprocess.Popen([sys.executable, str(LIMITS_TOOL)], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, preexec_fn=_die_with_parent)

    wake = {"now": False}

    def on_usr1(*_):
        wake["now"] = True
        FORCE["now"] = True
        if child and child.poll() is None:
            child.send_signal(signal.SIGUSR1)

    def on_term(*_):
        if child and child.poll() is None:
            child.terminate()
        sys.exit(0)

    signal.signal(signal.SIGUSR1, on_usr1)
    signal.signal(signal.SIGTERM, on_term)
    last_line, last_scan = None, 0.0
    summary = None
    me = Path(__file__).resolve()
    my_mtime = me.stat().st_mtime
    while True:
        now = time.time()
        try:
            if me.stat().st_mtime != my_mtime:  # script actualizado: reiniciarse con el código nuevo
                if child and child.poll() is None:
                    child.terminate()
                    child.wait(timeout=5)
                os.execv(sys.executable, [sys.executable, str(me), "bar"])
        except (OSError, subprocess.TimeoutExpired):
            pass
        if summary is None or wake["now"] or now - last_scan >= 60:
            wake["now"] = False
            try:
                summary = build_summary()
            except Exception as exc:  # nunca tumbar la barra
                print(f"%{{F{COLORS['dim']}}}IA ?%{{F-}}", flush=True)
                sys.stderr.write(f"ai-usage: {exc}\n")
                time.sleep(30)
                continue
            last_scan = now
        else:
            # Los límites de Claude/Codex cambian entre escaneos: relee solo esos.
            for svc, f in (("claude", "state.json"), ("codex", "codex-state.json")):
                meters, fetched, err = meters_from_tool(limits_state(f))
                cur = summary["servicios"][svc]
                if fetched and (cur.get("actualizado") is None or fetched > cur["actualizado"]):
                    cur.update(medidores=meters, actualizado=fetched, error=err)
        line = bar_line(summary)
        if line != last_line:
            try:
                print(line, flush=True)
            except BrokenPipeError:
                on_term()
            last_line = line
        for _ in range(10):
            if wake["now"]:
                break
            time.sleep(1)


def print_details() -> None:
    s = build_summary()
    now = time.time()
    for svc, d in s["servicios"].items():
        print(f"\n{NAMES[svc]}" + (f" ({d['plan']})" if d.get("plan") else ""))
        for m in d["medidores"]:
            r = f" · reinicio en {fmt_dur(m['reset'] - now)}" if m.get("reset") else ""
            print(f"  {tr(m['titulo']):<34} {m['pct']:5.1f}%{r}")
        if d.get("error"):
            print(f"  aviso: {d['error']}")
        for k in ("5h", "7d", "30d"):
            st = d["stats"][k]
            print(f"  {k:>3}: {fmt_tokens(st['tokens']):>7} tokens · {fmt_money(st['coste'])} · {st['peticiones']} peticiones")


# ═══════════════════════ Desplegable (GTK) ═══════════════════════

CSS = b"""
window { background: transparent; }
.card { background: rgba(22,26,31,0.97); border: 1px solid #2C333D; border-radius: 14px; padding: 14px 16px; }
label { color: #D7DEE8; font-family: Ubuntu; font-size: 10pt; }
.h1 { font-size: 11pt; font-weight: bold; }
.svc { font-size: 10.5pt; font-weight: bold; }
.dim { color: #7C8794; font-size: 9pt; }
.small { font-size: 9pt; }
.num { font-family: "Hack Nerd Font"; font-size: 9pt; }
.badge { color: #0F1115; background: #8FD694; border-radius: 6px; padding: 0 6px; font-size: 8pt; font-weight: bold; }
.svcbox { background: #1B2027; border-radius: 10px; padding: 10px 12px; }
separator { background: #2C333D; min-height: 1px; margin: 4px 0; }
progressbar trough { background: #2C333D; border-radius: 4px; min-height: 6px; border: none; }
progressbar progress { border-radius: 4px; min-height: 6px; border: none; background: #8FD694; }
progressbar.warn progress { background: #F2CC60; }
progressbar.crit progress { background: #F38BA8; }
.seg button { background: #232A33; border: none; box-shadow: none; color: #7C8794; padding: 1px 8px;
  min-height: 0; border-radius: 0; font-size: 8.5pt; }
.seg button:first-child { border-radius: 7px 0 0 7px; }
.seg button:last-child { border-radius: 0 7px 7px 0; }
.seg button:checked { background: #2C333D; color: #D7DEE8; }
.seg button label { color: #7C8794; }
.seg button:checked label { color: #D7DEE8; font-weight: bold; }
button.link { background: none; border: none; box-shadow: none; color: #74AAFF; padding: 2px 6px; }
button.link label { color: #74AAFF; }
button.link:hover { background: #232A33; border-radius: 8px; }
"""


def run_popup() -> None:
    try:
        pid = int(POPUP_PID.read_text().strip())
        POPUP_PID.unlink(missing_ok=True)
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            cmd = f.read()
        if pid != os.getpid() and b"ai-usage.py" in cmd and b"popup" in cmd:
            os.kill(pid, signal.SIGTERM)
            return
    except (OSError, ValueError):
        pass
    POPUP_PID.write_text(str(os.getpid()))
    apply_codexbar_prefs()

    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    def lbl(text, *classes, xalign=0.0):
        w = Gtk.Label(label=text, xalign=xalign)
        w.set_line_wrap(False)
        for c in classes:
            w.get_style_context().add_class(c)
        return w

    from gi.repository import GdkPixbuf

    ICON_HINTS = {
        "claude": ("claude", "anthropic"),
        "codex": ("codex", "openai", "chatgpt"),
        "gemini": ("gemini", "google-gemini"),
        "opencode": ("opencode",),
    }

    def find_app_icon(svc: str):
        """Logos de CodexBar (copiados en ~/.config/polybar/icons/ai) o el icono de la app instalada."""
        local = HOME / ".config/polybar/icons/ai" / f"{svc}.svg"
        if local.exists():
            try:
                return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(local), 18, 18, True)
            except Exception:
                pass
        theme = Gtk.IconTheme.get_default()
        hints = ICON_HINTS[svc]
        dirs = [HOME / ".local/share/applications", Path("/usr/share/applications"),
                Path("/usr/local/share/applications"), HOME / ".local/share/flatpak/exports/share/applications",
                Path("/var/lib/flatpak/exports/share/applications"), Path("/var/lib/snapd/desktop/applications")]
        candidates = []
        for d in dirs:
            if not d.is_dir():
                continue
            for f in d.glob("*.desktop"):
                low = f.name.lower()
                if any(h in low for h in hints):
                    try:
                        for line in f.read_text(errors="replace").splitlines():
                            if line.startswith("Icon="):
                                candidates.append(line[5:].strip())
                                break
                    except OSError:
                        pass
        candidates += list(hints)
        for icon in candidates:
            try:
                if icon.startswith("/") and Path(icon).exists():
                    return GdkPixbuf.Pixbuf.new_from_file_at_scale(icon, 18, 18, True)
                if theme.has_icon(icon):
                    return theme.load_icon(icon, 18, Gtk.IconLookupFlags.FORCE_SIZE)
            except Exception:
                continue
        for root in (HOME / ".local/share/icons", HOME / ".icons", Path("/usr/share/pixmaps")):
            if root.is_dir():
                for f in root.rglob("*"):
                    if f.suffix in (".png", ".svg") and any(f.stem.lower().startswith(h) for h in hints):
                        try:
                            return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(f), 18, 18, True)
                        except Exception:
                            continue
        return None

    ICONS = {svc: find_app_icon(svc) for svc in ICON_HINTS}

    class Popup(Gtk.Window):
        def __init__(self):
            super().__init__(type=Gtk.WindowType.TOPLEVEL)
            self.set_title("Uso de IA")
            self.set_decorated(False)
            self.set_resizable(False)
            self.set_keep_above(True)
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_type_hint(Gdk.WindowTypeHint.DROPDOWN_MENU)
            self.stick()
            screen = self.get_screen()
            visual = screen.get_rgba_visual()
            if visual and screen.is_composited():
                self.set_visual(visual)
            self.set_app_paintable(True)
            prov = Gtk.CssProvider()
            prov.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

            self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.card.get_style_context().add_class("card")
            self.card.set_size_request(400, -1)
            self.add(self.card)
            self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

            head = Gtk.Box(spacing=8)
            head.pack_start(lbl("Uso de IA", "h1"), True, True, 0)
            self.age = lbl("", "dim", xalign=1)
            head.pack_start(self.age, False, False, 0)
            self.card.pack_start(head, False, False, 0)
            self.card.pack_start(self.body, False, False, 0)

            foot = Gtk.Box(spacing=6)
            foot.pack_start(lbl("Costes estimados a precio de API", "dim"), True, True, 0)
            cbl = HOME / ".local/bin/codexbar-linux"
            if cbl.exists():
                ob = Gtk.Button(label="Abrir CodexBar")
                ob.get_style_context().add_class("link")
                ob.connect("clicked", lambda *_: (subprocess.Popen([str(cbl), "--quick-view"], start_new_session=True),
                                                  self.destroy()))
                foot.pack_start(ob, False, False, 0)
            btn = Gtk.Button(label="Actualizar")
            btn.get_style_context().add_class("link")
            btn.connect("clicked", self.force_refresh)
            foot.pack_start(btn, False, False, 0)
            self.card.pack_start(foot, False, False, 0)

            self.connect("key-press-event", lambda _w, e: e.keyval == Gdk.KEY_Escape and self.destroy())
            self.connect("focus-out-event", lambda *_: GLib.timeout_add(150, self._maybe_close))
            self.connect("destroy", self._quit)
            self.connect("realize", lambda *_: self._place())
            self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            self.connect("button-press-event", self._press_outside)
            self.connect("map-event", lambda *_: GLib.timeout_add(30, self._grab))
            self.chart_metric, self.chart_days, self._seg_lock, self._hover_x = "coste", "30", False, None
            self._last = None
            self.render(read_summary())
            GLib.timeout_add_seconds(5, self._tick)

        def _grab(self, *_):
            """Captura el ratón: un clic fuera del desplegable lo cierra (como un menú nativo)."""
            win = self.get_window()
            if win is None:
                return True
            seat = Gdk.Display.get_default().get_default_seat()
            status = seat.grab(win, Gdk.SeatCapabilities.ALL_POINTING,
                               True, None, None, None, None)
            self._grab_tries = getattr(self, "_grab_tries", 0) + 1
            if status == Gdk.GrabStatus.SUCCESS:
                self._grabbed = True
                return False
            return self._grab_tries < 20  # el gestor de ventanas aún no la ha mostrado: reintentar

        def _press_outside(self, _w, ev):
            ox, oy = self.get_window().get_origin()[1:]
            alloc = self.get_allocation()
            inside = ox <= ev.x_root < ox + alloc.width and oy <= ev.y_root < oy + alloc.height
            if not inside:
                self.destroy()
                return True
            return False

        def _place(self):
            display = Gdk.Display.get_default()
            _s, x, y = display.get_default_seat().get_pointer().get_position()
            mon = display.get_monitor_at_point(x, y).get_geometry()
            w = max(self.get_preferred_width()[1], 400)
            self.move(min(max(x - w // 2, mon.x + 12), mon.x + mon.width - w - 12), mon.y + 44)

        def _maybe_close(self):
            if not getattr(self, "_grabbed", False) and not self.is_active():
                self.destroy()
            return False

        def _quit(self, *_):
            POPUP_PID.unlink(missing_ok=True)
            Gtk.main_quit()

        def _tick(self):
            if self._hover_x is None:  # no redibujar mientras miras el gráfico
                self.render(read_summary())
            return True

        def force_refresh(self, *_):
            try:
                os.kill(int(BAR_PID.read_text()), signal.SIGUSR1)
            except (OSError, ValueError):
                pass
            GLib.timeout_add_seconds(3, lambda: (self.render(read_summary()), False)[1])

        def meter_row(self, title, pct, reset, now):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            top = Gtk.Box(spacing=6)
            top.pack_start(lbl(title, "small"), True, True, 0)
            right = f"{pct:.0f}%"
            if reset and reset > now:
                right += f"  ·  reinicio {fmt_dur(reset - now)}"
            top.pack_start(lbl(right, "num", "dim", xalign=1), False, False, 0)
            box.pack_start(top, False, False, 0)
            pb = Gtk.ProgressBar()
            pb.set_fraction(max(0.0, min(pct / 100, 1.0)))
            if pct >= 90:
                pb.get_style_context().add_class("crit")
            elif pct >= 70:
                pb.get_style_context().add_class("warn")
            box.pack_start(pb, False, False, 0)
            return box

        def chart_box(self, s, cfg):
            """Gráfico de líneas por día: una línea por IA, etiqueta al final y cruz con valores al pasar el ratón."""
            svcs = [v for v in cfg.get("servicios", DEFAULT_CONFIG["servicios"])
                    if v in s["servicios"] and s["servicios"][v].get("diario")]
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.get_style_context().add_class("svcbox")
            head = Gtk.Box(spacing=6)
            self.chart_title = lbl("", "svc")
            head.pack_start(self.chart_title, True, True, 0)

            def seg(options, attr):
                grp = Gtk.Box(spacing=0)
                grp.get_style_context().add_class("seg")
                for key, text in options:
                    b = Gtk.ToggleButton(label=text)
                    b.set_active(getattr(self, attr) == key)
                    b.connect("toggled", self._seg_toggled, attr, key, grp)
                    grp.pack_start(b, False, False, 0)
                return grp

            head.pack_end(seg((("30", "30 d"), ("7", "7 d")), "chart_days"), False, False, 0)
            head.pack_end(seg((("coste", "Coste"), ("tokens", "Tokens")), "chart_metric"), False, False, 0)
            box.pack_start(head, False, False, 0)

            area = Gtk.DrawingArea()
            area.set_size_request(368, 170)
            area.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
            area.connect("draw", self._draw_chart, s, svcs)
            area.connect("motion-notify-event", self._chart_motion)
            area.connect("leave-notify-event", self._chart_leave)
            self.chart_area = area
            box.pack_start(area, False, False, 0)
            self.chart_note = lbl("", "dim")
            box.pack_start(self.chart_note, False, False, 0)
            self._update_chart_text(s, svcs)
            return box

        def _seg_toggled(self, button, attr, key, grp):
            if self._seg_lock:
                return
            if not button.get_active():
                if getattr(self, attr) == key:  # no permitir dejar ninguno activo
                    self._seg_lock = True
                    button.set_active(True)
                    self._seg_lock = False
                return
            setattr(self, attr, key)
            self._seg_lock = True
            for b in grp.get_children():
                if b is not button:
                    b.set_active(False)
            self._seg_lock = False
            self.render(self._last)

        def _series(self, s, svcs):
            n = int(self.chart_days)
            return {v: s["servicios"][v]["diario"][self.chart_metric][-n:] for v in svcs}, \
                s["servicios"][svcs[0]]["diario"]["dias"][-n:] if svcs else []

        def _update_chart_text(self, s, svcs):
            metric = "Gasto diario" if self.chart_metric == "coste" else "Tokens por día"
            self.chart_title.set_text(metric)
            series, _days = self._series(s, svcs) if svcs else ({}, [])
            totals = sorted(((sum(v), k) for k, v in series.items()), reverse=True)
            fmt = fmt_money if self.chart_metric == "coste" else fmt_tokens
            if totals and totals[0][0] > 0:
                top, name = totals[0]
                whole = sum(t for t, _ in totals) or 1
                self.chart_note.set_text(f"{NAMES[name]} es la que más: {fmt(top)} ({top * 100 / whole:.0f} %) "
                                         f"en {self.chart_days} días · total {fmt(whole)}")
            else:
                self.chart_note.set_text("Sin uso en este periodo")

        def _chart_geom(self, w, h):
            return 44, 8, w - 62, h - 22  # x0, y0, x1, y1 (margen derecho para etiquetas)

        def _draw_chart(self, area, cr, s, svcs):
            w, h = area.get_allocated_width(), area.get_allocated_height()
            x0, y0, x1, y1 = self._chart_geom(w, h)
            series, days = self._series(s, svcs)
            n = len(days)
            fmt = fmt_money if self.chart_metric == "coste" else fmt_tokens
            vmax = max([max(v) for v in series.values() if v] + [0])
            if vmax <= 0:
                vmax = 1
            # escala "bonita"
            import math as _m
            mag = 10 ** _m.floor(_m.log10(vmax))
            step = next(m * mag for m in (0.25, 0.5, 1, 2, 2.5, 5, 10) if vmax / (m * mag) <= 4)
            top = step * _m.ceil(vmax / step)

            def X(i):
                return x0 + (x1 - x0) * (i / max(n - 1, 1))

            def Y(v):
                return y1 - (y1 - y0) * (v / top)

            cr.select_font_face("Ubuntu")
            cr.set_font_size(9)
            # rejilla y eje Y (recesivos)
            k = 0
            while k * step <= top + 1e-9:
                yy = int(Y(k * step)) + 0.5
                cr.set_source_rgba(0.17, 0.2, 0.24, 1)
                cr.set_line_width(1)
                cr.move_to(x0, yy)
                cr.line_to(x1, yy)
                cr.stroke()
                text = fmt(k * step)
                ext = cr.text_extents(text)
                cr.set_source_rgba(0.49, 0.53, 0.58, 1)
                cr.move_to(x0 - 6 - ext.width, yy + ext.height / 2)
                cr.show_text(text)
                k += 1
            # eje X: primera, intermedias y última fecha
            if n:
                idxs = sorted({0, n // 3, 2 * n // 3, n - 1})
                for i in idxs:
                    text = days[i]
                    ext = cr.text_extents(text)
                    xx = min(max(X(i) - ext.width / 2, x0 - 4), x1 - ext.width + 4)
                    cr.move_to(xx, h - 6)
                    cr.show_text(text)
            # líneas
            ends = []
            for v in svcs:
                vals = series.get(v) or []
                if not vals or max(vals) <= 0:
                    continue
                c = Gdk.RGBA()
                c.parse(COLORS[v])
                cr.set_source_rgba(c.red, c.green, c.blue, 1)
                cr.set_line_width(2)
                cr.set_line_join(1)  # redondeado
                cr.set_line_cap(1)
                for i, val in enumerate(vals):
                    (cr.move_to if i == 0 else cr.line_to)(X(i), Y(val))
                cr.stroke()
                ends.append([Y(vals[-1]), v, c])
            # etiquetas al final de cada línea, sin solaparse
            ends.sort(key=lambda e: e[0])
            for j in range(1, len(ends)):
                if ends[j][0] - ends[j - 1][0] < 12:
                    ends[j][0] = ends[j - 1][0] + 12
            for yy, v, c in ends:
                cr.set_source_rgba(c.red, c.green, c.blue, 1)
                cr.arc(x1 + 6, min(yy, y1), 3, 0, 6.2832)
                cr.fill()
                cr.set_source_rgba(0.84, 0.87, 0.91, 1)
                cr.move_to(x1 + 12, min(yy, y1) + 3)
                cr.show_text(NAMES[v])
            # cruz y ficha al pasar el ratón
            hx = self._hover_x
            if hx is not None and n and x0 <= hx <= x1:
                i = int(round((hx - x0) / max(x1 - x0, 1) * (n - 1)))
                xx = int(X(i)) + 0.5
                cr.set_source_rgba(0.49, 0.53, 0.58, 0.8)
                cr.set_line_width(1)
                cr.move_to(xx, y0)
                cr.line_to(xx, y1)
                cr.stroke()
                rows = sorted(((series[v][i], v) for v in svcs if series.get(v)), reverse=True)
                for val, v in rows:
                    if val > 0:
                        c = Gdk.RGBA()
                        c.parse(COLORS[v])
                        cr.set_source_rgba(0.106, 0.125, 0.153, 1)
                        cr.arc(xx, Y(val), 5, 0, 6.2832)
                        cr.fill()
                        cr.set_source_rgba(c.red, c.green, c.blue, 1)
                        cr.arc(xx, Y(val), 3.5, 0, 6.2832)
                        cr.fill()
                lines = [days[i]] + [f"{NAMES[v]}  {fmt(val)}" for val, v in rows] + \
                    [f"Total  {fmt(sum(val for val, _ in rows))}"]
                bw = max(cr.text_extents(t).width for t in lines) + 26
                bh = 14 * len(lines) + 8
                bx = xx + 10 if xx + 10 + bw < w else xx - 10 - bw
                by = y0 + 2
                cr.set_source_rgba(0.137, 0.165, 0.2, 0.97)
                cr.rectangle(bx, by, bw, bh)
                cr.fill()
                for li, t in enumerate(lines):
                    ty = by + 14 + li * 14
                    if 0 < li <= len(rows):
                        c = Gdk.RGBA()
                        c.parse(COLORS[rows[li - 1][1]])
                        cr.set_source_rgba(c.red, c.green, c.blue, 1)
                        cr.rectangle(bx + 8, ty - 7, 7, 7)
                        cr.fill()
                    cr.set_source_rgba(0.84, 0.87, 0.91, 1) if li else cr.set_source_rgba(0.49, 0.53, 0.58, 1)
                    cr.move_to(bx + (19 if 0 < li <= len(rows) else 8), ty)
                    cr.show_text(t)

        def _chart_motion(self, area, ev):
            self._hover_x = ev.x
            area.queue_draw()

        def _chart_leave(self, area, _ev):
            self._hover_x = None
            area.queue_draw()

        def total_box(self, s, cfg):
            """Resumen de todas las IAs juntas y desglose del coste por servicio."""
            svcs = [v for v in cfg.get("servicios", DEFAULT_CONFIG["servicios"]) if v in s["servicios"]]
            periods = (("5h", "5 h"), ("7d", "7 días"), ("30d", "30 días"))
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.get_style_context().add_class("svcbox")
            box.pack_start(lbl("Total de todas las IAs", "svc"), False, False, 0)

            grid = Gtk.Grid(column_spacing=14, row_spacing=3)
            grid.attach(lbl("", "dim"), 0, 0, 1, 1)
            for col, (_k, h) in enumerate(periods, start=1):
                grid.attach(lbl(h, "dim", xalign=1), col, 0, 1, 1)
            row = 1
            for svc in svcs:
                st = s["servicios"][svc]["stats"]
                name = lbl(NAMES[svc], "small")
                name.set_markup(f"<span foreground='{COLORS[svc]}'>●</span> {NAMES[svc]}")
                grid.attach(name, 0, row, 1, 1)
                for col, (k, _h) in enumerate(periods, start=1):
                    cell = lbl("", "num", xalign=1)
                    cell.set_markup(f"{fmt_money(st[k]['coste'])} <span foreground='#7C8794'>"
                                    f"{fmt_tokens(st[k]['tokens'])}</span>")
                    grid.attach(cell, col, row, 1, 1)
                row += 1
            sep = Gtk.Separator()
            grid.attach(sep, 0, row, 4, 1)
            row += 1
            grid.attach(lbl("Total", "svc"), 0, row, 1, 1)
            for col, (k, _h) in enumerate(periods, start=1):
                cost = sum(s["servicios"][v]["stats"][k]["coste"] for v in svcs)
                tok = sum(s["servicios"][v]["stats"][k]["tokens"] for v in svcs)
                cell = lbl("", "num", xalign=1)
                cell.set_markup(f"<b>{fmt_money(cost)}</b> <span foreground='#7C8794'>{fmt_tokens(tok)}</span>")
                grid.attach(cell, col, row, 1, 1)
            box.pack_start(grid, False, False, 0)

            # Reparto del gasto de 30 días: barra apilada por colores
            total30 = sum(s["servicios"][v]["stats"]["30d"]["coste"] for v in svcs)
            if total30 > 0:
                strip = Gtk.Box(spacing=0)
                strip.set_size_request(-1, 6)
                for v in svcs:
                    c = s["servicios"][v]["stats"]["30d"]["coste"]
                    if c <= 0:
                        continue
                    seg = Gtk.DrawingArea()
                    seg.set_size_request(max(int(366 * c / total30), 2), 6)
                    color = Gdk.RGBA()
                    color.parse(COLORS[v])
                    seg.connect("draw", lambda _w, cr, col=color: (cr.set_source_rgba(col.red, col.green, col.blue, 1),
                                                                    cr.paint()))
                    strip.pack_start(seg, False, False, 0)
                box.pack_start(strip, False, False, 2)
                share = "  ".join(f"{NAMES[v]} {s['servicios'][v]['stats']['30d']['coste'] * 100 / total30:.0f}%"
                                  for v in svcs if s["servicios"][v]["stats"]["30d"]["coste"] > 0)
                box.pack_start(lbl(f"Reparto 30 días: {share}", "dim"), False, False, 0)
                subs = sum((cfg.get("suscripcion_mensual") or {}).get(v) or 0 for v in svcs)
                if subs:
                    cur = cfg.get("moneda_suscripcion", "$")
                    box.pack_start(lbl(f"Pagas {subs:g}{cur}/mes en suscripciones · equivalen a "
                                       f"{fmt_money(total30)} de API", "dim"), False, False, 0)
            return box

        def render(self, s):
            self._last = s
            now = time.time()
            for c in self.body.get_children():
                self.body.remove(c)
            cfg = s.get("config") or DEFAULT_CONFIG
            self.age.set_text(f"hace {fmt_dur(now - s.get('generado', now))}")
            self.body.pack_start(self.total_box(s, cfg), False, False, 0)
            self.body.pack_start(self.chart_box(s, cfg), False, False, 0)
            for svc in cfg.get("servicios", DEFAULT_CONFIG["servicios"]):
                d = s["servicios"].get(svc)
                if not d:
                    continue
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                box.get_style_context().add_class("svcbox")
                head = Gtk.Box(spacing=8)
                name = lbl(NAMES[svc], "svc")
                if ICONS.get(svc) is not None:
                    head.pack_start(Gtk.Image.new_from_pixbuf(ICONS[svc]), False, False, 0)
                else:
                    name.set_markup(f"<span foreground='{COLORS[svc]}'>●</span>  {NAMES[svc]}")
                head.pack_start(name, False, False, 0)
                if d.get("plan"):
                    head.pack_start(lbl(str(d["plan"]).upper(), "badge"), False, False, 0)
                upd = d.get("actualizado")
                src = " · CodexBar" if d.get("fuente") == "CodexBar" else ""
                head.pack_end(lbl((f"hace {fmt_dur(now - upd)}" if upd else "sin datos") + src, "dim", xalign=1),
                              False, False, 0)
                box.pack_start(head, False, False, 0)

                shown = [m for m in d["medidores"] if m["id"] in ("five_hour", "seven_day", "day") or m["pct"] > 0
                         or d.get("fuente") == "CodexBar"]
                for m in shown:
                    box.pack_start(self.meter_row(tr(m["titulo"]), m["pct"], m.get("reset"), now), False, False, 0)
                if not shown and svc == "opencode":
                    box.pack_start(lbl("Sin límite propio: se muestra lo gastado", "dim"), False, False, 0)
                if d.get("error"):
                    box.pack_start(lbl(f"⚠ {str(d['error'])[:70]}", "dim"), False, False, 0)
                gc = d.get("gasto_codexbar") or {}
                if isinstance(gc.get("30d"), (int, float)):
                    hoy = gc.get("hoy") if isinstance(gc.get("hoy"), (int, float)) else 0
                    box.pack_start(lbl(f"Según CodexBar: hoy {fmt_money(hoy)} · 30 días {fmt_money(gc['30d'])}", "dim"),
                                   False, False, 0)
                ritmo = next((m.get("ritmo") for m in shown if m.get("ritmo")), "")
                if ritmo:
                    box.pack_start(lbl(f"Ritmo: {ritmo[:64]}", "dim"), False, False, 0)

                st = d["stats"]
                grid = Gtk.Grid(column_spacing=14, row_spacing=2)
                for col, h in enumerate(("", "5 h", "7 días", "30 días")):
                    grid.attach(lbl(h, "dim", xalign=1 if col else 0), col, 0, 1, 1)
                for row, (label, fn) in enumerate((("Coste", lambda x: fmt_money(x["coste"])),
                                                   ("Tokens", lambda x: fmt_tokens(x["tokens"])),
                                                   ("Peticiones", lambda x: str(x["peticiones"]))), start=1):
                    grid.attach(lbl(label, "dim"), 0, row, 1, 1)
                    for col, k in enumerate(("5h", "7d", "30d"), start=1):
                        grid.attach(lbl(fn(st[k]), "num", xalign=1), col, row, 1, 1)
                box.pack_start(grid, False, False, 0)

                sub = (cfg.get("suscripcion_mensual") or {}).get(svc) or 0
                extra = []
                if sub and st["30d"]["coste"] > 0:
                    cur = cfg.get("moneda_suscripcion", "$")
                    extra.append(f"Suscripción {sub:g}{cur}/mes · rinde x{st['30d']['coste'] / sub:.1f}")
                if st["7d"]["modelos"]:
                    top = ", ".join(m.split("/")[-1].replace("claude-", "")[:22] for m, _ in st["7d"]["modelos"])
                    extra.append(f"Modelos (7 d): {top}")
                for e in extra:
                    box.pack_start(lbl(e, "dim"), False, False, 0)
                self.body.pack_start(box, False, False, 0)
            self.body.show_all()
            self.resize(1, 1)

    win = Popup()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (win.destroy(), False)[1])
    win.show_all()
    win.present()
    Gtk.main()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "bar"
    if mode == "bar":
        run_bar()
    elif mode == "popup":
        try:
            run_popup()
        except Exception:
            import traceback
            log = HOME / ".cache/polybar/popups.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a") as f:
                f.write(f"--- IA {time.ctime()}\n{traceback.format_exc()}")
            POPUP_PID.unlink(missing_ok=True)
            raise
    else:
        print_details()
