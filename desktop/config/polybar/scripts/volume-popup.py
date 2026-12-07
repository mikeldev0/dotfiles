#!/usr/bin/env python3
"""Desplegable de volumen para Polybar: volumen del sistema + volumen por aplicación.

Clic en el módulo  -> se abre bajo el ratón.  Clic otra vez / Esc / clic fuera -> se cierra.
Requiere: python3-gi (GTK 3) y pactl (PipeWire o PulseAudio).
"""
import json
import os
import signal
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "polybar-volume-popup.pid")
BAR_BOTTOM = 44          # offset-y (6) + height (32) + 6 de separación
WIDTH = 340
MAX_VOL = 150            # permite subir por encima del 100 % como pavucontrol

CSS = b"""
window { background: transparent; }
.card {
  background: rgba(22,26,31,0.97);
  border: 1px solid #2C333D;
  border-radius: 14px;
  padding: 14px 16px;
}
label { color: #D7DEE8; font-family: Ubuntu; font-size: 10pt; }
.title { color: #7C8794; font-size: 9pt; font-weight: bold; letter-spacing: 1px; }
.pct { color: #7C8794; font-size: 9pt; min-width: 38px; }
.empty { color: #4A5058; font-style: italic; }
separator { background: #2C333D; min-height: 1px; margin: 8px 0; }
button.mute {
  background: none; border: none; box-shadow: none; padding: 2px 6px;
  color: #8FD694; font-family: "Hack Nerd Font"; font-size: 13pt; min-width: 26px;
}
button.mute:hover { background: #232A33; border-radius: 8px; }
button.mute.muted { color: #F38BA8; }
button.link {
  background: none; border: none; box-shadow: none; color: #74AAFF; padding: 2px 4px;
}
button.link label { color: #74AAFF; }
button.link:hover { background: #232A33; border-radius: 8px; }
scale trough { background: #2C333D; border-radius: 4px; min-height: 6px; border: none; }
scale highlight { background: #8FD694; border-radius: 4px; border: none; }
scale.muted highlight { background: #4A5058; }
scale slider {
  background: #D7DEE8; border: none; border-radius: 50%;
  min-width: 14px; min-height: 14px; margin: -5px; box-shadow: none;
}
"""


def pactl(*args):
    subprocess.Popen(["pactl", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def pactl_out(*args):
    try:
        return subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=2).stdout
    except Exception:
        return ""


def vol_pct(volume_obj):
    try:
        vals = [int(ch["value_percent"].rstrip("%")) for ch in volume_obj.values()]
        return round(sum(vals) / len(vals)) if vals else 0
    except Exception:
        return 0


def get_sink():
    out = pactl_out("get-sink-volume", "@DEFAULT_SINK@")
    pct = 0
    for tok in out.split():
        if tok.endswith("%"):
            pct = int(tok.rstrip("%"))
            break
    muted = "yes" in pactl_out("get-sink-mute", "@DEFAULT_SINK@")
    return pct, muted


def get_streams():
    try:
        data = json.loads(pactl_out("-f", "json", "list", "sink-inputs") or "[]")
    except json.JSONDecodeError:
        return []
    streams = []
    for s in data:
        p = s.get("properties", {})
        if p.get("media.role") == "event" or p.get("application.id") == "org.PulseAudio.pavucontrol":
            continue
        name = p.get("application.name") or p.get("application.process.binary") or "Aplicación"
        media = p.get("media.name", "")
        icon = p.get("application.icon_name") or (p.get("application.process.binary") or "").lower()
        streams.append({
            "id": s["index"],
            "name": name,
            "media": media if media and media != name else "",
            "icon": icon,
            "vol": vol_pct(s.get("volume", {})),
            "muted": bool(s.get("mute")),
        })
    return streams


def mute_icon(muted, pct):
    if muted:
        return "󰝟"
    return "󰕾" if pct >= 60 else ("󰖀" if pct >= 25 else "󰕿")


class Row:
    """Fila: [icono/mute] [nombre + slider] [porcentaje]"""

    def __init__(self, on_volume, on_mute, title, subtitle="", app_icon=None):
        self.on_volume, self.on_mute = on_volume, on_mute
        self.updating = False
        self.dragging = False

        self.box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        self.mute_btn = Gtk.Button()
        self.mute_btn.get_style_context().add_class("mute")
        self.mute_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.mute_btn.connect("clicked", lambda *_: self.on_mute())
        self.mute_lbl = Gtk.Label()
        self.mute_btn.add(self.mute_lbl)
        self.mute_btn.set_valign(Gtk.Align.CENTER)
        self.box.pack_start(self.mute_btn, False, False, 0)

        mid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if app_icon:
            img = Gtk.Image.new_from_icon_name(app_icon, Gtk.IconSize.MENU)
            if not Gtk.IconTheme.get_default().has_icon(app_icon):
                img = Gtk.Image.new_from_icon_name("audio-x-generic", Gtk.IconSize.MENU)
            img.set_pixel_size(16)
            head.pack_start(img, False, False, 0)
        name = Gtk.Label(label=title, xalign=0)
        name.set_ellipsize(3)  # END
        head.pack_start(name, True, True, 0)
        mid.pack_start(head, False, False, 0)
        if subtitle:
            sub = Gtk.Label(label=subtitle, xalign=0)
            sub.get_style_context().add_class("pct")
            sub.set_ellipsize(3)
            mid.pack_start(sub, False, False, 0)

        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, MAX_VOL, 1)
        self.scale.set_draw_value(False)
        self.scale.add_mark(100, Gtk.PositionType.BOTTOM, None)
        self.scale.connect("value-changed", self._changed)
        self.scale.connect("button-press-event", lambda *_: setattr(self, "dragging", True))
        self.scale.connect("button-release-event", lambda *_: setattr(self, "dragging", False))
        self.scale.connect("scroll-event", self._scroll)
        mid.pack_start(self.scale, False, False, 0)
        self.box.pack_start(mid, True, True, 0)

        self.pct = Gtk.Label(xalign=1)
        self.pct.get_style_context().add_class("pct")
        self.box.pack_start(self.pct, False, False, 0)

    def _scroll(self, _w, ev):
        step = 0
        if ev.direction == Gdk.ScrollDirection.UP:
            step = 2
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            step = -2
        elif ev.direction == Gdk.ScrollDirection.SMOOTH:
            step = -2 if ev.delta_y > 0 else 2
        if step:
            self.scale.set_value(max(0, min(MAX_VOL, self.scale.get_value() + step)))
        return True

    def _changed(self, scale):
        v = int(scale.get_value())
        self.pct.set_text(f"{v}%")
        if not self.updating:
            self.on_volume(v)

    def set_state(self, pct, muted):
        if not self.dragging:
            self.updating = True
            self.scale.set_value(pct)
            self.updating = False
        self.pct.set_text(f"{int(self.scale.get_value())}%")
        self.mute_lbl.set_text(mute_icon(muted, pct))
        for w in (self.mute_btn, self.scale):
            ctx = w.get_style_context()
            (ctx.add_class if muted else ctx.remove_class)("muted")


class Popup(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_title("Volumen")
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

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.get_style_context().add_class("card")
        card.set_size_request(WIDTH, -1)
        self.add(card)

        t = Gtk.Label(label="SISTEMA", xalign=0)
        t.get_style_context().add_class("title")
        card.pack_start(t, False, False, 0)
        self.master = Row(
            on_volume=lambda v: pactl("set-sink-volume", "@DEFAULT_SINK@", f"{v}%"),
            on_mute=lambda: (pactl("set-sink-mute", "@DEFAULT_SINK@", "toggle"),
                             GLib.timeout_add(80, self.refresh)),
            title="Salida principal",
        )
        card.pack_start(self.master.box, False, False, 0)

        card.pack_start(Gtk.Separator(), False, False, 0)
        t2 = Gtk.Label(label="APLICACIONES", xalign=0)
        t2.get_style_context().add_class("title")
        card.pack_start(t2, False, False, 0)
        self.apps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.pack_start(self.apps_box, False, False, 0)
        self.app_rows = {}
        self.app_ids = None

        card.pack_start(Gtk.Separator(), False, False, 0)
        more = Gtk.Button(label="Ajustes de sonido avanzados")
        more.get_style_context().add_class("link")
        more.set_halign(Gtk.Align.END)
        more.connect("clicked", self._open_pavucontrol)
        card.pack_start(more, False, False, 0)

        self.connect("key-press-event", self._key)
        self.connect("focus-out-event", self._focus_out)
        self.connect("destroy", self._quit)
        self.connect("realize", lambda *_: self._place())
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._press_outside)
        self.connect("map-event", lambda *_: GLib.timeout_add(30, self._grab))

        self.refresh()
        GLib.timeout_add(700, self.refresh)

    # ---- posición: bajo el ratón, pegado a la barra, sin salirse de la pantalla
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
        _s, x, _y = display.get_default_seat().get_pointer().get_position()
        mon = display.get_monitor_at_point(x, _y).get_geometry()
        _min, nat = self.get_preferred_width()
        w = max(nat, WIDTH)
        px = min(max(x - w // 2, mon.x + 12), mon.x + mon.width - w - 12)
        self.move(px, mon.y + BAR_BOTTOM)

    def refresh(self):
        pct, muted = get_sink()
        self.master.set_state(pct, muted)

        streams = get_streams()
        ids = [s["id"] for s in streams]
        if ids != self.app_ids:
            for c in self.apps_box.get_children():
                self.apps_box.remove(c)
            self.app_rows = {}
            if not streams:
                e = Gtk.Label(label="Ninguna aplicación está reproduciendo sonido", xalign=0)
                e.get_style_context().add_class("empty")
                self.apps_box.pack_start(e, False, False, 0)
            for s in streams:
                sid = s["id"]
                row = Row(
                    on_volume=lambda v, sid=sid: pactl("set-sink-input-volume", str(sid), f"{v}%"),
                    on_mute=lambda sid=sid: (pactl("set-sink-input-mute", str(sid), "toggle"),
                                             GLib.timeout_add(80, self.refresh)),
                    title=s["name"], subtitle=s["media"], app_icon=s["icon"],
                )
                self.app_rows[sid] = row
                self.apps_box.pack_start(row.box, False, False, 0)
            self.apps_box.show_all()
            self.app_ids = ids
            self.resize(1, 1)
        for s in streams:
            self.app_rows[s["id"]].set_state(s["vol"], s["muted"])
        return True

    def _open_pavucontrol(self, *_):
        subprocess.Popen(["pavucontrol"], start_new_session=True)
        self.destroy()

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.destroy()

    def _focus_out(self, *_):
        GLib.timeout_add(120, self._close_if_unfocused)

    def _close_if_unfocused(self):
        # Con el ratón capturado ya se cierra al clicar fuera; el foco puede ir y venir con Cinnamon.
        if not getattr(self, "_grabbed", False) and not self.is_active():
            self.destroy()
        return False

    def _quit(self, *_):
        try:
            os.remove(PIDFILE)
        except OSError:
            pass
        Gtk.main_quit()


def _is_ours(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return b"volume-popup.py" in f.read()
    except OSError:
        return False


def toggle_existing():
    """Si ya hay un desplegable abierto, lo cierra y devuelve True (solo si de verdad es el nuestro)."""
    try:
        with open(PIDFILE) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return False
    try:
        os.remove(PIDFILE)
    except OSError:
        pass
    if pid != os.getpid() and _is_ours(pid):
        os.kill(pid, signal.SIGTERM)
        return True
    return False  # pid antiguo (proceso muerto o reutilizado): abrir normalmente


def main():
    if toggle_existing():
        return
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    win = Popup()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (win.destroy(), False)[1])
    win.show_all()
    win.present()
    Gtk.main()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        import traceback
        log = os.path.expanduser("~/.cache/polybar/popups.log")
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a") as f:
            f.write(f"--- volumen {__import__('time').ctime()}\n{traceback.format_exc()}")
        try:
            os.remove(PIDFILE)
        except OSError:
            pass
        raise
