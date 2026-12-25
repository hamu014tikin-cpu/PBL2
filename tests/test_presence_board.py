"""Exercise the actual Pico receiver and display buffers with simulated hardware."""
import base64
import binascii
import json
import re
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pico import ble_receiver
from pico.lib import jp_font
from simulator import framebuffer


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        clock = SimpleNamespace(ticks_ms=lambda: self.now, ticks_diff=lambda a, b: a - b)
        self.ble = Mock()
        modules = {
            "bluetooth": SimpleNamespace(BLE=lambda: self.ble),
            "ble_receiver": ble_receiver, "utime": clock,
            "framebuf": framebuffer, "jp_font": jp_font, "ure": re,
            "epaper_2in66_b": Mock(), "epaper_lab": Mock(),
            "machine": Mock(), "network": Mock(), "ntptime": Mock(),
            "ubinascii": binascii, "ujson": json,
        }
        imports = patch.dict(sys.modules, modules)
        imports.start()
        self.addCleanup(imports.stop)
        from pico.lib import epaper_ui, uQR
        sys.modules.update(epaper_ui=epaper_ui, uQR=uQR)
        self.ui = epaper_ui
        from pico import main
        main.time = clock
        self.main = main
        self.scanner = main.start_beacon()
        self.irq = self.ble.irq.call_args.args[0]
        epd = Mock(_has_full_frame=True, red_plane_visible=False, _pending_partial=None)
        epd.is_busy.return_value = False
        for color in ("black", "red"):
            buf = bytearray(5624)
            setattr(epd, "buffer_" + color, buf)
            setattr(epd, "image" + color, framebuffer.FrameBuffer(buf, 152, 296))
        self.d = epaper_ui.Display(epd=epd)
        self.d.presence_label = self.scanner.label

    def receive(self, rssi, ms, name=b"M5_BEACON_01"):
        self.now = ms
        payload = bytes([2, 1, 6, len(name) + 1, 9]) + name
        self.irq(5, (0, b"", 3, rssi, memoryview(payload)))

    def assert_divider(self):
        for y in (20, 21):
            for x in range(6, 290):
                self.assertEqual(self.d.canvas.pixel(x, y), 0)
                self.assertEqual(self.d.red.pixel(x, y), 1)

    def test_transition_busy_and_repeat(self):
        d = self.d
        d.show_teacher_board("研究室", "ABC", "2026-12-25T05:00:00Z")
        self.assertEqual(d._shown_presence, "判定中")
        self.assert_divider()
        d.epd.display_partial.reset_mock()
        self.receive(-50, 0, b"other")
        d.update_presence()
        self.receive(-60, 200)
        d.epd.is_busy.return_value = True
        d.update_presence()
        d.epd.display_partial.assert_not_called()
        d.epd.is_busy.return_value = False
        d.update_presence()
        self.assertEqual(d._shown_presence, "在室中")
        self.assertEqual(d.epd.display_partial.call_args.args, (132, 136, 20, 64))
        inside = bytes(d.black_buf)
        for t in range(1000, 16000, 1000):
            self.receive(-92, t)
            d.update_presence()
        d.epd.display_partial.assert_called_once()
        self.receive(-92, 16000)
        d.update_presence()
        self.assertEqual(d._shown_presence, "不在")
        self.assertNotEqual(inside, d.black_buf)
        self.receive(-70, 16200)
        d.update_presence()
        self.assertEqual(inside, d.black_buf)
        self.scanner.stop()
        self.ble.gap_scan.assert_called_with(None)

    def test_web_planes_and_ack(self):
        d = self.d
        self.receive(-50, 0)
        black = b"\xff" * (37 * 20) + b"\x55" * (37 * 132)
        red = b"\xff" * (37 * 20) + b"\xaa" * (37 * 132)
        message = dict(location="A", message="B", updated_at="v1",
                       bitmap_black=base64.b64encode(black).decode(),
                       bitmap_red=base64.b64encode(red).decode())
        self.main.https_json = Mock(return_value=message)
        cache = {}
        self.main.poll_display_message(d, "token", "", cache)
        self.main.https_json.assert_called_with("POST", "/api/device/message/ack",
                                               {"updated_at": "v1"}, token="token")
        self.assertEqual(d._shown_presence, "在室中")
        for t in range(1000, 17000, 1000):
            self.receive(-95, t)
        d.update_presence()
        self.assertEqual(d._shown_presence, "不在")
        self.assertEqual(d.epd.display.call_count, 2)
        self.assert_divider()
        # Only the local status and the two divider rows can change.
        self.assertEqual(d.red_buf[:20 * 37], red[:20 * 37])
        self.assertEqual(d.red_buf[22 * 37:], red[22 * 37:])
        outside = d.black_buf[:]
        for y in range(20):
            outside[y*37+17:y*37+25] = b"\xff" * 8
        self.assertEqual(outside[:20 * 37], black[:20 * 37])
        self.assertEqual(outside[22 * 37:], black[22 * 37:])
        self.assertEqual(cache["black"], message["bitmap_black"])
        d.show_bitmap(cache["black"], cache["red"], force_full=True)
        self.assertEqual(d._shown_presence, "不在")

    def test_qr_and_other_screens_are_not_overwritten(self):
        d = self.d
        d.show_teacher_board("A", "B")
        d.show_qr("Pair", "https://example.org")
        before = bytes(d.black_buf)
        self.receive(-65, 0)
        d.update_presence()
        self.assertEqual(before, d.black_buf)
        menu = self.ui.Menu(d, [self.ui.ActionItem("Home")])
        menu.show()
        before = bytes(d.black_buf)
        d.update_presence()
        self.assertEqual(before, d.black_buf)
        menu.hide()
        d.show_teacher_board("A", "B")
        self.assertEqual(d._shown_presence, "在室中")

    def test_rotated_partial_refresh_and_no_signal(self):
        d = self.d
        d.set_rotation(180)
        d.show_teacher_board("A", "B")
        self.receive(-60, 0)
        d.update_presence()
        self.assertEqual(d.epd.display_partial.call_args.args, (0, 96, 20, 64))
        before = bytes(d.black_buf)
        self.receive(-95, 1000)
        self.receive(-95, 17000)
        d.update_presence()
        self.assertEqual(before, d.black_buf)
        self.assertEqual(d._shown_presence, "在室中")

    def test_no_bluetooth_keeps_original_board(self):
        with patch.dict(sys.modules, {"bluetooth": None}), patch("builtins.print"):
            self.assertIsNone(self.main.start_beacon())
        d = self.d
        d.presence_label = None
        original = b"\xaa" * 5624
        d.show_bitmap(original)
        d.update_presence()
        self.assert_divider()
        self.assertEqual(d.black_buf[:20 * 37], original[:20 * 37])
        self.assertEqual(d.black_buf[22 * 37:], original[22 * 37:])

    def test_silence_at_boot_and_recovery(self):
        d = self.d
        d.show_teacher_board("教室", "ABC")
        self.now = 29999
        d.update_presence()
        self.assertEqual(d._shown_presence, "判定中")
        self.now = 30000
        d.update_presence()
        self.assertEqual(d._shown_presence, "不在")
        self.receive(-50, 31000)
        d.update_presence()
        self.assertEqual(d._shown_presence, "在室中")

    def test_lost_beacon_while_web_location_changes(self):
        d = self.d
        self.receive(-70, 1000)
        d.show_teacher_board("101教室", "ABC")
        self.receive(-50, 30999, b"other")
        d.update_presence()
        self.assertEqual(d._shown_presence, "在室中")
        self.now = 31000
        d.update_presence()
        self.assertEqual(d._shown_presence, "不在")
        d.epd.display_partial.reset_mock()
        d.update_presence()
        d.epd.display_partial.assert_not_called()
        msg = dict(location="302教室", message="ABC", updated_at="v2")
        self.main.https_json = Mock(return_value=msg)
        cache = {}
        self.main.poll_display_message(d, "token", "v1", cache)
        self.assertEqual(cache["location"], "302教室")
        self.assertEqual(d._shown_presence, "不在")
        body = bytes(d.black_buf[20 * 37:])
        self.receive(-70, 32000)
        d.update_presence()
        self.assertEqual(d._shown_presence, "在室中")
        self.assertEqual(d.black_buf[20 * 37:], body)

    def test_sparse_weak_packets_do_not_keep_room_occupied(self):
        self.receive(-65, 0)
        for t in range(4000, 32000, 4000):
            self.receive(-96, t)
        self.now = 30000
        self.assertEqual(self.scanner.label(), "不在")
        self.receive(-91, 30100)
        self.assertEqual(self.scanner.label(), "在室中")

    def test_manual_availability_is_local_to_one_stay(self):
        self.scanner.toggle_unavailable()
        self.assertEqual(self.scanner.label(), "判定中")
        self.receive(-55, 200)
        self.assertEqual(self.scanner.label(), "在室中")
        self.scanner.toggle_unavailable()
        self.receive(-92, 1000)
        self.receive(-70, 1300)
        self.assertEqual(self.scanner.label(), "応答不可")
        self.scanner.toggle_unavailable()
        self.assertEqual(self.scanner.label(), "在室中")
        self.scanner.toggle_unavailable()
        for t in range(2000, 18000, 1000):
            self.receive(-92, t)
        self.assertEqual(self.scanner.label(), "不在")
        self.scanner.toggle_unavailable()
        self.assertEqual(self.scanner.label(), "不在")
        self.receive(-70, 18000)
        self.assertEqual(self.scanner.label(), "在室中")

    def test_silence_clears_manual_mode_even_while_menu_open(self):
        self.receive(-65, 0)
        self.scanner.toggle_unavailable()
        self.receive(-65, 30000)  # No calls to label() during this gap.
        self.assertEqual(self.scanner.label(), "在室中")
        self.scanner.toggle_unavailable()
        self.now = 60000
        self.assertEqual(self.scanner.label(), "不在")
        self.receive(-65, 60200)
        self.assertEqual(self.scanner.label(), "在室中")

    def test_menu_and_web_updates_while_unavailable(self):
        from pico.lib import epaper_lab
        d = self.d
        d.epd.estimate_partial_ms.return_value = 382
        d.epd.estimate_polish_ms.return_value = (160, 800)
        self.receive(-45, 0)
        with patch.object(epaper_lab, "SPEED_PRESETS", {}):
            nav, _ = epaper_lab.create_product_ui(
                d, cfg={}, callbacks={"on_toggle_unavailable": self.scanner.toggle_unavailable}
            )
        nav.open()
        nav.handle_keys(["DOWN", "CENTER"], async_update=False)
        self.assertEqual(self.scanner.label(), "応答不可")
        nav.close()
        d.show_teacher_board("教員室", "ABC")
        self.assertEqual(d._shown_presence, "応答不可")
        self.assert_divider()
        black = b"\xff" * (22 * 37) + b"\x55" * (130 * 37)
        red = b"\xff" * (22 * 37) + b"\xaa" * (130 * 37)
        d.show_bitmap(black, red)
        self.assertEqual(d._shown_presence, "応答不可")
        before = bytes(d.black_buf)
        self.scanner.toggle_unavailable()
        d.update_presence()
        self.assertEqual(d._shown_presence, "在室中")
        self.assertNotEqual(d.black_buf, before)
        self.assertEqual(d.black_buf[20 * 37:], before[20 * 37:])
        self.assertEqual(d.red_buf, red)
        self.assert_divider()
