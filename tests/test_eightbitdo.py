"""8BitDo Ultimate 2: framing, codec and the verified write. No hardware."""
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from vendors.eightbitdo import protocol as p, ultimate2 as u2


def image(names=('One', 'Two', 'Three')):
    out = bytearray(u2.SIZE)
    struct.pack_into('<4I2H', out, 0, u2.ENABLED, u2.ENABLED, u2.ENABLED, 0xFFFFFFFF, 3, 0)
    for i, name in enumerate(names):
        for block, (start, size) in u2.BLOCKS.items():
            out[start + size * i:start + size * (i + 1)] = u2._DEFAULTS[block]
        out[20 + 32 * i:20 + 32 * i + 2 * len(name)] = name.encode('utf-16-be')
    return bytes(out)


class FakePad:
    """Speaks the controller's side of the protocol over an in-memory image."""

    def __init__(self, data, linked=True):
        self.flash, self.ram = bytearray(data), bytearray(data)
        self.theme, self.linked, self.replies, self.log = 5, linked, [], []
        self.lose = self.corrupt = 0
        self.macros, self.held, self.battery = {}, (0, 0x80, 0x7F, 0x80, 0x7F), 100

    def write(self, raw):
        raw = bytes(raw)
        assert len(raw) == 64 and raw[:2] == b'\x81\x04'
        cmd, sub, length, crc, total, offset = struct.unpack_from('<HHHHII', raw, 2)
        data = raw[18:18 + length]
        self.log.append(cmd)
        assert crc == p.crc16(data) or cmd == p.CMD_MACRO_ERASE
        if self.lose:
            self.lose -= 1
            return 64
        out = b''
        if cmd == p.CMD_IDENTIFY:
            out = struct.pack('<HHH', 106, 0, p.PID_ULTIMATE2_RX)
        elif cmd == p.CMD_LINKED:
            out = bytes([self.linked])
        elif cmd == p.CMD_PAD_VERSION:
            out = bytes((self.battery, 110, 0, 0, 0, 1))
        elif cmd == p.CMD_GET_THEME:
            out = bytes([self.theme])
        elif cmd == p.CMD_SET_THEME:
            self.theme = sub
        elif cmd == p.CMD_READ:
            out = bytes(self.flash[offset:offset + length])
        elif cmd == p.CMD_WRITE:
            assert total == u2.SIZE
            if self.corrupt:
                self.corrupt -= 1
                data = bytes(len(data))
            self.ram[offset:offset + length] = data
        elif cmd == p.CMD_COMMIT:
            assert sub == 0x123
            self.flash[:] = self.ram
        elif cmd == p.CMD_KEYS:
            out = struct.pack('<I4B4x', *self.held)
        elif cmd == p.CMD_MACRO_ERASE:
            assert length == 4096 and offset % 4096 == 0
            self.macros[sub, offset // 4096] = bytearray(b'\xff' * 4096)
        elif cmd == p.CMD_MACRO_WRITE:
            self.macros[sub, offset // 4096][offset % 4096:offset % 4096 + length] = data
        elif cmd == p.CMD_MACRO_READ:
            length = min(length, 45)
            out = bytes(self.macros[sub, offset // 4096][offset % 4096:offset % 4096 + length])
        elif cmd == p.CMD_REPORTS:
            return 64
        head = struct.pack('<HHHHII', 4, cmd, length, crc, total, offset)
        self.replies += [b'\x02\x05'.ljust(64, b'\0'), (b'\x02\x04' + head + out).ljust(64, b'\0')]
        return 64

    def read(self, _size, timeout_ms=0):
        return list(self.replies.pop(0)) if self.replies else []

    def close(self):
        pass


def device(pad):
    dev = p.Device(pad, sleep=lambda _s: None)
    dev.REPLY_TIMEOUT = 0.02
    return dev


class Framing(unittest.TestCase):
    def test_matches_bytes_seen_on_real_hardware(self):
        self.assertEqual(p.crc16(bytes(45)), 0xCF30)
        self.assertEqual(p.packet(p.CMD_IDENTIFY)[:6].hex(), '810400010000')
        first = p.packet(p.CMD_READ, length=1592, total=1592)
        self.assertEqual(first[:18].hex(), '8104020000002d0030cf38060000' + '00000000')
        self.assertEqual(len(first), 64)

    def test_read_survives_lost_replies(self):
        pad = FakePad(image())
        pad.lose = 2
        self.assertEqual(device(pad).read_image(u2.SIZE), image())

    def test_silent_pad_is_an_error(self):
        pad = FakePad(image())
        pad.lose = 99
        with self.assertRaises(p.ProtocolError):
            device(pad).identify()

    def test_identify_through_receiver(self):
        info = device(FakePad(image())).identify()
        self.assertEqual((info['model'], info['firmware'], info['wireless']),
                         ('8BitDo Ultimate 2', '1.10', True))
        self.assertEqual((info['battery'], info['charging']), (100, False))

    def test_battery_byte(self):
        for byte, expected in ((42, (42, False)), (0x80 | 42, (42, True)), (100, (100, False)),
                               (0, (-1, False)), (0x80, (-1, False)), (101, (-1, False)), (255, (-1, False))):
            self.assertEqual(p.battery_level(byte), expected)


class Codec(unittest.TestCase):
    def test_blocks_do_not_overlap_and_fit(self):
        end = 0
        for start, size in sorted(u2.BLOCKS.values()):
            self.assertGreaterEqual(start, end)
            end = start + 3 * size
        self.assertEqual(end, u2.SIZE)
        for block, (_start, size) in u2.BLOCKS.items():
            self.assertEqual(len(u2._DEFAULTS[block]), size)

    def test_every_setting_round_trips_and_stays_in_its_profile(self):
        base = image()
        want = {'stick_l': [5, 120], 'trigger_r': [10, 200], 'vibration_l': [20, 80],
                'invert_ly': True, 'swap_triggers': True, 'key_PR': 'R3', 'key_A': 'None',
                'dynamic_bg': '#2e75b6', 'hotwheel_speed': 15, 'light_23': '#e10600',
                'motion_output': 'Left stick', 'motion_trigger': 'Press', 'motion_button': 'LB',
                'motion_sensitivity': 3, 'motion_compensation': 0}
        new = u2.encode(base, 1, want)
        got = u2.decode(new, 1)
        self.assertEqual({k: got[k] for k in want}, want)
        self.assertEqual(u2.decode(new, 0), u2.decode(base, 0))
        self.assertEqual(u2.decode(new, 2), u2.decode(base, 2))
        self.assertEqual(u2.name(new, 1), 'Two')
        for start, end in u2.changed_ranges(base, new):
            self.assertLess(start, end)

    def test_unknown_bits_and_outputs_survive(self):
        base = bytearray(image())
        struct.pack_into('<I', base, 204, 0x4001)
        struct.pack_into('<I', base, 228, 0x01000000)
        new = u2.encode(base, 0, {'invert_lx': False, 'key_B': 'A'})
        self.assertEqual(struct.unpack_from('<I', new, 204)[0], 0x4000)
        self.assertEqual(u2.decode(new, 0)['key_A'], '0x1000000')

    def test_disabled_block_is_written_whole(self):
        base = bytearray(image())
        base[152:160] = b'\xff' * 8
        self.assertEqual(u2.decode(base, 0)['stick_l'], [17, 128])
        new = u2.encode(base, 0, {'stick_l': [0, 100]})
        self.assertEqual(new[152:160], struct.pack('<I4B', u2.ENABLED, 0, 100, 17, 128))
        self.assertEqual(u2.changed_ranges(base, new), [(152, 160)])

    def test_steps_match_a_macro_found_on_real_hardware(self):
        raw = bytes.fromhex('1e00102000007f7f7f7f' '1e00002000007f7f7f7f')
        steps = u2.decode_steps(raw)
        self.assertEqual(steps[0], {'ms': 30, 'keys': ['A', 'X'], 'ls': '', 'rs': ''})
        self.assertEqual(u2.encode_steps(steps), raw)
        odd = [{'ms': 1, 'keys': ['LT', 'Up'], 'ls': 'NW', 'rs': '12,200'}]
        self.assertEqual(u2.decode_steps(u2.encode_steps(odd)), odd)

    def test_macro_record(self):
        steps = [{'ms': 30, 'keys': ['A'], 'ls': '', 'rs': ''}]
        macro = {'name': 'Combo', 'button': 'L4', 'repeats': 0, 'pause': 5, 'steps': steps}
        new = u2.encode(image(), 1, {'macro_2': macro})
        self.assertEqual(u2.decode(new, 1)['macro_2'],
                         {'name': 'Combo', 'button': 'L4', 'repeats': 0, 'pause': 5, 'count': 1})
        self.assertEqual((new[500 + 216 + 4], u2.changed_ranges(image(), new)), (1, [(716, 932)]))
        with self.assertRaises(ValueError):
            u2.encode(new, 1, {'macro_0': macro})            # same button twice
        self.assertEqual(u2.encode(new, 1, {'macro_2': {}}), image())

    def test_name(self):
        new = u2.encode(image(), 0, {'name': 'Ação 16 letras!!'})
        self.assertEqual(u2.name(new, 0), 'Ação 16 letras!!')
        with self.assertRaises(ValueError):
            u2.encode(image(), 0, {'name': 'x' * 17})

    def test_bad_input_is_refused(self):
        bad = {'stick_l': [100, 50], 'trigger_l': [0, 256], 'vibration_r': [50, 52], 'light_0': 'red',
               'hotwheel_speed': 16, 'key_A': 'F13', 'key_Q': 'A', 'nonsense': 1, 'motion_output': 'Up'}
        for key, value in bad.items():
            with self.subTest(key), self.assertRaises(ValueError):
                u2.encode(image(), 0, {key: value})
        broken = bytearray(image())
        broken[130] ^= 1                                     # rumble: not a known block
        with self.assertRaises(ValueError):
            u2.changed_ranges(image(), broken)
        struct.pack_into('<H', broken, 16, 0)
        with self.assertRaises(ValueError):
            u2.check(broken)
        struct.pack_into('<I', broken, 0, 0xFFFFFFFF)
        with self.assertRaises(ValueError):
            u2.encode(broken, 0, {'key_A': 'B'})


class Writing(unittest.TestCase):
    def setUp(self):
        from eightbitdo_bridge import write_settings
        self.write = write_settings
        self.new = u2.encode(image(), 2, {'light_9': '#123456', 'key_PL': 'L3', 'stick_r': [1, 99]})

    def test_writes_only_changes_and_verifies(self):
        pad = FakePad(image())
        self.assertEqual(self.write(device(pad), image(), self.new), self.new)
        self.assertEqual(bytes(pad.flash), self.new)
        self.assertEqual(pad.log.count(p.CMD_WRITE), 5)       # 1 key + 1 sticks + 100 bytes in 3
        self.assertEqual(pad.log.count(p.CMD_COMMIT), 1)
        self.assertEqual(pad.log.count(p.CMD_REPORTS), 2)

    def test_no_change_touches_nothing(self):
        pad = FakePad(image())
        self.write(device(pad), image(), image())
        self.assertEqual(pad.log, [])

    def test_mismatch_restores_previous_settings(self):
        pad = FakePad(image())
        pad.corrupt = 1
        with self.assertRaisesRegex(OSError, 'were restored'):
            self.write(device(pad), image(), self.new)
        self.assertEqual(bytes(pad.flash), image())
        self.assertEqual(pad.log[-1], p.CMD_REPORTS)


class Bridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        import eightbitdo_bridge as module
        self.module, self.pad = module, FakePad(image())
        self.tmp = tempfile.TemporaryDirectory()
        self.bridge = module.EightBitDoBridge(autostart=False)
        self.bridge._node = '/dev/null'
        self.patches = [patch.object(self.bridge, '_open', lambda: device(self.pad)),
                        patch.dict(os.environ, XDG_DATA_HOME=self.tmp.name)]
        for x in self.patches:
            x.start()
        self.bridge.refresh()
        self.settle()

    def tearDown(self):
        for x in self.patches:
            x.stop()
        self.tmp.cleanup()

    def read_battery(self):
        import time
        self.bridge._read_battery()
        end = time.monotonic() + 5
        while self.bridge._battery_busy and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertFalse(self.bridge._battery_busy)
        return self.bridge.battery, self.bridge.charging

    def test_battery_refreshes_and_goes_unknown(self):
        self.assertEqual(self.bridge.battery, 100)
        self.pad.battery = 0x80 | 57
        self.assertEqual(self.read_battery(), (57, True))
        self.assertFalse(self.bridge.busy)
        self.pad.lose = 99
        self.assertEqual(self.read_battery(), (-1, False))
        self.assertTrue(self.bridge.present)

    def settle(self):
        import time
        end = time.monotonic() + 5
        while self.bridge._busy and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.002)
        self.assertFalse(self.bridge._busy)

    def backups(self):
        folder = Path(self.module.backup_dir())
        return list(folder.glob('*.bin')) if folder.exists() else []

    def test_stage_apply_and_backup(self):
        b = self.bridge
        self.assertTrue(b.present)
        b.selectProfile(1)
        b.stage('key_PR', 'R3')
        b.stage('stick_l', [10.0, 128.0])
        b.stage('theme', 'Dynamic')
        self.assertEqual((b.pendingCount, b.settings['key_PR']), (3, 'R3'))
        b.selectProfile(0)                                   # refused while staged
        self.assertEqual(b.selectedProfile, 1)
        b.apply()
        self.settle()
        self.assertIn('✓', b.applyStatus)
        self.assertEqual((b.pendingCount, self.pad.theme), (0, 2))
        self.assertEqual(u2.decode(self.pad.flash, 1)['stick_l'], [10, 128])
        self.assertEqual([f.read_bytes()[:u2.SIZE] for f in self.backups()], [image()])

    def macro(self, *keys):
        return {'name': 'Combo', 'button': 'PR', 'repeats': 1.0, 'pause': 0.0,
                'steps': [{'ms': 30.0, 'keys': list(keys), 'ls': '', 'rs': 'E'}] * 30}

    def apply(self):
        self.bridge.apply()
        self.settle()
        self.assertIn('✓', self.bridge.applyStatus)

    def test_macro_backup_and_restore(self):
        b = self.bridge
        b.stage('macro_1', self.macro('A', 'B'))
        self.assertEqual(b.pendingCount, 1, b.applyStatus)
        self.apply()
        self.assertEqual(len(b.settings['macro_1']['steps']), 30)
        with patch.object(self.module.time, 'strftime', lambda *_a: 'ultimate2-20300101-000000.bin'):
            b.backUp()
        b.stage('macro_1', self.macro('X'))
        b.stage('name', 'Other')
        self.apply()
        self.assertEqual(b.settings['macro_1']['steps'][0]['keys'], ['X'])
        self.assertEqual(b.backups[0]['file'], 'ultimate2-20300101-000000.bin')
        b.restore('ultimate2-20300101-000000.bin')
        self.settle()
        self.assertIn('✓', b.applyStatus)
        self.assertEqual(b.settings['macro_1']['steps'][0]['keys'], ['A', 'B'])
        self.assertEqual(b.settings['name'], 'One')

    def test_copy_and_defaults(self):
        b = self.bridge
        self.pad.flash[:] = u2.encode(image(), 1, {'key_A': 'B', 'light_5': '#010203'})
        b.refresh()
        self.settle()
        b.copyFrom(1)
        self.assertEqual(b.pendingCount, 2)
        b.stageDefaults()
        self.assertEqual(b.pendingCount, 0)

    def test_live_buttons(self):
        import time
        self.pad.held = (0x2000000 | 0x2000, 0xFF, 0x7F, 0x80, 0)
        self.bridge.setLive(True)
        end = time.monotonic() + 3
        while not self.bridge.live['pressed'] and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertEqual(self.bridge.live, {'pressed': ['A', 'PR'], 'left': [1.0, 0], 'right': [0, -1.0]})
        self.bridge.setLive(False)
        self.assertEqual(self.bridge.live['pressed'], [])

    def test_restaging_the_stored_value_unstages(self):
        self.bridge.stage('key_A', 'B')
        self.bridge.stage('key_A', 'A')
        self.assertEqual(self.bridge.pendingCount, 0)

    def test_apply_refuses_when_changed_elsewhere(self):
        self.bridge.stage('key_A', 'B')
        self.pad.flash[:] = u2.encode(image(), 0, {'key_X': 'Y'})
        self.bridge.apply()
        self.settle()
        self.assertIn('changed elsewhere', self.bridge.applyStatus)
        self.assertNotIn(p.CMD_WRITE, self.pad.log)
        self.assertEqual((self.bridge.pendingCount, self.backups()), (1, []))

    def test_receiver_without_controller(self):
        self.pad.linked = False
        self.bridge.refresh()
        self.settle()
        self.assertEqual((self.bridge.permission, self.bridge.present), ('no-link', False))


class Art(unittest.TestCase):
    PNG = b'\x89PNG\r\n\x1a\n' + b'x' * 40

    def program(self, names):
        """A file with a .NET resource table in the middle, like the real program."""
        def packed(text):
            raw = text.encode('utf-16-le')
            return (bytes((len(raw) & 0x7F | 0x80, len(raw) >> 7)) if len(raw) > 127 else bytes((len(raw),))) + raw
        positions, table, values = [], b'', b''
        for name in names:
            positions.append(len(table))
            table += packed(name) + struct.pack('<i', len(values))
            values += b'\x21' + struct.pack('<i', len(self.PNG)) + self.PNG
        head = struct.pack('<Iii', 0xBEEFCACE, 1, 4) + b'skip' + struct.pack('<iii', 2, len(names), 0)
        head = head.ljust(-(-len(head) // 8) * 8, b'P') + bytes(4 * len(names))
        head += struct.pack(f'<{len(names)}i', *positions)
        return b'MZ' * 7 + head + struct.pack('<i', len(head) + 4 + len(table)) + table + values

    def test_install(self):
        from vendors.eightbitdo import art
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_DATA_HOME=tmp):
            exe = Path(tmp, '8BitDo Ultimate Software V2.exe')
            exe.write_bytes(self.program([*art.WANTED.values(), 'resource/other.png']))
            self.assertFalse(art.available())
            self.assertEqual(art.install(tmp), len(art.WANTED))
            self.assertTrue(art.available())
            self.assertEqual(Path(art.path_of('front')).read_bytes(), self.PNG)
            self.assertEqual(art.path_of('../../evil'), '')

    def test_wrong_or_damaged_program(self):
        from vendors.eightbitdo import art
        whole = self.program(list(art.WANTED.values()))
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp, 'x.exe')
            for data in (b'MZ' * 100, whole[:len(whole) // 3], whole[:200]):
                exe.write_bytes(data)
                with self.assertRaises(ValueError):
                    art.extract(exe)


if __name__ == '__main__':
    unittest.main()
