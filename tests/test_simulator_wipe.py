"""A menu opened after a red message should start with a clean panel."""
import unittest
from unittest.mock import patch

from simulator.ssd1680 import FRAME_BYTES, SSD1680


class WipeTests(unittest.TestCase):
    def setUp(self):
        self.panel = SSD1680(lambda event: None, lambda: [])
        self.panel.visible_red[0] = 0x80
        self.panel.update_control = 0x0C
        self.panel.partial_lut = bytearray(153)
        self.panel.partial_lut[60] = 4

    def refresh(self, white):
        panel = self.panel
        value = 0xFF if white else 0x00
        panel.ram_black[:] = bytes([value]) * FRAME_BYTES
        panel.ram_red[:] = bytes([0xFF - value]) * FRAME_BYTES
        panel.dirty_planes.update(("black", "red"))
        panel.command_write(0x20)
        with patch("simulator.ssd1680.time.monotonic", return_value=panel.busy_until + 1):
            self.assertFalse(panel.is_busy())

    def test_only_completed_wipe_removes_red(self):
        for white in (True, False) * 3:
            self.refresh(white)
            self.assertEqual(self.panel.visible_red[0], 0x80)
        self.refresh(True)
        self.assertFalse(any(self.panel.visible_red))

    def test_partial_window_interrupts_wipe(self):
        for white in (True, False) * 3:
            self.refresh(white)
        self.panel.window_x1 = 1
        self.refresh(True)
        self.assertEqual(self.panel.visible_red[0], 0x80)
