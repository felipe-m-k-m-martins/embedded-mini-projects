import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import parking_model as pm  # noqa: E402


class ClassifyTest(unittest.TestCase):
    def test_zone_table(self):
        cases = {
            3.0: "Critical", 10.0: "Critical", 10.1: "Near", 25.0: "Near",
            30.0: "Medium", 50.0: "Medium", 60.0: "Far", 80.0: "Far",
            80.1: "Free", 300.0: "Free",
        }
        for distance, name in cases.items():
            with self.subTest(distance=distance):
                self.assertEqual(pm.classify(distance).name, name)

    def test_leds_increase_toward_obstacle(self):
        self.assertEqual([z.leds for z in pm.ZONES], [5, 4, 3, 2, 1])

    def test_buzzer_duty(self):
        names = {z.name: z for z in pm.ZONES}
        self.assertEqual(pm.buzzer_duty(names["Critical"]), 1.0)
        self.assertEqual(pm.buzzer_duty(names["Free"]), 0.0)
        self.assertAlmostEqual(pm.buzzer_duty(names["Far"]), 50 / 900)
        self.assertAlmostEqual(pm.buzzer_duty(names["Near"]), 50 / 180)


class EchoTest(unittest.TestCase):
    def test_round_trip(self):
        self.assertAlmostEqual(pm.echo_to_cm(583.09), 10.0, places=2)

    def test_negative_echo(self):
        with self.assertRaises(ValueError):
            pm.echo_to_cm(-1)


class MeasurementTest(unittest.TestCase):
    def test_average_of_three_valid(self):
        raw = [10.0, None, 20.0, 0.5, 30.0, 40.0, 500.0, 50.0, 60.0, 70.0]
        self.assertEqual(list(pm.measurements(raw)), [20.0, 50.0])

    def test_incomplete_batch_is_dropped(self):
        self.assertEqual(list(pm.measurements([10.0, 20.0])), [])


class FilterTest(unittest.TestCase):
    def test_single_outlier_is_ignored(self):
        f = pm.ZoneFilter()
        shown = [f.update(d).name for d in (100, 100, 40, 100, 100)]
        self.assertEqual(shown, ["Free"] * 5)

    def test_change_after_two_agreeing(self):
        f = pm.ZoneFilter()
        shown = [f.update(d).name for d in (100, 40, 45, 45)]
        self.assertEqual(shown, ["Free", "Free", "Medium", "Medium"])

    def test_candidate_resets_on_different_zone(self):
        f = pm.ZoneFilter()
        shown = [f.update(d).name for d in (100, 40, 20, 20)]
        self.assertEqual(shown, ["Free", "Free", "Free", "Near"])

    def test_invalid_confirmations(self):
        with self.assertRaises(ValueError):
            pm.ZoneFilter(0)


class ScenarioTest(unittest.TestCase):
    def test_approach_visits_every_zone_in_order(self):
        rows = pm.simulate(pm.approach_scenario())
        order = []
        for _, zone in rows:
            if not order or order[-1] != zone.name:
                order.append(zone.name)
        self.assertEqual(order, ["Free", "Far", "Medium", "Near", "Critical"])

    def test_csv_input(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
            fh.write("distance_cm\n90\n90\n90\n30\n30\n30\n30\n30\n30\n\n")
            path = fh.name
        try:
            rows = pm.simulate(pm.read_csv(path))
        finally:
            os.remove(path)
        self.assertEqual([z.name for _, z in rows], ["Free", "Free", "Medium"])

    def test_main_runs(self):
        self.assertEqual(pm.main(["parking_model.py"]), 0)


if __name__ == "__main__":
    unittest.main()
