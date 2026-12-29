"""Ultimate 2 settings image: 1592 bytes, three profiles. Pure codec, no I/O.

The image is a header followed by one array of three records per block:

  0    u32 flag[3], u32 crc (unused, 0xFFFFFFFF), u16 mode, u16 current profile
  20   name        32   UTF-16BE
  116  rumble      12   (Switch mode only; not exposed)
  152  sticks       8   flag, (start, end) x2      0..128
  176  triggers     8   flag, (start, end) x2      0..255
  200  features     8   flag, bitmask
  224  keys        92   flag, u32 x22 (one output mask per physical button)
  500  macros     216   flag, count, 4 x (name, mode, steps, area, button, repeats, pause)
  1148 vibration    8   flag, (start, end) x2      1..100
  1172 motion      12   flag, button mask, trigger, sensitivity, compensation, output
  1208 dynamic     12   flag, colour, background
  1244 hotwheel    16   flag, colour, background, speed
  1292 single     100   flag, 24 colours

A record whose flag is not ENABLED holds no data: it decodes to the defaults, and
the first edit writes the whole default record. Unknown bytes are always kept.
"""
import struct

SIZE = 1592
PROFILES = 3
ENABLED, DISABLED = 0x20200911, 0x20190000
XINPUT_MODE = 3

# physical button -> index in the key table
BUTTONS = ('A', 'B', 'X', 'Y', 'LB', 'RB', 'LT', 'RT', 'L3', 'R3', 'View', 'Menu',
           'Star', 'Home', 'Up', 'Down', 'Left', 'Right', 'PR', 'PL', 'L4', 'R4')
TARGETS = {'None': 0, 'A': 0x2000, 'B': 0x1000, 'X': 0x10, 'Y': 0x20, 'LB': 0x400, 'RB': 0x800,
           'LT': 0x4000, 'RT': 0x8000, 'L3': 0x2, 'R3': 0x4, 'View': 0x8, 'Menu': 0x1,
           'Star': 0x10000, 'Home': 0x20000, 'Up': 0x200, 'Down': 0x100, 'Left': 0x80, 'Right': 0x40}
_TARGET_NAMES = {v: k for k, v in TARGETS.items()}
# every physical button in the live report and as a macro trigger
PRESSED = {**{k: v for k, v in TARGETS.items() if v},
           'PR': 0x2000000, 'PL': 0x4000000, 'L4': 0x200000, 'R4': 0x40000000}
MACRO_BUTTONS = tuple(b for b in BUTTONS if b != 'Home')
MACRO_KEYS = tuple(b for b in BUTTONS[:12]) + ('Up', 'Down', 'Left', 'Right')
MACROS, MAX_STEPS, STEP = 4, 200, 10
# stick directions as (x, y); y grows downwards
DIRECTIONS = {'': (0x7F, 0x7F), 'N': (0x7F, 0), 'S': (0x7F, 0xFF), 'W': (0, 0x7F), 'E': (0xFF, 0x7F),
              'NW': (0, 0), 'NE': (0xFF, 0), 'SW': (0, 0xFF), 'SE': (0xFF, 0xFF)}

FEATURES = {'invert_lx': 0x1, 'invert_ly': 0x2, 'invert_rx': 0x4, 'invert_ry': 0x8,
            'swap_sticks': 0x10, 'swap_triggers': 0x80, 'swap_dpad': 0x100}
MOTION_OUTPUTS = ('Off', 'Right stick', 'Left stick')
MOTION_TRIGGERS = ('Off', 'Hold', 'Press')

BLOCKS = {  # name: (offset of profile 1's record, record size)
    'name': (20, 32),
    'sticks': (152, 8), 'triggers': (176, 8), 'features': (200, 8), 'keys': (224, 92),
    'macros': (500, 216), 'vibration': (1148, 8), 'motion': (1172, 12), 'dynamic': (1208, 12),
    'hotwheel': (1244, 16), 'single': (1292, 100),
}
_NO_MACRO = bytes(32) + bytes((XINPUT_MODE,)) + bytes(19)
_DEFAULTS = {
    'name': bytes(32),
    'macros': struct.pack('<II', ENABLED, 0) + _NO_MACRO * MACROS,
    'sticks': struct.pack('<I4B', ENABLED, 17, 128, 17, 128),
    'triggers': struct.pack('<I4B', ENABLED, 0, 255, 0, 255),
    'features': struct.pack('<II', ENABLED, 0),
    'keys': struct.pack('<I22I', ENABLED, *[TARGETS.get(b, 0) for b in BUTTONS]),
    'vibration': struct.pack('<I4B', ENABLED, 1, 100, 1, 100),
    'motion': struct.pack('<II4B', DISABLED, 0, 0, 10, 40, 0),
    'dynamic': struct.pack('<III', ENABLED, 0x260032, 0x084E50),
    'hotwheel': struct.pack('<IIII', ENABLED, 0xCC6200, 0xCC0000, 7),
    'single': struct.pack('<I24I', ENABLED, *[0x7E3200] * 24),
}
# pair settings: key -> (block, byte offset, lowest, highest, minimum distance)
PAIRS = {
    'stick_l': ('sticks', 4, 0, 128, 1), 'stick_r': ('sticks', 6, 0, 128, 1),
    'trigger_l': ('triggers', 4, 0, 255, 1), 'trigger_r': ('triggers', 6, 0, 255, 1),
    'vibration_l': ('vibration', 4, 1, 100, 9), 'vibration_r': ('vibration', 6, 1, 100, 9),
}
COLORS = {'dynamic_color': ('dynamic', 4), 'dynamic_bg': ('dynamic', 8),
          'hotwheel_color': ('hotwheel', 4), 'hotwheel_bg': ('hotwheel', 8)}
COLORS.update({f'light_{i}': ('single', 4 + 4 * i) for i in range(24)})
_NUMBERS = {  # key -> (block, byte offset, lowest, highest)
    'hotwheel_speed': ('hotwheel', 12, 1, 15), 'motion_sensitivity': ('motion', 9, 1, 10),
    'motion_compensation': ('motion', 10, 0, 100),
}


def check(image):
    """Raise ValueError unless this is an image we understand well enough to edit."""
    if len(image) != SIZE:
        raise ValueError(f'expected {SIZE} bytes, got {len(image)}')
    mode, slot = struct.unpack_from('<HH', image, 16)
    if mode != XINPUT_MODE:
        raise ValueError('only X-input mode is supported; switch the controller to X-input')
    if slot >= PROFILES or not any(exists(image, p) for p in range(PROFILES)):
        raise ValueError('the controller returned settings in an unknown format')


def mode_and_slot(image):
    return struct.unpack_from('<HH', image, 16)


def exists(image, profile):
    return struct.unpack_from('<I', image, 4 * profile)[0] == ENABLED


def name(image, profile):
    return _text(image[20 + 32 * profile:52 + 32 * profile])


def _text(raw):
    return bytes(raw).decode('utf-16-be', 'replace').split('\0')[0].strip()


def _name_bytes(text):
    raw = str(text).strip().encode('utf-16-be')
    if len(raw) > 32 or '\0' in str(text):
        raise ValueError('names can have at most 16 characters')
    return raw.ljust(32, b'\0')


def _span(block, profile):
    start, size = BLOCKS[block]
    return start + size * profile, size


def _record(image, block, profile):
    at, size = _span(block, profile)
    raw = bytes(image[at:at + size])
    if block == 'name':
        return raw
    enabled = struct.unpack_from('<I', raw)[0] == ENABLED
    # Motion uses its flag as the on/off switch, so its data is valid either way.
    if enabled or (block == 'motion' and struct.unpack_from('<I', raw)[0] == DISABLED):
        return raw
    return _DEFAULTS[block]


def decode(image, profile):
    """{setting: value}. Colours are '#rrggbb'; an output this module has no name
    for (a macro, a combination) is shown as '0x…' and survives unless replaced."""
    rec = {b: _record(image, b, profile) for b in BLOCKS}
    out = {k: [rec[b][at], rec[b][at + 1]] for k, (b, at, *_r) in PAIRS.items()}
    out.update({k: f'#{struct.unpack_from("<I", rec[b], at)[0] & 0xFFFFFF:06x}'
                for k, (b, at) in COLORS.items()})
    out.update({k: rec[b][at] for k, (b, at, *_r) in _NUMBERS.items()})
    bits = struct.unpack_from('<I', rec['features'], 4)[0]
    out.update({k: bool(bits & bit) for k, bit in FEATURES.items()})
    for i, button in enumerate(BUTTONS):
        mask = struct.unpack_from('<I', rec['keys'], 4 + 4 * i)[0]
        out['key_' + button] = _TARGET_NAMES.get(mask, f'0x{mask:x}')
    flag, mask, trigger, _sens, _comp, output = struct.unpack('<II4B', rec['motion'])
    out['motion_output'] = MOTION_OUTPUTS[output] if flag == ENABLED and output < 3 else 'Off'
    out['motion_trigger'] = MOTION_TRIGGERS[trigger] if trigger < 3 else 'Off'
    out['motion_button'] = _TARGET_NAMES.get(mask, f'0x{mask:x}')
    out['name'] = _text(rec['name'])
    for i in range(MACROS):
        out[f'macro_{i}'] = _macro_record(rec['macros'], i)
    return out


def _macro_record(rec, index):
    """A macro's settings without its steps, or {} for an unused slot."""
    label, mode, _special, count, _area, mask, repeats, pause = struct.unpack_from(
        '<32sBBHH2xIII', rec, 8 + 52 * index)
    button = next((b for b in MACRO_BUTTONS if PRESSED[b] == mask), '')
    if not button or not 0 < count <= MAX_STEPS or mode != XINPUT_MODE:
        return {}
    return {'name': _text(label), 'button': button, 'count': count, 'pause': pause,
            'repeats': 0 if repeats == 0xFFFFFFFF else repeats}


def decode_steps(raw):
    """[{'ms', 'keys', 'ls', 'rs'}]. A stick position that is not one of the eight
    directions is kept as 'x,y'."""
    out = []
    names = {v: k for k, v in DIRECTIONS.items()}
    for ms, keys, triggers, *sticks in struct.iter_unpack('<HHH4B', raw):
        mask = keys | (0x4000 if triggers >> 8 else 0) | (0x8000 if triggers & 0xFF else 0)
        left, right = tuple(sticks[:2]), tuple(sticks[2:])
        out.append({'ms': ms, 'keys': [k for k in MACRO_KEYS if mask & PRESSED[k]],
                    'ls': names.get(left, '%d,%d' % left), 'rs': names.get(right, '%d,%d' % right)})
    return out


def _stick(value):
    if value in DIRECTIONS:
        return DIRECTIONS[value]
    x, y = (int(v) for v in str(value).split(','))
    return x, y


def encode_steps(steps):
    if not 0 < len(steps) <= MAX_STEPS:
        raise ValueError(f'a macro needs 1 to {MAX_STEPS} steps')
    out = b''
    for step in steps:
        ms, keys = round(step['ms']), step['keys']
        if not 0 <= ms <= 0xFFFF:
            raise ValueError('a step lasts from 0 to 65535 ms')
        if any(k not in MACRO_KEYS for k in keys):
            raise ValueError('a macro cannot press that button')
        mask = sum(PRESSED[k] for k in set(keys))
        triggers = (0xFF00 if 'LT' in keys else 0) | (0xFF if 'RT' in keys else 0)
        out += struct.pack('<HHH4B', ms, mask, triggers, *_stick(step['ls']), *_stick(step['rs']))
    return out


def _put_macro(rec, index, macro):
    raw = _NO_MACRO
    if macro:
        count, pause, repeats = len(macro['steps']), int(macro['pause']), int(macro['repeats'])
        if macro['button'] not in MACRO_BUTTONS:
            raise ValueError('choose the button that starts the macro')
        if not 0 < count <= MAX_STEPS or not 0 <= pause <= 0xFFFF or not 0 <= repeats <= 0xFFFF:
            raise ValueError('macro value out of range')
        raw = struct.pack('<32sBBHH2xIII', _name_bytes(macro['name']), XINPUT_MODE, 0, count,
                          index * 4096, PRESSED[macro['button']], repeats or 0xFFFFFFFF, pause)
    rec[8 + 52 * index:60 + 52 * index] = raw
    slots = [struct.unpack_from('<34xH4xI', rec, 8 + 52 * i) for i in range(MACROS)]
    active = [mask for count, mask in slots if count]
    if len(active) != len(set(active)):
        raise ValueError('two macros cannot start with the same button')
    rec[4] = len(active)


def pressed(mask):
    return [b for b, bit in PRESSED.items() if mask & bit]


def restored(current, backup):
    """`current` with every setting of every profile taken from `backup`."""
    check(backup)
    if current[:12] != backup[:12]:
        raise ValueError('this backup has a different set of profiles')
    out = bytearray(current)
    for start, size in BLOCKS.values():
        out[start:start + PROFILES * size] = backup[start:start + PROFILES * size]
    return bytes(out)


def defaults():
    """Settings of a profile nobody touched, without its name and macros."""
    blank = bytearray(SIZE)
    struct.pack_into('<I', blank, 0, ENABLED)
    out = decode(blank, 0)
    return {k: v for k, v in out.items() if k != 'name' and not k.startswith('macro_')}


def _put(rec, fmt, at, value):
    struct.pack_into('<' + fmt, rec, at, value)


def encode(image, profile, changes):
    """A new image with `changes` ({setting: value}) applied to one profile.
    Raises ValueError for an unknown setting or an out-of-range value."""
    if not exists(image, profile):
        raise ValueError(f'profile {profile + 1} is empty on the controller')
    out = bytearray(image)
    records = {}

    def record(block):
        if block not in records:
            records[block] = bytearray(_record(out, block, profile))
        return records[block]

    for key, value in changes.items():
        if key in PAIRS:
            block, at, low, high, gap = PAIRS[key]
            start, end = (int(v) for v in value)
            if not low <= start <= end - gap <= high - gap:
                raise ValueError(f'{key}: {start}..{end} is out of range')
            record(block)[at:at + 2] = bytes((start, end))
        elif key in COLORS:
            block, at = COLORS[key]
            text = str(value).lstrip('#')
            if len(text) != 6:
                raise ValueError(f'{key}: {value!r} is not #rrggbb')
            _put(record(block), 'I', at, int(text, 16))
        elif key in _NUMBERS:
            block, at, low, high = _NUMBERS[key]
            if not low <= int(value) <= high:
                raise ValueError(f'{key}: {value} is out of range')
            record(block)[at] = int(value)
        elif key in FEATURES:
            rec = record('features')
            bits = struct.unpack_from('<I', rec, 4)[0]
            _put(rec, 'I', 4, bits | FEATURES[key] if value else bits & ~FEATURES[key])
        elif key.startswith('key_') and key[4:] in BUTTONS and value in TARGETS:
            _put(record('keys'), 'I', 4 + 4 * BUTTONS.index(key[4:]), TARGETS[value])
        elif key == 'name':
            record('name')[:] = _name_bytes(value)
        elif key.startswith('macro_') and key[6:] in map(str, range(MACROS)):
            _put_macro(record('macros'), int(key[6:]), value)
        elif key == 'motion_output' and value in MOTION_OUTPUTS:
            _put(record('motion'), 'I', 0, DISABLED if value == 'Off' else ENABLED)
            record('motion')[11] = MOTION_OUTPUTS.index(value)
        elif key == 'motion_trigger' and value in MOTION_TRIGGERS:
            record('motion')[8] = MOTION_TRIGGERS.index(value)
        elif key == 'motion_button' and value in TARGETS:
            _put(record('motion'), 'I', 4, TARGETS[value])
        else:
            raise ValueError(f'cannot set {key} to {value!r}')
    for block, rec in records.items():
        at, size = _span(block, profile)
        out[at:at + size] = rec
    return bytes(out)


def changed_ranges(old, new):
    """[(start, end)] to write: the whole record of each changed block, except the
    key table, which goes one button at a time (both as the original app does).
    Refuses a difference anywhere else, which could only be a bug here."""
    ranges, covered = [], bytearray(old)
    for block, (_start, size) in BLOCKS.items():
        step = 4 if block == 'keys' else size
        for profile in range(PROFILES):
            base = _span(block, profile)[0]
            for at in range(base, base + size, step):
                if old[at:at + step] != new[at:at + step]:
                    ranges.append((at, at + step))
                    covered[at:at + step] = new[at:at + step]
    if bytes(covered) != bytes(new):
        raise ValueError('refusing to write outside the known settings')
    return sorted(ranges)


def same_settings(a, b):
    """Equal apart from the header, whose current-profile field the pad's own
    profile button can change at any moment."""
    return len(a) == len(b) and a[:12] == b[:12] and a[20:] == b[20:]
