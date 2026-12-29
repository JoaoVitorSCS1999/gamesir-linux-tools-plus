"""Pictures from the user's own copy of 8BitDo Ultimate Software V2.

Deadband ships none of them: they belong to 8BitDo. When the user points at the
program, the files listed in WANTED are copied from it into Deadband's data folder;
without them the pages fall back to Deadband's own drawing.

The program is one .NET executable. Its pictures sit in a .resources table
(magic 0xBEEFCACE), whose layout is documented by Microsoft's ResourceReader.
"""
import mmap
import os
import struct

MAGIC = struct.pack('<I', 0xBEEFCACE)
STREAM = 0x21                       # type code of a stored file
MAX_PICTURE = 8 << 20
PHOTOS = {'front': 'mapping/ultimate2_mapping', 'back': 'mapping/back_ultimate2_1',
          'top': 'trigger/ultimate2_trigger'}
FINISHES = ('', '_mm', '_xt', '_lt')          # controller colour 1, 2, 3, 4
ICONS = {  # button or key -> icon in the original's button list
    'A': 'a', 'B': 'b', 'X': 'x', 'Y': 'y', 'LB': 'l1', 'RB': 'r1', 'LT': 'l2', 'RT': 'r2',
    'L3': 'l3', 'R3': 'r3', 'View': 'select', 'Menu': 'start', 'Star': 'share', 'Home': 'home',
    'Up': 'up', 'Down': 'down', 'Left': 'left', 'Right': 'right', 'None': 'null',
    'PL': 'pl', 'PR': 'pr', 'L4': 'l4', 'R4': 'r4'}
TABS = {'Buttons': 'mapping', 'Sticks': 'stick', 'Triggers': 'trigger', 'Vibration': 'vibration',
        'Motion': 'axis', 'Lights': 'led', 'Macros': 'macro'}

# local file name -> name inside the program
WANTED = {f'{view}{finish}': f'resource/{path}{finish}.png'
          for view, path in PHOTOS.items() for finish in FINISHES}
WANTED.update({f'key_{k}': f'resource/mapping/setmapping/settingmapping_{v}_enter.png' for k, v in ICONS.items()})
WANTED.update({f'tab_{k}': f'resource/menu/{v}_selection.png' for k, v in TABS.items()})

WANTED['glow'] = 'resource/vibration/vibration_highlight_5.png'


def folder():
    base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    return os.path.join(base, 'deadband', '8bitdo', 'art')


def path_of(name):
    """Local path of a picture, or '' for a name that is not one of ours."""
    return os.path.join(folder(), name + '.png') if name in WANTED else ''


def available():
    return all(os.path.isfile(path_of(name)) for name in WANTED if not name.endswith(FINISHES[1:]))


class _Reader:
    def __init__(self, data, at):
        self.data, self.at = data, at

    def ints(self, count=1):
        out = struct.unpack_from(f'<{count}i', self.data, self.at)
        self.at += 4 * count
        return out

    def packed(self):
        """7-bit encoded length."""
        value = shift = 0
        while shift < 35:
            byte = self.data[self.at]
            self.at += 1
            value |= (byte & 0x7F) << shift
            if byte < 0x80:
                return value
            shift += 7
        raise ValueError('bad length')

    def blob(self, size):
        if not 0 <= size <= MAX_PICTURE or self.at + size > len(self.data):
            raise ValueError('bad size')
        self.at += size
        return self.data[self.at - size:self.at]


def _table(data, start):
    """{name: position of its data} of the .resources table at `start`."""
    r = _Reader(data, start + 4)
    _version, skip = r.ints(2)
    r.blob(skip)
    _version, count, types = r.ints(3)
    if not 0 < count < 100_000 or not 0 <= types < 1000:
        raise ValueError('not a resource table')
    for _ in range(types):
        r.blob(r.packed())
    r.at += -(r.at - start) % 8
    r.at += 4 * count                                   # name hashes
    positions = r.ints(count)
    values = start + r.ints()[0]
    names = r.at
    out = {}
    for position in positions:
        r.at = names + position
        name = bytes(r.blob(r.packed())).decode('utf-16-le')
        out[name.lower()] = values + r.ints()[0]
    return out


def extract(program):
    """{local name: PNG bytes} for every wanted picture found in `program`."""
    with open(program, 'rb') as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as data:
        marker = data.find(WANTED['front'].encode('utf-16-le'))
        start = data.rfind(MAGIC, 0, marker) if marker > 0 else -1
        if start < 0:
            raise ValueError('this is not 8BitDo Ultimate Software V2')
        try:
            table = _table(data, start)
            out = {}
            for local, inside in WANTED.items():
                if inside in table:
                    r = _Reader(data, table[inside])
                    if r.packed() == STREAM:
                        picture = bytes(r.blob(r.ints()[0]))
                        if picture.startswith(b'\x89PNG\r\n\x1a\n'):
                            out[local] = picture
        except (struct.error, IndexError, UnicodeDecodeError) as e:
            raise ValueError('the pictures in this version could not be read') from e
    return out


def install(program):
    """Copy the pictures out of `program`. Returns how many were saved."""
    if os.path.isdir(program):
        program = next((os.path.join(program, f) for f in sorted(os.listdir(program))
                        if f.lower().startswith('8bitdo ultimate') and f.lower().endswith('.exe')), program)
    pictures = extract(program)
    os.makedirs(folder(), exist_ok=True)
    for name, picture in pictures.items():
        with open(path_of(name), 'wb') as fh:
            fh.write(picture)
    if not available():
        raise ValueError('some pictures are missing in this version of the program')
    return len(pictures)
