"""Behavioral model of the parking sensor logic of the vehicle prototype.

The model follows the behavior described in the project README:

* the HC-SR04 echo time is converted to a distance;
* three valid readings are averaged into one measurement;
* each measurement is classified into one of five zones;
* the displayed zone changes only after two consecutive measurements agree.

The zone table (LED count and buzzer pattern) is the one listed in the README.
Values that the README does not give, such as the valid sensor range and the
speed of sound, are parameters with typical HC-SR04 values.

Usage:
    python parking_model.py                 run a built-in approach scenario
    python parking_model.py distances.csv   simulate a CSV with one distance
                                            in cm per line (raw readings)
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from typing import Iterable, Iterator, Optional

SPEED_OF_SOUND_CM_PER_US = 0.0343  # dry air at about 20 °C
MIN_VALID_CM = 2.0
MAX_VALID_CM = 400.0
READINGS_PER_MEASUREMENT = 3
CONFIRMATIONS = 2


@dataclass(frozen=True)
class Zone:
    name: str
    upper_cm: Optional[float]  # inclusive upper bound, None for the last zone
    leds: int
    beep_ms: Optional[int]  # beep length, None when the buzzer is off
    period_ms: Optional[int]  # beep period, None for off or continuous


# Ordered from the closest to the farthest zone.
ZONES = (
    Zone("Critical", 10.0, 5, None, None),
    Zone("Near", 25.0, 4, 50, 180),
    Zone("Medium", 50.0, 3, 50, 400),
    Zone("Far", 80.0, 2, 50, 900),
    Zone("Free", None, 1, None, None),
)


def echo_to_cm(echo_us: float, speed_cm_per_us: float = SPEED_OF_SOUND_CM_PER_US) -> float:
    """Convert an HC-SR04 echo pulse width in microseconds to a distance in cm."""
    if echo_us < 0:
        raise ValueError("echo time cannot be negative")
    return echo_us * speed_cm_per_us / 2.0


def is_valid(distance_cm: Optional[float]) -> bool:
    """Return True when a raw reading is inside the usable sensor range."""
    return distance_cm is not None and MIN_VALID_CM <= distance_cm <= MAX_VALID_CM


def classify(distance_cm: float) -> Zone:
    """Return the zone of a distance in cm."""
    for zone in ZONES:
        if zone.upper_cm is None or distance_cm <= zone.upper_cm:
            return zone
    raise AssertionError("unreachable: the last zone has no upper bound")


def buzzer_duty(zone: Zone) -> float:
    """Fraction of time the buzzer is on in a zone."""
    if zone.beep_ms is None:
        return 1.0 if zone.leds == len(ZONES) else 0.0
    return zone.beep_ms / zone.period_ms


def measurements(raw_cm: Iterable[Optional[float]],
                 n: int = READINGS_PER_MEASUREMENT) -> Iterator[float]:
    """Average every n valid raw readings, skipping invalid ones."""
    batch: list[float] = []
    for value in raw_cm:
        if not is_valid(value):
            continue
        batch.append(value)
        if len(batch) == n:
            yield sum(batch) / n
            batch.clear()


class ZoneFilter:
    """Changes the shown zone only after consecutive measurements agree."""

    def __init__(self, confirmations: int = CONFIRMATIONS):
        if confirmations < 1:
            raise ValueError("confirmations must be at least 1")
        self.confirmations = confirmations
        self.shown: Optional[Zone] = None
        self._candidate: Optional[Zone] = None
        self._count = 0

    def update(self, distance_cm: float) -> Zone:
        zone = classify(distance_cm)
        if self.shown is None:
            self.shown = zone
            return zone
        if zone == self.shown:
            self._candidate, self._count = None, 0
            return self.shown
        if zone == self._candidate:
            self._count += 1
        else:
            self._candidate, self._count = zone, 1
        if self._count >= self.confirmations:
            self.shown = zone
            self._candidate, self._count = None, 0
        return self.shown


def simulate(raw_cm: Iterable[Optional[float]]) -> list[tuple[float, Zone]]:
    """Return (averaged distance, shown zone) for every measurement."""
    zone_filter = ZoneFilter()
    return [(d, zone_filter.update(d)) for d in measurements(raw_cm)]


def approach_scenario() -> list[Optional[float]]:
    """Raw readings of an obstacle moving from 120 cm to 6 cm and stopping there,
    with echo timeouts and out of range spikes."""
    raw: list[Optional[float]] = []
    distance = 120.0
    step = 0
    while distance >= 6.0:
        raw.append(distance)
        if step % 7 == 3:
            raw.append(None)  # echo timeout
        if step % 11 == 5:
            raw.append(0.5)  # reading below the sensor range
        distance -= 1.5
        step += 1
    raw.extend([6.0] * 9)
    return raw


def read_csv(path: str) -> list[Optional[float]]:
    values: list[Optional[float]] = []
    with open(path, newline="") as handle:
        for row in csv.reader(handle):
            if not row or not row[0].strip():
                continue
            try:
                values.append(float(row[0]))
            except ValueError:
                values.append(None)  # header or unreadable cell
    return values


def main(argv: list[str]) -> int:
    raw = read_csv(argv[1]) if len(argv) > 1 else approach_scenario()
    rows = simulate(raw)
    print(f"{'#':>3}  {'distance (cm)':>13}  {'raw zone':<9} {'shown zone':<10} LEDs  buzzer")
    for i, (d, shown) in enumerate(rows, 1):
        raw_zone = classify(d).name
        duty = buzzer_duty(shown)
        print(f"{i:>3}  {d:>13.1f}  {raw_zone:<9} {shown.name:<10} {shown.leds:>4}  {duty:5.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
