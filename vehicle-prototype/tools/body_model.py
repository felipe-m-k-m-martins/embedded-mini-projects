"""Behavioral model of the headlights, air conditioning, power window and
screen logic of the vehicle prototype.

The model follows the behavior described in the project README:

* the S4 button cycles through four OLED screens: headlights, windows,
  air conditioning and parking;
* the headlight LEDs turn on below 50 lux (BH1750);
* the fan turns on above the temperature threshold, 25 °C by default and
  changeable over UART, with the DHT11 read every 2 s;
* the fan is suspended while the parking screen is active, because GPIO 17
  drives both the fan and the fifth parking LED;
* S5 opens and S6 closes the window from any screen, and one press moves the
  window fully, 694 steps of the 28BYJ-48, with the position known only from
  step counting.

Details the README does not give are assumptions, listed in ASSUMPTIONS and
kept as parameters.

Usage:
    python body_model.py               run a built-in scenario
    python body_model.py events.txt    replay a text file of timed events

Each line of an events file is "<time in s> <event> [value]", where the event
is one of: lux <value>, temp <value in °C>, uart <text>, S4, S5, S6.
Empty lines and lines starting with # are skipped.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Iterable, Optional

SCREENS = ("headlights", "windows", "air conditioning", "parking")
HEADLIGHT_LUX = 50.0
DEFAULT_THRESHOLD_C = 25.0
DHT11_PERIOD_S = 2.0
WINDOW_STEPS = 694
STEP_ANGLE_DEG = 360.0 / 2048  # 28BYJ-48 in full step mode
WINDOW_TRAVEL_MM = 20.0

ASSUMPTIONS = (
    "headlights on only when the light is strictly below 50 lux",
    "fan on only when the temperature is strictly above the threshold",
    "the DHT11 value used is the last one available at each 2 s read",
    "the window starts closed",
    "a window press while the window is already at that end does nothing",
    "a UART line that is not a number leaves the threshold unchanged",
    "the system starts on the headlights screen",
)


@dataclass
class Body:
    threshold_c: float = DEFAULT_THRESHOLD_C
    screen_index: int = 0
    lux: Optional[float] = None
    temperature_c: Optional[float] = None
    window_steps: int = 0  # 0 closed, WINDOW_STEPS fully open
    steps_moved: int = 0
    log: list[str] = field(default_factory=list)

    @property
    def screen(self) -> str:
        return SCREENS[self.screen_index]

    @property
    def headlights_on(self) -> bool:
        return self.lux is not None and self.lux < HEADLIGHT_LUX

    @property
    def fan_requested(self) -> bool:
        return self.temperature_c is not None and self.temperature_c > self.threshold_c

    @property
    def fan_on(self) -> bool:
        return self.fan_requested and self.screen != "parking"

    @property
    def window_open(self) -> bool:
        return self.window_steps == WINDOW_STEPS

    def press_s4(self) -> None:
        self.screen_index = (self.screen_index + 1) % len(SCREENS)

    def move_window(self, target: int) -> int:
        steps = abs(target - self.window_steps)
        self.window_steps = target
        self.steps_moved += steps
        return steps

    def press_s5(self) -> int:
        return self.move_window(WINDOW_STEPS)

    def press_s6(self) -> int:
        return self.move_window(0)

    def set_threshold(self, text: str) -> bool:
        try:
            value = float(text.strip().replace(",", "."))
        except ValueError:
            return False
        self.threshold_c = value
        return True


def window_angle_deg(steps: int = WINDOW_STEPS) -> float:
    """Motor shaft rotation for a number of full steps."""
    return steps * STEP_ANGLE_DEG


def window_mm_per_step(steps: int = WINDOW_STEPS, travel_mm: float = WINDOW_TRAVEL_MM) -> float:
    """Approximate window travel per step from the README figures."""
    return travel_mm / steps


@dataclass(frozen=True)
class Event:
    time_s: float
    name: str
    value: str = ""


def parse_events(lines: Iterable[str]) -> list[Event]:
    events = []
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(maxsplit=2)
        if len(parts) < 2:
            raise ValueError(f"line {number}: expected '<time> <event> [value]'")
        events.append(Event(float(parts[0]), parts[1], parts[2] if len(parts) > 2 else ""))
    return sorted(events, key=lambda e: e.time_s)


def simulate(events: Iterable[Event], body: Optional[Body] = None) -> list[tuple[float, str, Body]]:
    """Apply timed events and return (time, description, state snapshot) rows.

    Temperature events only update the sensor value; the model reads it every
    DHT11_PERIOD_S seconds from t = 0, as the firmware does. A temperature
    event at the same time as a read is seen by that read.
    """
    body = body or Body()
    events = sorted(events, key=lambda e: e.time_s)
    rows: list[tuple[float, str, Body]] = []
    pending_temp: Optional[float] = None
    next_read = 0.0

    def snapshot(t: float, text: str) -> None:
        rows.append((t, text, Body(**{k: getattr(body, k) for k in
                                     ("threshold_c", "screen_index", "lux",
                                      "temperature_c", "window_steps", "steps_moved")})))

    def read_dht_until(t: float, inclusive: bool = True) -> None:
        nonlocal next_read
        while next_read < t or (inclusive and next_read == t):
            if pending_temp is not None and pending_temp != body.temperature_c:
                body.temperature_c = pending_temp
                snapshot(next_read, f"DHT11 read {pending_temp:g} °C")
            next_read += DHT11_PERIOD_S

    for event in events:
        name = event.name.lower()
        if name == "temp":
            read_dht_until(event.time_s, inclusive=False)
            pending_temp = float(event.value)
            continue
        read_dht_until(event.time_s)
        if name == "lux":
            body.lux = float(event.value)
            text = f"light {body.lux:g} lux"
        elif name == "s4":
            body.press_s4()
            text = f"S4, screen {body.screen}"
        elif name == "s5":
            text = f"S5, window moved {body.press_s5()} steps"
        elif name == "s6":
            text = f"S6, window moved {body.press_s6()} steps"
        elif name == "uart":
            ok = body.set_threshold(event.value)
            text = f"UART '{event.value}'" + ("" if ok else " ignored")
        else:
            raise ValueError(f"unknown event '{event.name}' at {event.time_s} s")
        snapshot(event.time_s, text)
    if rows or pending_temp is not None:
        last = max((e.time_s for e in events), default=0.0)
        read_dht_until(last + DHT11_PERIOD_S)
    return rows


def demo_events() -> list[Event]:
    """Evening drive: light fades, the cabin warms up, the threshold is raised
    over UART and the driver checks the parking screen."""
    lines = """
    0 lux 320
    0 temp 23
    3 temp 26
    5 S4
    6 S5
    9 lux 120
    12 lux 45
    14 S4
    15 S4
    18 S4
    21 uart 28
    22 temp 27
    25 S6
    26 uart high
    27 temp 29
    """.splitlines()
    return parse_events(lines)


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        with open(argv[1]) as handle:
            events = parse_events(handle)
    else:
        events = demo_events()
    rows = simulate(events)
    print(f"{'t (s)':>6}  {'event':<28} {'screen':<17} {'lights':<6} {'fan':<9} window")
    for t, text, b in rows:
        fan = "on" if b.fan_on else ("suspended" if b.fan_requested else "off")
        window = "open" if b.window_open else ("closed" if b.window_steps == 0 else f"{b.window_steps} steps")
        print(f"{t:>6.1f}  {text:<28} {b.screen:<17} {'on' if b.headlights_on else 'off':<6} {fan:<9} {window}")
    print()
    print(f"Window: {WINDOW_STEPS} steps = {window_angle_deg():.1f}° of the motor shaft, "
          f"about {window_mm_per_step() * 1000:.1f} µm of travel per step")
    print("Assumptions: " + "; ".join(ASSUMPTIONS) + ".")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
