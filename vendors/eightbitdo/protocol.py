"""8BitDo vendor channel: discovery, framing and the settings-image transfer.

Output report 0x81 and input report 0x02, 64 bytes each including the id, on the
interface whose report descriptor starts with usage page 0xFF7A.

  out  81 04 | cmd:u16 sub:u16 len:u16 crc:u16 total:u32 offset:u32 | data[45]
  in   02 04 | 04 00 cmd:u16   len:u16 crc:u16 total:u32 offset:u32 | data[45]

All little-endian. `crc` is CRC-16/MODBUS over the outgoing data. A reply only
echoes the request's value, so it says nothing about the data that came back.
"""
import glob
import os
import struct
import time

VID = 0x2DC8
PID_XINPUT = 0x310B         # generic id; the real model is in the identify reply
PID_ULTIMATE2 = 0x6012
PID_ULTIMATE2_RX = 0x6013   # the Ultimate 2's 2.4G receiver
USB_PIDS = (PID_XINPUT, PID_ULTIMATE2)
MODELS = {PID_ULTIMATE2: '8BitDo Ultimate 2', PID_ULTIMATE2_RX: '8BitDo Ultimate 2'}

CHUNK = 45
CMD_WRITE, CMD_READ, CMD_KEYS, CMD_COMMIT, CMD_REPORTS = 0x01, 0x02, 0x03, 0x06, 0x07
CMD_SET_THEME, CMD_GET_THEME = 0x40, 0x41
CMD_IDENTIFY, CMD_LINKED, CMD_PAD_VERSION = 0x100, 0x120, 0x121
CMD_MACRO_READ, CMD_MACRO_WRITE, CMD_MACRO_ERASE = 0x102, 0x103, 0x104
_COMMIT_SUB = 0x123
MACRO_AREA = 4096           # flash reserved for each macro's steps


class ProtocolError(OSError):
    """The controller did not answer, or answered something unexpected."""


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def packet(cmd, sub=0, data=b'', length=None, total=0, offset=0):
    """One 64-byte output report. A read passes `length` (the bytes still wanted)
    and no data; the CRC then covers that many zeros, as the original does."""
    length = min(len(data) if length is None else length, CHUNK)
    data = bytes(data[:length]).ljust(length, b'\0')
    head = struct.pack('<HHHHII', cmd, sub, length, crc16(data), total, offset)
    return (b'\x81\x04' + head + data).ljust(64, b'\0')


def battery_level(byte):
    """(percent, charging): top bit = charging, the rest = percent, the encoding
    this controller also uses in its own gamepad reports. (-1, False) = unknown."""
    percent = byte & 0x7F
    return (percent, bool(byte & 0x80)) if 0 < percent <= 100 else (-1, False)


def find_nodes():
    """/dev/hidrawN paths of connected 8BitDo configuration interfaces."""
    found = []
    for path in glob.glob('/sys/class/hidraw/hidraw*'):
        try:
            with open(os.path.join(path, 'device', 'uevent')) as fh:
                ids = next((ln.split('=', 1)[1].strip().split(':') for ln in fh
                            if ln.startswith('HID_ID=')), None)
            with open(os.path.join(path, 'device', 'report_descriptor'), 'rb') as fh:
                usage = fh.read(3)
        except OSError:
            continue
        if (ids and len(ids) == 3 and int(ids[1], 16) == VID
                and int(ids[2], 16) in USB_PIDS and usage == b'\x06\x7a\xff'):
            found.append('/dev/' + os.path.basename(path))
    return sorted(found)


class Device:
    """An open configuration channel. `hid_device` needs write(bytes) and
    read(size, timeout_ms=...), i.e. a hidcompat device or a test double."""

    REPLY_TIMEOUT = 0.5
    RETRIES = 5

    def __init__(self, hid_device, sleep=time.sleep):
        self._hid = hid_device
        self._sleep = sleep

    @classmethod
    def open(cls, node):
        import hidcompat as hid
        dev = hid.device()
        dev.open_path(node.encode())
        return cls(dev)

    def close(self):
        self._hid.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    # --- one exchange ------------------------------------------------------
    def _receive(self, cmd, timeout):
        """The next reply to `cmd`; reports for anything else are skipped."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            raw = bytes(self._hid.read(64, timeout_ms=50) or b'')
            if (len(raw) >= 18 and raw[:2] == b'\x02\x04'
                    and struct.unpack_from('<HH', raw, 2) == (4, cmd)):
                return raw
        return None

    def _exchange(self, cmd, accept=lambda raw: True, raw_packet=None, **fields):
        for _ in range(self.RETRIES):
            self._hid.write(raw_packet or packet(cmd, **fields))
            raw = self._receive(cmd, self.REPLY_TIMEOUT)
            if raw is not None and accept(raw):
                return raw
        raise ProtocolError(f'no valid reply to command 0x{cmd:02x}')

    # --- queries -----------------------------------------------------------
    def identify(self):
        """{'pid', 'model', 'firmware', 'wireless', 'linked', 'battery', 'charging'};
        model None = unsupported, battery -1 = unknown (always so by cable)."""
        raw = self._exchange(CMD_IDENTIFY)
        version, pid = struct.unpack_from('<H', raw, 18)[0], struct.unpack_from('<H', raw, 22)[0]
        info = {'pid': pid, 'model': MODELS.get(pid), 'firmware': f'{version / 100:.2f}',
                'wireless': pid == PID_ULTIMATE2_RX, 'linked': True, 'colour': 1,
                'battery': -1, 'charging': False}
        if info['wireless']:
            info['linked'] = self._exchange(CMD_LINKED)[18] == 1
            if info['linked']:
                # the pad behind the receiver: battery first, then its version
                raw = self._exchange(CMD_PAD_VERSION, length=6)
                info['battery'], info['charging'] = battery_level(raw[18])
                info['firmware'] = f"{struct.unpack_from('<H', raw, 19)[0] / 100:.2f}"
                info['colour'] = raw[23]
        return info

    def battery(self):
        """(percent, charging) of the pad behind the receiver."""
        return battery_level(self._exchange(CMD_PAD_VERSION, length=6)[18])

    def theme(self):
        return self._exchange(CMD_GET_THEME)[18]

    # --- settings image ----------------------------------------------------
    def keys(self):
        """Live state: (button mask, left x, left y, right x, right y)."""
        return struct.unpack_from('<I4B', self._exchange(CMD_KEYS, sub=_COMMIT_SUB), 18)

    def read_image(self, size):
        return self._read(CMD_READ, 0, 0, size)

    def _read(self, cmd, sub, base, size):
        out = bytearray()
        while len(out) < size:
            at = len(out)

            def fits(raw, at=at):
                length, _crc, total, offset = struct.unpack_from('<HHII', raw, 6)
                return (0 < length <= min(CHUNK, size - at) and total == size
                        and offset == base + at and len(raw) >= 18 + length)
            raw = self._exchange(cmd, accept=fits, sub=sub, length=size - at, total=size,
                                 offset=base + at)
            out += raw[18:18 + struct.unpack_from('<H', raw, 6)[0]]
        return bytes(out)

    def set_reports(self, on):
        """Pause/resume the pad's own reports around a write. Has no reply."""
        self._hid.write(packet(CMD_REPORTS, sub=1 if on else 0))
        self._sleep(0.03)

    def write_ranges(self, image, ranges):
        """Write image[start:end] for each range, then commit once."""
        for start, end in ranges:
            for at in range(start, end, CHUNK):
                piece = image[at:min(at + CHUNK, end)]
                self._exchange(CMD_WRITE, data=piece, total=len(image), offset=at)
                self._sleep(0.01)
        self._commit()

    def _commit(self):
        self._sleep(0.1)
        self._hid.write(packet(CMD_COMMIT, sub=_COMMIT_SUB))
        if self._receive(CMD_COMMIT, 3.0) is None:
            raise ProtocolError('the controller did not confirm the save')

    # --- macro steps, kept outside the settings image ------------------------
    def read_macro(self, mode, profile, index, size):
        return self._read(CMD_MACRO_READ, mode << 8 | profile, index * MACRO_AREA, size)

    def write_macro(self, mode, profile, index, data):
        """Erase one macro's area and write its steps, then read them back."""
        if not 0 < len(data) <= MACRO_AREA:
            raise ValueError('macro size out of range')
        sub, base = mode << 8 | profile, index * MACRO_AREA
        erase = b'\x81\x04' + struct.pack('<HHHHII', CMD_MACRO_ERASE, sub, MACRO_AREA, 0, 0, base)
        self._exchange(CMD_MACRO_ERASE, raw_packet=erase.ljust(64, b'\0'))
        padded = data.ljust(-(-len(data) // 32) * 32, b'\0')     # the pad takes 32-byte rows
        for at in range(0, len(padded), CHUNK):
            self._exchange(CMD_MACRO_WRITE, sub=sub, data=padded[at:at + CHUNK],
                           total=base + len(padded), offset=base + at)
            self._sleep(0.01)
        self._commit()
        if self.read_macro(mode, profile, index, len(data)) != data:
            raise ProtocolError('the macro read back differently')

    def set_theme(self, index):
        self._exchange(CMD_SET_THEME, sub=index)
