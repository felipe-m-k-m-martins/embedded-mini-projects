import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import safe_model as sm  # noqa: E402


def turned_on():
    model = sm.SafeModel()
    model.handle("LIGAR")
    return model


class TimingTest(unittest.TestCase):
    def test_hook_steps_match_readme(self):
        self.assertEqual(sm.steps_for_angle(180), sm.STEPS_180)

    def test_motor_time_about_3_1_s(self):
        self.assertAlmostEqual(sm.motor_time_s(), 3.072)

    def test_open_cycle(self):
        self.assertAlmostEqual(sm.open_cycle_s(), 2 * 3.072 + 5.0)


class PasswordFormatTest(unittest.TestCase):
    def test_format(self):
        self.assertTrue(sm.is_password("012345"))
        for text in ("12345", "1234567", "12a456", "", "LIGAR"):
            with self.subTest(text=text):
                self.assertFalse(sm.is_password(text))


class StateMachineTest(unittest.TestCase):
    def test_starts_off_and_ignores_input(self):
        model = sm.SafeModel()
        self.assertEqual(model.handle("111111").state, sm.DESLIGADO)
        self.assertEqual(model.handle("LIGAR").state, sm.AGUARDANDO)

    def test_correct_password_opens(self):
        model = turned_on()
        event = model.handle("111111")
        self.assertIn("User 1", event.message)
        self.assertAlmostEqual(event.busy_s, sm.open_cycle_s())
        self.assertEqual(model.state, sm.AGUARDANDO)

    def test_third_wrong_password_sounds_alarm(self):
        model = turned_on()
        first = model.handle("000000")
        second = model.handle("000001")
        third = model.handle("000002")
        self.assertIn("2 attempt", first.message)
        self.assertIn("1 attempt", second.message)
        self.assertAlmostEqual(first.busy_s, 2.06)
        self.assertIn("alarm", third.message)
        self.assertAlmostEqual(third.busy_s, sm.ALARM_S)
        self.assertEqual(model.wrong, 0)

    def test_correct_password_resets_counter(self):
        model = turned_on()
        model.handle("000000")
        model.handle("000001")
        model.handle("222222")
        self.assertEqual(model.wrong, 0)
        self.assertNotIn("alarm", model.handle("000002").message)

    def test_wrong_format_is_not_an_attempt(self):
        model = turned_on()
        model.handle("123")
        self.assertEqual(model.wrong, 0)

    def test_admin_changes_password(self):
        model = turned_on()
        for line, state in (("999999", sm.MENU_USUARIO), ("3", sm.MENU_USUARIO),
                            ("2", sm.MENU_NOVA_SENHA), ("12", sm.MENU_NOVA_SENHA),
                            ("135791", sm.MENU_CONFIRMA), ("135791", sm.AGUARDANDO)):
            with self.subTest(line=line):
                self.assertEqual(model.handle(line).state, state)
        self.assertEqual(model.users[2][1], "135791")
        self.assertIn("wrong", model.handle("222222").message)
        self.assertIn("User 2", model.handle("135791").message)

    def test_mismatched_confirmation_keeps_password(self):
        model = turned_on()
        for line in ("999999", "1", "135791", "135790"):
            event = model.handle(line)
        self.assertIn("do not match", event.message)
        self.assertEqual(model.users[1][1], "111111")
        self.assertEqual(model.state, sm.AGUARDANDO)

    def test_all_states_reachable(self):
        model = sm.SafeModel()
        seen = {model.state}
        for line in ("LIGAR", "999999", "1", "135791", "135791"):
            seen.add(model.handle(line).state)
        self.assertEqual(seen, set(sm.STATES))


class RunTest(unittest.TestCase):
    def test_timeline(self):
        log = sm.run(["LIGAR", "000000", "111111", "000000"])
        starts = [t for t, _, _ in log]
        self.assertAlmostEqual(starts[2], 2.06)
        self.assertAlmostEqual(starts[3], 2.06 + sm.open_cycle_s())

    def test_demo_session(self):
        log = sm.run(sm.DEMO_SESSION)
        messages = [e.message for _, _, e in log]
        self.assertTrue(any("alarm" in m for m in messages))
        self.assertTrue(any("changed" in m for m in messages))
        self.assertIn("User 2", messages[-1])

    def test_cli_with_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("LIGAR\n\n111111\n")
            path = f.name
        try:
            self.assertEqual(sm.main(["safe_model.py", path]), 0)
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
