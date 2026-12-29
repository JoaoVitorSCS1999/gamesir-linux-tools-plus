"""
EightBitDoBridge — exposes an 8BitDo Ultimate 2 to the QML UI as `pad8`.
========================================================================
Same shape as MouseBridge: no live stream, device I/O on a worker thread, edits
staged until Apply. Everything GameSir-specific (reader, register map) is left
alone; the two only share the window.

Apply never trusts the copy on screen. It re-reads the controller, saves that as
a backup file, writes only the settings that changed, reads everything back and
compares. If the result differs, the previous bytes are written back.
"""
import json
import os
import threading
import time

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot

from vendors.eightbitdo import art, protocol, ultimate2 as u2

THEMES = [('Off', 5), ('Dynamic', 2), ('Hot wheel', 3), ('Custom', 4)]
KEEP_BACKUPS = 30
BATTERY_EVERY = 30             # seconds between battery readings


def backup_dir():
    base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    return os.path.join(base, 'deadband', '8bitdo')


def save_backup(image, macros=None, theme=None):
    """Write a new backup file and return its path: the settings image followed by
    JSON with what lives outside it, {'macros': {'profile,slot': steps}, 'theme'}."""
    folder = backup_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, time.strftime('ultimate2-%Y%m%d-%H%M%S.bin'))
    with open(path, 'wb') as fh:
        fh.write(image)
        fh.write(json.dumps({'theme': theme, 'macros': {
            f'{p},{i}': steps for (p, i), steps in (macros or {}).items()}}).encode())
        fh.flush()
        os.fsync(fh.fileno())
    old = sorted(f for f in os.listdir(folder) if f.startswith('ultimate2-') and f.endswith('.bin'))
    for name in old[:-KEEP_BACKUPS]:
        os.remove(os.path.join(folder, name))
    return path


def load_backup(name):
    """(image, macros, theme) of a file in the backup folder."""
    with open(os.path.join(backup_dir(), os.path.basename(name)), 'rb') as fh:
        data = fh.read()
    image, extra = data[:u2.SIZE], json.loads(data[u2.SIZE:] or b'{}')
    u2.check(image)
    macros = {tuple(int(n) for n in key.split(',')): steps
              for key, steps in (extra.get('macros') or {}).items()}
    return image, macros, extra.get('theme')


def write_macros(dev, wanted, stored):
    """Write {(profile, slot): steps}. On failure put the stored steps back."""
    done = []
    try:
        for (profile, index), steps in wanted.items():
            done.append((profile, index))
            dev.write_macro(u2.XINPUT_MODE, profile, index, u2.encode_steps(steps))
    except OSError:
        for key in done:
            if key in stored:
                try:
                    dev.write_macro(u2.XINPUT_MODE, *key, u2.encode_steps(stored[key]))
                except OSError:
                    pass
        raise


def write_settings(dev, old, new):
    """Write old -> new on an open device and verify; undo on a mismatch.
    Returns the image the controller holds afterwards."""
    ranges = u2.changed_ranges(old, new)
    if not ranges:
        return old
    dev.set_reports(False)
    try:
        try:
            dev.write_ranges(new, ranges)
            now = dev.read_image(u2.SIZE)
            if u2.same_settings(now, new):
                return now
            problem = 'the controller kept different values'
        except OSError as e:
            problem = str(e)
        try:
            dev.write_ranges(old, ranges)
            restored = u2.same_settings(dev.read_image(u2.SIZE), old)
        except OSError:
            restored = False
        raise protocol.ProtocolError(
            problem + ('; your previous settings were restored' if restored
                       else '; previous settings could NOT be restored, see the backup file'))
    finally:
        try:
            dev.set_reports(True)
        except OSError:
            pass


class EightBitDoBridge(QObject):
    presenceChanged = Signal()
    profilesChanged = Signal()
    settingsChanged = Signal()
    pendingChanged = Signal()
    busyChanged = Signal()
    applyStatusChanged = Signal()
    liveChanged = Signal()
    artChanged = Signal()
    batteryChanged = Signal()
    _done = Signal('QVariantMap')     # worker -> GUI thread (queued)
    _live = Signal('QVariantMap')     # same, for the live button state
    _battery_read = Signal(str, int, bool)   # same, for the battery: node, percent, charging

    def __init__(self, parent=None, autostart=True):
        super().__init__(parent)
        self._node = ''
        self._permission = 'absent'   # ok | absent | no-access | unsupported | no-link | error
        self._info = {}
        self._image = b''
        self._theme = -1
        self._profile = 0
        self._pending = {}            # {setting: value} for the selected profile, plus 'theme'
        self._busy = False
        self._status = ''
        self._macros = {}             # {(profile, slot): steps} stored on the controller
        self._io = threading.Lock()   # one exchange with the controller at a time
        self._has_art = art.available()
        self._watching = None         # Event that stops the live thread
        self._state = {'pressed': [], 'left': [0, 0], 'right': [0, 0]}
        self._done.connect(self._on_done)
        self._live.connect(self._on_live)
        self._battery_read.connect(self._on_battery)
        self._battery_due = 0.0       # time.monotonic() of the next battery reading
        self._battery_busy = False
        self._timer = QTimer(self)
        self._timer.setInterval(3000)
        self._timer.timeout.connect(self._poll)
        if autostart:
            self._timer.start()
            self._poll()

    # ------------------------------------------------------------ device work
    def _open(self):
        return protocol.Device.open(self._node)

    def _start(self, work, message=''):
        if self._busy:
            return False
        self._busy = True
        self.busyChanged.emit()
        if message:
            self._set_status(message)

        def run():
            try:
                with self._io:
                    result = work()
            except PermissionError:
                result = {'permission': 'no-access'}
            except (OSError, ValueError) as e:
                result = {'error': str(e)}
            self._done.emit(result)
        threading.Thread(target=run, daemon=True).start()
        return True

    def _load(self):
        if not os.access(self._node, os.R_OK | os.W_OK):
            return {'permission': 'no-access'}
        with self._open() as dev:
            info = dev.identify()
            if info['model'] is None:
                return {'permission': 'unsupported', 'info': info}
            if not info['linked']:
                return {'permission': 'no-link', 'info': info}
            image = dev.read_image(u2.SIZE)
            u2.check(image)
            return self._loaded(dev, info, image)

    def _loaded(self, dev, info, image, **extra):
        macros = {}
        for p in range(u2.PROFILES):
            for i in range(u2.MACROS):
                macro = u2.decode(image, p)[f'macro_{i}'] if u2.exists(image, p) else {}
                if macro:
                    macros[p, i] = u2.decode_steps(dev.read_macro(
                        u2.XINPUT_MODE, p, i, macro['count'] * u2.STEP))
        return {'permission': 'ok', 'info': info, 'image': image, 'macros': macros,
                'theme': dev.theme(), **extra}

    def _on_done(self, r):
        self._busy = False
        if 'permission' in r:
            self._permission = r['permission']
        elif 'error' in r and not self._image:
            self._permission = 'error'
        if 'info' in r:
            self._info = r['info']
            self._battery_due = time.monotonic() + BATTERY_EVERY
        if 'image' in r:
            self._image = bytes(r['image'])
            self._theme = r['theme']
            self._macros = r['macros']
            slot = u2.mode_and_slot(self._image)[1]
            if r.get('first') or not u2.exists(self._image, self._profile):
                self._profile = slot
        if r.get('applied'):
            self._pending = {}
            self._set_status('✓ saved and verified on the controller')
        elif 'error' in r:
            self._set_status('⚠ ' + r['error'])
        elif self._status.endswith('…'):
            self._set_status('')
        for signal in (self.busyChanged, self.presenceChanged, self.profilesChanged,
                       self.settingsChanged, self.pendingChanged, self.batteryChanged):
            signal.emit()

    def _poll(self):
        if self._busy:
            return
        nodes = protocol.find_nodes()
        node = self._node if self._node in nodes else (nodes[0] if nodes else '')
        if node != self._node:
            self._node, self._image, self._info, self._pending = node, b'', {}, {}
            self._permission = 'absent'
            for signal in (self.presenceChanged, self.profilesChanged, self.settingsChanged,
                           self.pendingChanged, self.batteryChanged):
                signal.emit()
            self._watch(False)
            if node:
                self._start(lambda: {**self._load(), 'first': True})
        elif node and self._permission in ('no-access', 'no-link'):
            self.refresh()            # the pad was switched on, or access was granted
        elif self.present and self.wireless and time.monotonic() >= self._battery_due:
            self._read_battery()

    def _read_battery(self):
        """Refresh the battery in the background, without the busy state that
        locks the pages."""
        if self._battery_busy:
            return
        self._battery_busy = True
        self._battery_due = time.monotonic() + BATTERY_EVERY
        node = self._node

        def run():
            level = (-1, False)
            try:
                with self._io, self._open() as dev:
                    level = dev.battery()
            except OSError:
                pass                  # asleep or unplugged: unknown until it answers
            self._battery_read.emit(node, *level)
        threading.Thread(target=run, daemon=True).start()

    def _on_battery(self, node, percent, charging):
        self._battery_busy = False
        if node == self._node and self._info:
            self._info = {**self._info, 'battery': percent, 'charging': charging}
            self.batteryChanged.emit()

    @Slot()
    def refresh(self):
        if self._node:
            self._start(self._load)

    def _set_status(self, text):
        self._status = text
        self.applyStatusChanged.emit()

    # ------------------------------------------------------------- properties
    @Property(bool, notify=presenceChanged)
    def plugged(self):
        """An 8BitDo device is connected, usable or not."""
        return bool(self._node) and self._permission != 'unsupported'

    @Property(bool, notify=presenceChanged)
    def present(self):
        return self._permission == 'ok' and bool(self._image)

    @Property(str, notify=presenceChanged)
    def permission(self):
        return self._permission

    @Property(str, notify=presenceChanged)
    def model(self):
        return self._info.get('model') or '8BitDo'

    @Property(str, notify=presenceChanged)
    def firmware(self):
        return self._info.get('firmware', '')

    @Property(bool, notify=presenceChanged)
    def wireless(self):
        return bool(self._info.get('wireless'))

    @Property(int, notify=batteryChanged)
    def battery(self):
        """Charge in percent, -1 = unknown (the cable connection does not report it)."""
        return self._info.get('battery', -1)

    @Property(bool, notify=batteryChanged)
    def charging(self):
        return bool(self._info.get('charging'))

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    @Property(str, notify=applyStatusChanged)
    def applyStatus(self):
        return self._status

    @Slot()
    def clearApplyStatus(self):
        self._set_status('')

    @Property('QVariantList', notify=profilesChanged)
    def profiles(self):
        if not self._image:
            return []
        return [{'index': i, 'exists': u2.exists(self._image, i),
                 'label': u2.name(self._image, i) or f'Profile {i + 1}'} for i in range(u2.PROFILES)]

    @Property(int, notify=profilesChanged)
    def selectedProfile(self):
        return self._profile

    @Property(int, notify=profilesChanged)
    def activeProfile(self):
        return u2.mode_and_slot(self._image)[1] if self._image else -1

    @Slot(int)
    def selectProfile(self, index):
        if index == self._profile or self._busy or not self._image \
                or not 0 <= index < u2.PROFILES or not u2.exists(self._image, index):
            return
        if self._pending:
            self._set_status('⚠ apply or discard your staged changes first')
            return
        self._profile = index
        self.profilesChanged.emit()
        self.settingsChanged.emit()

    @Property('QVariantMap', notify=settingsChanged)
    def settings(self):
        """Settings of the selected profile, staged edits included."""
        if not self._image:
            return {}
        out = u2.decode(self._image, self._profile)
        out['theme'] = self._theme_name()
        for i in range(u2.MACROS):
            out[f'macro_{i}'] = self._stored_macro(i)
        out.update(self._pending)
        return out

    def _stored_macro(self, index):
        macro = u2.decode(self._image, self._profile)[f'macro_{index}']
        if not macro:
            return {}
        del macro['count']
        return {**macro, 'steps': self._macros.get((self._profile, index), [])}

    def _theme_name(self):
        return next((n for n, i in THEMES if i == self._theme), 'Off')

    @Property('QVariantList', constant=True)
    def buttons(self):
        return list(u2.BUTTONS)

    @Property('QVariantList', constant=True)
    def targets(self):
        return list(u2.TARGETS)

    @Property('QVariantList', constant=True)
    def themes(self):
        return [n for n, _i in THEMES]

    @Property('QVariantList', constant=True)
    def motionOutputs(self):
        return list(u2.MOTION_OUTPUTS)

    @Property('QVariantList', constant=True)
    def motionTriggers(self):
        return list(u2.MOTION_TRIGGERS)

    @Property('QVariantList', constant=True)
    def macroButtons(self):
        return list(u2.MACRO_BUTTONS)

    @Property('QVariantList', constant=True)
    def macroKeys(self):
        return list(u2.MACRO_KEYS)

    # ---------------------------------------------------------------- pictures
    @Property(bool, notify=artChanged)
    def hasArt(self):
        """The pictures of the user's 8BitDo program were copied to this computer."""
        return self._has_art

    @Property(str, notify=presenceChanged)
    def finish(self):
        """Suffix of the photos in this controller's colour."""
        colour = self._info.get('colour', 1)
        finish = art.FINISHES[colour - 1] if 1 <= colour <= len(art.FINISHES) else ''
        return finish if all(os.path.isfile(art.path_of(v + finish)) for v in art.PHOTOS) else ''

    @Slot(str)
    def importArt(self, url):
        """Copy the pictures out of the program the user picked."""
        try:
            art.install(QUrl(url).toLocalFile() if url.startswith('file:') else url)
            self._set_status('✓ pictures installed')
        except (OSError, ValueError) as e:
            self._set_status(f'⚠ {e}')
        self._has_art = art.available()
        self.artChanged.emit()
        self.presenceChanged.emit()

    # ------------------------------------------------------------ live buttons
    @Property('QVariantMap', notify=liveChanged)
    def live(self):
        """{'pressed': [button], 'left': [x, y], 'right': [x, y]}, sticks -1..1."""
        return self._state

    @Slot(bool)
    def setLive(self, on):
        self._watch(on)

    def _watch(self, on):
        if on == (self._watching is not None) or (on and not self._node):
            return
        if not on:
            self._watching.set()
            self._watching = None
            self._on_live({'pressed': [], 'left': [0, 0], 'right': [0, 0]})
            return
        self._watching = stop = threading.Event()
        threading.Thread(target=self._watch_loop, args=(stop,), daemon=True).start()

    def _watch_loop(self, stop):
        last = None
        while not stop.is_set():
            try:
                with self._open() as dev:
                    while not stop.wait(0.02):
                        with self._io:
                            mask, *sticks = dev.keys()
                        axis = [round((v - 127.5) / 127.5, 1) if abs(v - 127.5) > 8 else 0 for v in sticks]
                        state = {'pressed': u2.pressed(mask), 'left': axis[:2], 'right': axis[2:]}
                        if state != last and not stop.is_set():
                            last = state
                            self._live.emit(state)
            except OSError:
                stop.wait(1)          # asleep or unplugged; the poll timer sorts it out

    def _on_live(self, state):
        self._state = state
        self.liveChanged.emit()

    @Property(int, notify=pendingChanged)
    def pendingCount(self):
        return len(self._pending)

    # ---------------------------------------------------------------- editing
    @Slot(str, 'QVariant')
    def stage(self, key, value):
        """Stage one setting; going back to the stored value unstages it."""
        self._stage({key: value})

    @Slot(str)
    def stageAllLights(self, color):
        self._stage({f'light_{i}': color for i in range(24)})

    @Slot('QVariantList', str)
    def stageLights(self, indexes, color):
        self._stage({f'light_{int(i)}': color for i in indexes})

    @Slot(int)
    def copyFrom(self, profile):
        """Stage every setting of another profile, except its name and macros."""
        if self._image and u2.exists(self._image, profile):
            self._stage_all(u2.decode(self._image, profile))

    @Slot()
    def stageDefaults(self):
        self._stage_all(u2.defaults())

    def _stage_all(self, values):
        self._stage({k: v for k, v in values.items() if k != 'name' and not k.startswith('macro_')
                     and not str(v).startswith('0x')})

    def _stage(self, changes):
        if self._busy or not self._image:
            return
        for key, value in changes.items():
            self._stage_one(key, value)
        self.settingsChanged.emit()
        self.pendingChanged.emit()

    def _stage_one(self, key, value):
        if hasattr(value, 'toVariant'):       # a JS array arrives as QJSValue
            value = value.toVariant()
        if isinstance(value, (list, tuple)):
            value = [round(v) for v in value]
        elif isinstance(value, float):
            value = round(value)
        if key.startswith('macro_'):
            value = self._clean_macro(value)
        if key == 'theme':
            if value not in [n for n, _i in THEMES]:
                return
            stored = self._theme_name()
        else:
            try:
                # staged macros count too: two of them may not share a button
                others = {k: v for k, v in self._pending.items() if k.startswith('macro_') and k != key}
                u2.encode(self._image, self._profile, {**others, key: value} if key.startswith('macro_')
                          else {key: value})
                if key.startswith('macro_') and value:
                    u2.encode_steps(value['steps'])
            except (ValueError, TypeError, KeyError) as e:
                self._set_status(f'⚠ {e}')
                return
            stored = (self._stored_macro(int(key[6:])) if key.startswith('macro_')
                      else u2.decode(self._image, self._profile)[key])
        if value == stored:
            self._pending.pop(key, None)
        else:
            self._pending[key] = value

    @staticmethod
    def _clean_macro(value):
        """A macro as it comes from QML (floats, extra keys) in its stored shape."""
        if not value:
            return {}
        return {'name': str(value['name']).strip(), 'button': str(value['button']),
                'pause': round(value['pause']), 'repeats': round(value['repeats']),
                'steps': [{'ms': round(s['ms']), 'keys': [k for k in u2.MACRO_KEYS if k in s['keys']],
                           'ls': str(s['ls']), 'rs': str(s['rs'])} for s in value['steps']]}

    @Slot()
    def discard(self):
        if not self._busy:
            self._pending = {}
            self.settingsChanged.emit()
            self.pendingChanged.emit()
            self.refresh()            # pick up whatever changed on the controller

    @Slot()
    def apply(self):
        if not self._pending or self._busy:
            return
        changes, profile, shown = dict(self._pending), self._profile, self._image
        theme = changes.pop('theme', None)

        steps = {(profile, int(k[6:])): v['steps'] for k, v in changes.items()
                 if k.startswith('macro_') and v}

        def work():
            with self._open() as dev:
                info, old = self._reach(dev)
                if not u2.same_settings(old, shown):
                    raise protocol.ProtocolError(
                        'the controller was changed elsewhere; discard to load its current settings')
                new = u2.encode(old, profile, changes)
                return self._write(dev, info, old, new, steps,
                                   None if theme is None else dict(THEMES)[theme])
        self._start(work, 'Saving to the controller…')

    def _reach(self, dev):
        info = dev.identify()
        if info['model'] is None or not info['linked']:
            raise protocol.ProtocolError('the controller is not reachable; switch it on')
        image = dev.read_image(u2.SIZE)
        u2.check(image)
        return info, image

    def _write(self, dev, info, old, new, steps, theme):
        """Back up, then write macro steps, settings and light effect, in that order:
        a macro only becomes active with the settings that point at it."""
        stored = self._macros
        steps = {k: v for k, v in steps.items() if v != stored.get(k)}
        save_backup(old, stored, dev.theme())
        if steps:
            dev.set_reports(False)
            try:
                write_macros(dev, steps, stored)
            finally:
                dev.set_reports(True)
        try:
            now = write_settings(dev, old, new)
        except OSError:
            write_macros(dev, {k: stored[k] for k in steps if k in stored}, {})
            raise
        if theme is not None:
            dev.set_theme(theme)
        return self._loaded(dev, info, now, applied=True)

    # ---------------------------------------------------------------- backups
    @Property('QVariantList', notify=settingsChanged)
    def backups(self):
        """[{'file', 'label'}], newest first."""
        out = []
        try:
            names = os.listdir(backup_dir())
        except OSError:
            return out
        for name in sorted(names, reverse=True):
            try:
                when = time.strptime(name, 'ultimate2-%Y%m%d-%H%M%S.bin')
                with open(os.path.join(backup_dir(), name), 'rb') as fh:
                    image = fh.read(u2.SIZE)
                u2.check(image)
            except (OSError, ValueError):
                continue
            out.append({'file': name, 'label': time.strftime('%d/%m/%Y %H:%M:%S', when),
                        'profiles': ', '.join(u2.name(image, i) or f'Profile {i + 1}'
                                              for i in range(u2.PROFILES) if u2.exists(image, i))})
        return out

    @Slot()
    def backUp(self):
        if self._image and not self._busy:
            try:
                save_backup(self._image, self._macros, self._theme)
                self._set_status('✓ backup saved')
            except OSError as e:
                self._set_status(f'⚠ {e}')
            self.settingsChanged.emit()

    @Slot(str)
    def restore(self, name):
        """Put a backup back on the controller, all profiles. The current settings
        are backed up first, so a restore can itself be undone."""
        if self._busy or not self._image:
            return

        def work():
            image, steps, theme = load_backup(name)
            with self._open() as dev:
                info, old = self._reach(dev)
                return self._write(dev, info, old, u2.restored(old, image), steps, theme)
        self._start(work, 'Saving to the controller…')
