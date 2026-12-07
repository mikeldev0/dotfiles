const Applet = imports.ui.applet;
const PopupMenu = imports.ui.popupMenu;
const Gio = imports.gi.Gio;
const GLib = imports.gi.GLib;
const St = imports.gi.St;
const Clutter = imports.gi.Clutter;
const Mainloop = imports.mainloop;
const Util = imports.misc.util;

const MPRIS_PREFIX = 'org.mpris.MediaPlayer2.';
const MPRIS_PATH = '/org/mpris/MediaPlayer2';
const PLAYER_IFACE = 'org.mpris.MediaPlayer2.Player';

function logError(e, msg) {
    global.logError('[spotify-control] ' + (msg || '') + ': ' + e);
}

class SpotifyControlApplet extends Applet.IconApplet {
    constructor(metadata, orientation, panel_height, instance_id) {
        super({
            orientation: orientation,
            panel_height: panel_height,
            instance_id: instance_id
        });
        this.setAllowedLayout(Applet.AllowedLayout.BOTH);

        this._player = null;
        this._status = 'Stopped';
        this._volume = 1.0;
        this._propSubs = [];
        this._nameSub = null;
        this._session = null;

        this._buildMenu(orientation);
        this._connectDBus();
        this._refresh();

        this._pollTimer = Mainloop.timeout_add_seconds(10, () => {
            this._refresh();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _buildMenu(orientation) {
        this.menuManager = new PopupMenu.PopupMenuManager(this);
        this.menu = new Applet.AppletPopupMenu(this, orientation);
        this.menuManager.addMenu(this.menu);

        this._titleItem = new PopupMenu.PopupMenuItem('Spotify', { reactive: false });
        this._titleItem.label.set_style('font-weight: bold;');
        this._artistItem = new PopupMenu.PopupMenuItem('', { reactive: false });

        this._prevItem = new PopupMenu.PopupIconMenuItem(
            'Anterior', 'media-skip-backward-symbolic', St.IconType.SYMBOLIC);
        this._playItem = new PopupMenu.PopupIconMenuItem(
            'Reproducir/Pausar', 'media-playback-start-symbolic', St.IconType.SYMBOLIC);
        this._nextItem = new PopupMenu.PopupIconMenuItem(
            'Siguiente', 'media-skip-forward-symbolic', St.IconType.SYMBOLIC);

        this._openItem = new PopupMenu.PopupIconMenuItem(
            'Interfaz completa\u2026', 'utilities-terminal-symbolic', St.IconType.SYMBOLIC);

        this._prevItem.connect('activate', () => this._control('Previous'));
        this._playItem.connect('activate', () => this._control('PlayPause'));
        this._nextItem.connect('activate', () => this._control('Next'));
        this._openItem.connect('activate', () => this._openTerminal());

        this.menu.addMenuItem(this._titleItem);
        this.menu.addMenuItem(this._artistItem);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this.menu.addMenuItem(this._prevItem);
        this.menu.addMenuItem(this._playItem);
        this.menu.addMenuItem(this._nextItem);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this.menu.addMenuItem(this._openItem);
    }

    _connectDBus() {
        try {
            this._session = Gio.bus_get_sync(Gio.BusType.SESSION, null);
        } catch (e) {
            logError(e, 'no session bus');
            return;
        }

        this._nameSub = this._session.signal_subscribe(
            'org.freedesktop.DBus',
            'org.freedesktop.DBus',
            'NameOwnerChanged',
            '/org/freedesktop/DBus',
            null,
            Gio.DBusSignalFlags.NONE,
            (bus, sender, path, iface, signal, params) => {
                try {
                    const [name] = params.deepUnpack();
                    if (name && name.indexOf(MPRIS_PREFIX) === 0) this._refresh();
                } catch (e) { /* ignore */ }
            }
        );
    }

    _listPlayers() {
        if (!this._session) return [];
        try {
            const res = this._session.call_sync(
                'org.freedesktop.DBus',
                '/org/freedesktop/DBus',
                'org.freedesktop.DBus',
                'ListNames',
                null,
                GLib.VariantType.new('(as)'),
                Gio.DBusCallFlags.NONE,
                -1,
                null
            );
            const [names] = res.deepUnpack();
            return names.filter(n => n.indexOf(MPRIS_PREFIX) === 0);
        } catch (e) {
            return [];
        }
    }

    _pickPlayer() {
        const players = this._listPlayers();
        let best = null;
        for (const p of players) {
            if (/spotify/i.test(p)) { best = p; break; }
        }
        if (!best && players.length > 0) best = players[0];
        return best;
    }

    _getProp(name) {
        if (!this._session || !this._player) return null;
        try {
            const res = this._session.call_sync(
                this._player,
                MPRIS_PATH,
                'org.freedesktop.DBus.Properties',
                'Get',
                new GLib.Variant('(ss)', [PLAYER_IFACE, name]),
                GLib.VariantType.new('(v)'),
                Gio.DBusCallFlags.NONE,
                -1,
                null
            );
            const [val] = res.deepUnpack();
            if (!val) return null;
            const out = res.recursiveUnpack();
            return out.length > 0 ? out[0] : null;
        } catch (e) {
            return null;
        }
    }

    _setVolume(v) {
        if (!this._session || !this._player) return;
        v = Math.max(0.0, Math.min(1.0, v));
        try {
            this._session.call_sync(
                this._player,
                MPRIS_PATH,
                'org.freedesktop.DBus.Properties',
                'Set',
                new GLib.Variant('(ssv)', [PLAYER_IFACE, 'Volume', GLib.Variant.new_double(v)]),
                null,
                Gio.DBusCallFlags.NONE,
                -1,
                null
            );
            this._volume = v;
        } catch (e) { /* ignore */ }
    }

    _control(method) {
        if (!this._session || !this._player) return;
        this._session.call(
            this._player,
            MPRIS_PATH,
            PLAYER_IFACE,
            method,
            null,
            null,
            Gio.DBusCallFlags.NONE,
            -1,
            null,
            null
        );
    }

    _subscribeProps() {
        this._unsubscribeProps();
        if (!this._session || !this._player) return;
        const sub = this._session.signal_subscribe(
            this._player,
            'org.freedesktop.DBus.Properties',
            'PropertiesChanged',
            MPRIS_PATH,
            null,
            Gio.DBusSignalFlags.NONE,
            () => this._refreshState()
        );
        this._propSubs.push(sub);
    }

    _unsubscribeProps() {
        for (const s of this._propSubs) {
            try { this._session.signal_unsubscribe(s); } catch (e) { /* ignore */ }
        }
        this._propSubs = [];
    }

    _refresh() {
        const player = this._pickPlayer();
        if (player !== this._player) {
            this._player = player;
            this._subscribeProps();
        }
        this._refreshState();
    }

    _refreshState() {
        if (!this._player) {
            this.set_applet_icon_symbolic_name('audio-x-generic-symbolic');
            this.set_applet_tooltip('Spotify no est\u00e1 en ejecuci\u00f3n');
            this._titleItem.label.set_text('Sin reproductor');
            this._artistItem.actor.hide();
            this._setMediaSensitive(false);
            this._playItem.label.set_text('Spotify no disponible');
            return;
        }

        this._setMediaSensitive(true);

        const status = this._getProp('PlaybackStatus') || 'Stopped';
        this._status = status;

        const meta = this._getProp('Metadata');
        let title = '';
        let artist = '';
        if (meta && typeof meta === 'object') {
            title = meta['xesam:title'] || '';
            const a = meta['xesam:artist'];
            artist = Array.isArray(a) ? a.join(', ') : String(a || '');
        }

        const volProp = this._getProp('Volume');
        if (typeof volProp === 'number') this._volume = volProp;

        if (title) {
            this._titleItem.label.set_text(title);
            this._artistItem.actor.show();
            this._artistItem.label.set_text(artist);
        } else {
            this._titleItem.label.set_text('Spotify');
            this._artistItem.actor.hide();
        }

        if (status === 'Playing') {
            this.set_applet_icon_symbolic_name('media-playback-start-symbolic');
            this._playItem.label.set_text('Pausar');
            this._playItem._icon.icon_name = 'media-playback-pause-symbolic';
        } else {
            this.set_applet_icon_symbolic_name('media-playback-pause-symbolic');
            this._playItem.label.set_text('Reproducir');
            this._playItem._icon.icon_name = 'media-playback-start-symbolic';
        }

        const vol = Math.round((this._volume || 0) * 100);
        this.set_applet_tooltip(title ? title + ' \u2014 ' + artist + ' (' + vol + '%)' : 'Spotify (' + status + ')');
    }

    _setMediaSensitive(sens) {
        this._prevItem.setSensitive(sens);
        this._playItem.setSensitive(sens);
        this._nextItem.setSensitive(sens);
    }

    on_applet_clicked() {
        this._refreshState();
        this.menu.toggle();
    }

    on_applet_middle_clicked() {
        this._control('PlayPause');
        Mainloop.timeout_add(150, () => {
            this._refreshState();
            return GLib.SOURCE_REMOVE;
        });
    }

    on_scroll_event(actor, event) {
        if (!this._player) return Clutter.EVENT_PROPAGATE;
        const dir = event.get_scroll_direction();
        if (dir === Clutter.ScrollDirection.UP) {
            this._setVolume(this._volume + 0.05);
        } else if (dir === Clutter.ScrollDirection.DOWN) {
            this._setVolume(this._volume - 0.05);
        } else {
            return Clutter.EVENT_PROPAGATE;
        }
        return Clutter.EVENT_STOP;
    }

    _openTerminal() {
        if (GLib.find_program_in_path('kitty')) {
            Util.spawnCommandLine('kitty --class spotify-player --title spotify-player spotify_player');
        } else if (GLib.find_program_in_path('gnome-terminal')) {
            Util.spawnCommandLine('gnome-terminal -- spotify_player');
        } else {
            Util.spawnCommandLine('spotify_player');
        }
    }

    on_applet_removed_from_panel() {
        if (this._pollTimer) {
            Mainloop.source_remove(this._pollTimer);
            this._pollTimer = null;
        }
        this._unsubscribeProps();
        if (this._nameSub && this._session) {
            try { this._session.signal_unsubscribe(this._nameSub); } catch (e) { /* ignore */ }
            this._nameSub = null;
        }
    }
}

function main(metadata, orientation, panel_height, instance_id) {
    return new SpotifyControlApplet(metadata, orientation, panel_height, instance_id);
}
