"""Tray menu contents and the single-instance guard. No tray host needed."""
import json
import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication

import tray


def device(key, battery, charging=False):
    return {'key': key, 'name': key.upper(), 'battery': battery, 'charging': charging,
            'note': 'Connected'}


class TrayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def show(self, icon, *devices):
        icon.update(json.dumps({'devices': devices, 'empty': 'nothing', 'open': 'Open', 'quit': 'Quit'}))
        return [a for a in icon._menu.actions() if not a.isSeparator()]

    def test_menu_lists_batteries_and_opens_the_device(self):
        icon, opened = tray.Tray(str(ROOT / 'assets')), []
        icon.openRequested.connect(opened.append)
        rows = self.show(icon, device('a', 42), device('b', 57, True), device('c', -1))
        self.assertEqual([r.text() for r in rows],
                         ['A — 42%', 'B — 57% ⚡', 'C — Connected', 'Open', 'Quit'])
        self.assertFalse(rows[0].icon().isNull())
        self.assertTrue(rows[2].icon().isNull())
        rows[1].trigger()
        rows[3].trigger()
        self.assertEqual(opened, ['b', ''])
        rows = self.show(icon)
        self.assertEqual(rows[0].text(), 'nothing')
        self.assertFalse(rows[0].isEnabled())

    def test_second_instance_shows_the_first(self):
        name, shown = f'deadband-test-{os.getpid()}', []
        first, second = tray.Instance(name), tray.Instance(name)
        first.showRequested.connect(lambda: shown.append(1))
        self.assertTrue(first.claim())
        self.assertFalse(second.claim())
        end = time.monotonic() + 3
        while not shown and time.monotonic() < end:
            self.app.processEvents()
        self.assertEqual(shown, [1])
        first.release()
        self.assertTrue(second.claim())
        second.release()


if __name__ == '__main__':
    unittest.main()
