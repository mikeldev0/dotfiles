#!/usr/bin/env python3
"""Desplegable de Bluetooth para Polybar (mismo estilo que el de volumen).

Encender/apagar, conectar/desconectar tus dispositivos con un interruptor, ver su batería,
buscar dispositivos nuevos y emparejarlos.  Clic otra vez / Esc / clic fuera -> se cierra.
Requiere: python3-gi (GTK 3) y bluetoothctl (BlueZ).
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "polybar-bluetooth-popup.pid")
BAR_BOTTOM = 44
WIDTH = 340

CSS = b"""
window { background: transparent; }
.card { background: rgba(22,26,31,0.97); border: 1px solid #2C333D; border-radius: 14px; padding: 14px 16px; }
label { color: #D7DEE8; font-family: Ubuntu; font-size: 10pt; }
.title { color: #7C8794; font-size: 9pt; font-weight: bold; letter-spacing: 1px; }
.sub { color: #7C8794; font-size: 9pt; }
.ok { color: #8FD694; }
.empty { color: #4A5058; font-style: italic; }
.icon { font-family: "Hack Nerd Font"; font-size: 14pt; color: #7C8794; min-width: 26px; }
.icon.on { color: #8FD694; }
.row { padding: 4px 6px; border-radius: 8px; }
.row:hover { background: #232A33; }
separator { background: #2C333D; min-height: 1px; margin: 8px 0; }
switch { background: #2C333D; border: none; border-radius: 12px; min-width: 36px; min-height: 18px; }
switch:checked { background: #8FD694; }
switch slider { background: #D7DEE8; border: none; border-radius: 50%; min-width: 16px; min-height: 16px; box-shadow: none; }
button.link { background: none; border: none; box-shadow: none; color: #74AAFF; padding: 2px 4px; }
button.link label { color: #74AAFF; }
button.link:hover { background: #232A33; border-radius: 8px; }
button.pill { background: #232A33; border: none; box-shadow: none; color: #D7DEE8; border-radius: 8px; padding: 2px 10px; }
button.pill:hover { background: #2C333D; }
spinner { color: #8FD694; }
"""

ICONS = {"audio-headset": "󰋋", "audio-headphones": "󰋋", "audio-card": "󰓃", "input-mouse": "󰍽",
         "input-keyboard": "󰌌", "input-gaming": "󰊴", "phone": "󰏲", "computer": "󰍹", "input-tablet": "󰓶"}


def btctl(*args, timeout=4):
    try:
        return subprocess.run(["bluetoothctl", *args], capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def powered():
    return "Powered: yes" in btctl("show")


def device_list(kind=None):
    out = btctl("devices", kind) if kind else btctl("devices")
    devs = []
    for line in out.splitlines():
        m = re.match(r"Device ([0-9A-F:]{17}) (.+)", line.strip())
        if m:
            devs.append((m.group(1), m.group(2)))
    return devs


def device_info(mac):
    out = btctl("info", mac)
    get = lambda key: (re.search(rf"^\s*{key}: (.+)$", out, re.M) or [None, ""])[1].strip()
    bat = re.search(r"Battery Percentage: .*\((\d+)\)", out)
    return {"mac": mac, "name": get("Alias") or get("Name") or mac, "icon": get("Icon"),
            "connected": get("Connected") == "yes", "paired": get("Paired") == "yes",
            "battery": int(bat.group(1)) if bat else None}


def settings_command():
    for cmd in (["blueberry"], ["blueman-manager"], ["cinnamon-settings", "bluetooth"], ["gnome-control-center", "bluetooth"]):
        if shutil.which(cmd[0]):
            return cmd
    return None


class DeviceRow:
    def __init__(self, popup, info, paired=True):
        self.popup, self.mac = popup, info["mac"]
        self.busy = False
        self.box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.box.get_style_context().add_class("row")
        self.icon = Gtk.Label(label=ICONS.get(info["icon"], "󰂯"))
        self.icon.get_style_context().add_class("icon")
        self.box.pack_start(self.icon, False, False, 0)

        mid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.name = Gtk.Label(label=info["name"], xalign=0)
        self.name.set_ellipsize(3)
        self.sub = Gtk.Label(xalign=0)
        self.sub.get_style_context().add_class("sub")
        mid.pack_start(self.name, False, False, 0)
        mid.pack_start(self.sub, False, False, 0)
        self.box.pack_start(mid, True, True, 0)

        self.spinner = Gtk.Spinner()
        self.box.pack_start(self.spinner, False, False, 0)
        if paired:
            self.switch = Gtk.Switch()
            self.switch.set_valign(Gtk.Align.CENTER)
            self.switch.connect("state-set", self._toggle)
            self.box.pack_start(self.switch, False, False, 0)
        else:
            self.switch = None
            btn = Gtk.Button(label="Emparejar")
            btn.get_style_context().add_class("pill")
            btn.set_valign(Gtk.Align.CENTER)
            btn.connect("clicked", lambda *_: self._run(["pair", "trust", "connect"], "Emparejando…"))
            self.box.pack_start(btn, False, False, 0)
        self.update(info)

    def update(self, info):
        if self.busy:
            return
        ctx = self.icon.get_style_context()
        (ctx.add_class if info["connected"] else ctx.remove_class)("on")
        if self.switch is not None:
            self.switch.handler_block_by_func(self._toggle)
            self.switch.set_active(info["connected"])
            self.switch.set_state(info["connected"])
            self.switch.handler_unblock_by_func(self._toggle)
            parts = ["Conectado" if info["connected"] else "Desconectado"]
            if info["battery"] is not None:
                parts.append(f"󰁹 {info['battery']} %")
            self.sub.set_text("  ·  ".join(parts))
            sctx = self.sub.get_style_context()
            (sctx.add_class if info["connected"] else sctx.remove_class)("ok")
        else:
            self.sub.set_text(info["mac"])

    def _toggle(self, _sw, state):
        self._run(["connect"] if state else ["disconnect"], "Conectando…" if state else "Desconectando…")
        return True  # el interruptor se ajusta cuando termina

    def _run(self, actions, text):
        if self.busy:
            return
        self.busy = True
        self.sub.set_text(text)
        self.spinner.start()

        def work():
            ok = True
            for act in actions:
                out = btctl(act, self.mac, timeout=25)
                if act in ("connect", "pair") and not re.search(r"successful|already", out, re.I):
                    ok = False
                    break
            GLib.idle_add(self._done, ok)

        threading.Thread(target=work, daemon=True).start()

    def _done(self, ok):
        self.busy = False
        self.spinner.stop()
        if not ok:
            self.sub.set_text("No se pudo: ¿está encendido y cerca?")
            GLib.timeout_add(2500, self.popup.refresh)
        else:
            self.popup.refresh(force=True)
        return False


class Popup(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_title("Bluetooth")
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

        head = Gtk.Box(spacing=8)
        t = Gtk.Label(label="BLUETOOTH", xalign=0)
        t.get_style_context().add_class("title")
        head.pack_start(t, True, True, 0)
        self.power = Gtk.Switch()
        self.power.set_valign(Gtk.Align.CENTER)
        self.power.connect("state-set", self._power)
        head.pack_start(self.power, False, False, 0)
        card.pack_start(head, False, False, 0)

        self.paired_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        card.pack_start(self.paired_box, False, False, 0)

        card.pack_start(Gtk.Separator(), False, False, 0)
        nh = Gtk.Box(spacing=8)
        t2 = Gtk.Label(label="OTROS DISPOSITIVOS", xalign=0)
        t2.get_style_context().add_class("title")
        nh.pack_start(t2, True, True, 0)
        self.scan_spin = Gtk.Spinner()
        nh.pack_start(self.scan_spin, False, False, 0)
        self.scan_btn = Gtk.Button(label="Buscar")
        self.scan_btn.get_style_context().add_class("pill")
        self.scan_btn.connect("clicked", self._scan)
        nh.pack_start(self.scan_btn, False, False, 0)
        card.pack_start(nh, False, False, 0)
        self.new_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        card.pack_start(self.new_box, False, False, 0)

        settings = settings_command()
        if settings:
            card.pack_start(Gtk.Separator(), False, False, 0)
            more = Gtk.Button(label="Ajustes de Bluetooth")
            more.get_style_context().add_class("link")
            more.set_halign(Gtk.Align.END)
            more.connect("clicked", lambda *_: (subprocess.Popen(settings, start_new_session=True), self.destroy()))
            card.pack_start(more, False, False, 0)

        self.rows, self.new_rows = {}, {}
        self.paired_sig = self.new_sig = None
        self.scanning = False

        self.connect("key-press-event", lambda _w, e: e.keyval == Gdk.KEY_Escape and self.destroy())
        self.connect("focus-out-event", lambda *_: GLib.timeout_add(120, self._close_if_unfocused))
        self.connect("destroy", self._quit)
        self.connect("realize", lambda *_: self._place())
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._press_outside)
        self.connect("map-event", lambda *_: GLib.timeout_add(30, self._grab))

        self.refresh(force=True)
        GLib.timeout_add(1500, self._tick)

    # ── cierre como un menú nativo ──
    def _grab(self, *_):
        win = self.get_window()
        if win is None:
            return True
        seat = Gdk.Display.get_default().get_default_seat()
        status = seat.grab(win, Gdk.SeatCapabilities.ALL_POINTING, True, None, None, None, None)
        self._tries = getattr(self, "_tries", 0) + 1
        self._grabbed = status == Gdk.GrabStatus.SUCCESS
        return not self._grabbed and self._tries < 20

    def _press_outside(self, _w, ev):
        ox, oy = self.get_window().get_origin()[1:]
        alloc = self.get_allocation()
        if not (ox <= ev.x_root < ox + alloc.width and oy <= ev.y_root < oy + alloc.height):
            self.destroy()
            return True
        return False

    def _close_if_unfocused(self):
        if not getattr(self, "_grabbed", False) and not self.is_active():
            self.destroy()
        return False

    def _place(self):
        display = Gdk.Display.get_default()
        _s, x, y = display.get_default_seat().get_pointer().get_position()
        mon = display.get_monitor_at_point(x, y).get_geometry()
        w = max(self.get_preferred_width()[1], WIDTH)
        self.move(min(max(x - w // 2, mon.x + 12), mon.x + mon.width - w - 12), mon.y + BAR_BOTTOM)

    def _quit(self, *_):
        if self.scanning:
            subprocess.Popen(["bluetoothctl", "scan", "off"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            os.remove(PIDFILE)
        except OSError:
            pass
        Gtk.main_quit()

    # ── estado ──
    def _tick(self):
        self.refresh()
        return True

    def refresh(self, force=False):
        threading.Thread(target=self._collect, daemon=True).start()
        return False

    def _collect(self):
        on = powered()
        paired = [device_info(mac) for mac, _ in device_list("Paired")] if on else []
        others = []
        if on and self.scanning:
            known = {d["mac"] for d in paired}
            for mac, name in device_list():
                if mac not in known and not re.fullmatch(r"[0-9A-F-]{17}", name.replace(":", "-")):
                    others.append({"mac": mac, "name": name, "icon": "", "connected": False,
                                   "paired": False, "battery": None})
        GLib.idle_add(self._apply, on, paired, others)

    def _apply(self, on, paired, others):
        self.power.handler_block_by_func(self._power)
        self.power.set_active(on)
        self.power.set_state(on)
        self.power.handler_unblock_by_func(self._power)
        self.scan_btn.set_sensitive(on and not self.scanning)

        paired.sort(key=lambda d: (not d["connected"], d["name"].lower()))
        sig = [(d["mac"]) for d in paired] + [on]
        if sig != self.paired_sig:
            for c in self.paired_box.get_children():
                self.paired_box.remove(c)
            self.rows = {}
            if not on:
                self._empty(self.paired_box, "Bluetooth apagado")
            elif not paired:
                self._empty(self.paired_box, "Sin dispositivos emparejados")
            for d in paired:
                row = DeviceRow(self, d)
                self.rows[d["mac"]] = row
                self.paired_box.pack_start(row.box, False, False, 0)
            self.paired_box.show_all()
            self.paired_sig = sig
            self.resize(1, 1)
        for d in paired:
            self.rows[d["mac"]].update(d)

        nsig = [d["mac"] for d in others] + [self.scanning]
        if nsig != self.new_sig:
            for c in self.new_box.get_children():
                self.new_box.remove(c)
            self.new_rows = {}
            if not others:
                self._empty(self.new_box, "Buscando…" if self.scanning else "Pulsa Buscar para ver dispositivos cercanos")
            for d in others[:8]:
                row = DeviceRow(self, d, paired=False)
                self.new_rows[d["mac"]] = row
                self.new_box.pack_start(row.box, False, False, 0)
            self.new_box.show_all()
            self.new_sig = nsig
            self.resize(1, 1)
        return False

    def _empty(self, box, text):
        e = Gtk.Label(label=text, xalign=0)
        e.get_style_context().add_class("empty")
        box.pack_start(e, False, False, 0)

    # ── acciones ──
    def _power(self, _sw, state):
        def work():
            if state:
                subprocess.run(["rfkill", "unblock", "bluetooth"], capture_output=True)
                time.sleep(0.3)
            btctl("power", "on" if state else "off", timeout=8)
            GLib.idle_add(lambda: self.refresh(force=True))
        threading.Thread(target=work, daemon=True).start()
        return True

    def _scan(self, *_):
        self.scanning = True
        self.scan_btn.set_sensitive(False)
        self.scan_spin.start()
        self.new_sig = None

        def work():
            btctl("--timeout", "15", "scan", "on", timeout=20)
            GLib.idle_add(self._scan_done)
        threading.Thread(target=work, daemon=True).start()
        self.refresh()

    def _scan_done(self):
        self.scanning = False
        self.scan_spin.stop()
        self.scan_btn.set_sensitive(True)
        self.refresh()
        return False


def _is_ours(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return b"bluetooth-popup.py" in f.read()
    except OSError:
        return False


def toggle_existing():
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
    return False


def main():
    if toggle_existing():
        return
    if not shutil.which("bluetoothctl"):
        print("bluetoothctl no está instalado", file=sys.stderr)
        return 1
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
            f.write(f"--- bluetooth {time.ctime()}\n{traceback.format_exc()}")
        try:
            os.remove(PIDFILE)
        except OSError:
            pass
        raise
