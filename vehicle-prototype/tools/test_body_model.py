import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import body_model as bm  # noqa: E402


def run(lines):
    return bm.simulate(bm.parse_events(lines))


class HeadlightsTest(unittest.TestCase):
    def test_threshold(self):
        body = bm.Body()
        self.assertFalse(body.headlights_on)
        for lux, expected in ((49.9, True), (50.0, False), (300.0, False), (0.0, True)):
            with self.subTest(lux=lux):
                body.lux = lux
                self.assertEqual(body.headlights_on, expected)


class FanTest(unittest.TestCase):
    def test_default_threshold(self):
        body = bm.Body()
        self.assertEqual(body.threshold_c, 25.0)
        body.temperature_c = 25.0
        self.assertFalse(body.fan_on)
        body.temperature_c = 26.0
        self.assertTrue(body.fan_on)

    def test_suspended_on_parking_screen_only(self):
        body = bm.Body(temperature_c=30.0)
        states = []
        for _ in bm.SCREENS:
            states.append((body.screen, body.fan_on))
            body.press_s4()
        self.assertEqual(states, [("headlights", True), ("windows", True),
                                  ("air conditioning", True), ("parking", False)])
        self.assertEqual(body.screen, "headlights")

    def test_uart_threshold(self):
        body = bm.Body(temperature_c=27.0)
        self.assertTrue(body.set_threshold("28"))
        self.assertFalse(body.fan_on)
        self.assertTrue(body.set_threshold("26,5"))
        self.assertEqual(body.threshold_c, 26.5)
        self.assertFalse(body.set_threshold("abc"))
        self.assertEqual(body.threshold_c, 26.5)

    def test_dht11_read_every_two_seconds(self):
        rows = run(["0 temp 30", "1.5 lux 100"])
        first_read = [t for t, text, _ in rows if text.startswith("DHT11")]
        self.assertEqual(first_read, [0.0])
        rows = run(["0.5 temp 30", "1 lux 100", "1.9 lux 100"])
        reads = [t for t, text, _ in rows if text.startswith("DHT11")]
        self.assertEqual(reads, [2.0])
        lux_rows = [b for _, text, b in rows if text.startswith("light")]
        self.assertTrue(all(b.temperature_c is None for b in lux_rows))


class WindowTest(unittest.TestCase):
    def test_full_travel_and_counting(self):
        body = bm.Body()
        self.assertEqual(body.press_s6(), 0)
        self.assertEqual(body.press_s5(), 694)
        self.assertTrue(body.window_open)
        self.assertEqual(body.press_s5(), 0)
        self.assertEqual(body.press_s6(), 694)
        self.assertEqual(body.steps_moved, 1388)

    def test_from_any_screen(self):
        body = bm.Body()
        body.press_s4()
        body.press_s4()
        body.press_s4()
        body.press_s5()
        self.assertEqual(body.screen, "parking")
        self.assertTrue(body.window_open)

    def test_readme_angle(self):
        self.assertAlmostEqual(bm.window_angle_deg(), 122.0, places=0)


class ParseTest(unittest.TestCase):
    def test_comments_sorting_and_errors(self):
        events = bm.parse_events(["# test", "", "2 S4", "1 uart 27 C"])
        self.assertEqual([e.name for e in events], ["uart", "S4"])
        self.assertEqual(events[0].value, "27 C")
        with self.assertRaises(ValueError):
            bm.parse_events(["5"])
        with self.assertRaises(ValueError):
            run(["1 horn"])

    def test_cli_with_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as handle:
            handle.write("0 lux 10\n0 temp 31\n1 S5\n")
            path = handle.name
        try:
            self.assertEqual(bm.main(["body_model.py", path]), 0)
        finally:
            os.unlink(path)

    def test_demo(self):
        rows = bm.simulate(bm.demo_events())
        final = rows[-1][2]
        self.assertTrue(final.headlights_on)
        self.assertEqual(final.window_steps, 0)
        self.assertEqual(final.threshold_c, 28.0)
        self.assertTrue(final.fan_on)  # 29 °C read after the last event
        parking = [b for _, text, b in rows if b.screen == "parking"]
        self.assertTrue(parking and all(not b.fan_on for b in parking))


if __name__ == "__main__":
    unittest.main()
