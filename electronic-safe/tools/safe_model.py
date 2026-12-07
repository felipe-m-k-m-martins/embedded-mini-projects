"""Behavioral model of the electronic safe state machine.

The model follows the behavior described in the project README:

* five states: DESLIGADO, AGUARDANDO, MENU_USUARIO, MENU_NOVA_SENHA and
  MENU_CONFIRMA;
* the LIGAR command turns the safe on;
* two user passwords and a fixed master password, all with 6 digits;
* the master password opens an admin menu that changes either user password,
  with double confirmation;
* a wrong password costs a 60 ms beep and 2 s of inactivity, and the third
  consecutive wrong password sounds the alarm for 3 s;
* a correct password turns the hook 180 degrees (1024 full steps, 3 ms apart),
  keeps the safe open for 5 s and closes it again.

Details that the README does not give are choices of this model, listed in
ASSUMPTIONS below. The passwords used here are placeholders.

Usage:
    python safe_model.py              run a built-in serial session
    python safe_model.py session.txt  replay a text file with one serial
                                      line per row
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Tuple

PASSWORD_LENGTH = 6
MAX_WRONG_ATTEMPTS = 3
STEPS_PER_REV = 2048  # 28BYJ-48 in full-step drive
STEPS_180 = 1024
STEP_INTERVAL_S = 0.003
OPEN_PERIOD_S = 5.0
WRONG_BEEP_S = 0.060
WRONG_PAUSE_S = 2.0
ALARM_S = 3.0

ASSUMPTIONS = (
    "Input that is not exactly 6 digits is rejected without counting as an attempt.",
    "The wrong attempt counter resets after a correct password, the master password or the alarm.",
    "A confirmation that does not match keeps the old password and returns to AGUARDANDO.",
    "The 2 s pause after a wrong password starts after the 60 ms beep.",
)

DESLIGADO = "DESLIGADO"
AGUARDANDO = "AGUARDANDO"
MENU_USUARIO = "MENU_USUARIO"
MENU_NOVA_SENHA = "MENU_NOVA_SENHA"
MENU_CONFIRMA = "MENU_CONFIRMA"
STATES = (DESLIGADO, AGUARDANDO, MENU_USUARIO, MENU_NOVA_SENHA, MENU_CONFIRMA)


def is_password(text: str) -> bool:
    """Return True when a serial line has the password format (6 digits)."""
    return len(text) == PASSWORD_LENGTH and text.isdigit()


def steps_for_angle(angle_deg: float) -> int:
    """Full steps of the 28BYJ-48 needed to turn the hook by an angle."""
    return round(angle_deg / 360.0 * STEPS_PER_REV)


def motor_time_s(steps: int = STEPS_180, interval_s: float = STEP_INTERVAL_S) -> float:
    """Time to drive a number of steps at a fixed step interval."""
    return steps * interval_s


def open_cycle_s() -> float:
    """Time from a correct password until the safe is closed again."""
    return 2 * motor_time_s() + OPEN_PERIOD_S


@dataclass
class Event:
    state: str  # state after the line was handled
    message: str
    busy_s: float = 0.0  # time the safe spends before reading the next line


@dataclass
class SafeModel:
    users: Dict[int, Tuple[str, str]] = field(
        default_factory=lambda: {1: ("User 1", "111111"), 2: ("User 2", "222222")}
    )
    master: str = "999999"
    state: str = DESLIGADO
    wrong: int = 0
    _user_to_change: int = 0
    _new_password: str = ""

    def handle(self, line: str) -> Event:
        """Process one serial line and return what the safe does."""
        text = line.strip()
        handler = {
            DESLIGADO: self._off,
            AGUARDANDO: self._waiting,
            MENU_USUARIO: self._menu_user,
            MENU_NOVA_SENHA: self._menu_new,
            MENU_CONFIRMA: self._menu_confirm,
        }[self.state]
        return handler(text)

    def _event(self, message: str, busy_s: float = 0.0) -> Event:
        return Event(self.state, message, busy_s)

    def _off(self, text: str) -> Event:
        if text == "LIGAR":
            self.state = AGUARDANDO
            self.wrong = 0
            return self._event("turned on, waiting for a password")
        return self._event("ignored while off")

    def _waiting(self, text: str) -> Event:
        if not is_password(text):
            return self._event("rejected, a password has 6 digits")
        if text == self.master:
            self.wrong = 0
            self.state = MENU_USUARIO
            return self._event("admin menu, choose user 1 or 2")
        for name, password in self.users.values():
            if text == password:
                self.wrong = 0
                return self._event(f"access granted to {name}, open and close", open_cycle_s())
        self.wrong += 1
        if self.wrong >= MAX_WRONG_ATTEMPTS:
            self.wrong = 0
            return self._event("third wrong password, alarm", ALARM_S)
        left = MAX_WRONG_ATTEMPTS - self.wrong
        return self._event(f"wrong password, {left} attempt(s) left", WRONG_BEEP_S + WRONG_PAUSE_S)

    def _menu_user(self, text: str) -> Event:
        if text in ("1", "2"):
            self._user_to_change = int(text)
            self.state = MENU_NOVA_SENHA
            return self._event(f"type the new password of user {text}")
        return self._event("invalid choice, type 1 or 2")

    def _menu_new(self, text: str) -> Event:
        if not is_password(text):
            return self._event("rejected, a password has 6 digits")
        self._new_password = text
        self.state = MENU_CONFIRMA
        return self._event("type the new password again")

    def _menu_confirm(self, text: str) -> Event:
        self.state = AGUARDANDO
        if text == self._new_password:
            name, _ = self.users[self._user_to_change]
            self.users[self._user_to_change] = (name, text)
            return self._event(f"password of user {self._user_to_change} changed")
        return self._event("passwords do not match, nothing changed")


def run(lines: Iterable[str], model: SafeModel | None = None) -> List[Tuple[float, str, Event]]:
    """Replay serial lines and return (start time, line, event) for each one.

    Each line is handled as soon as the previous action has finished.
    """
    model = model or SafeModel()
    t = 0.0
    log = []
    for line in lines:
        if not line.strip():
            continue
        event = model.handle(line)
        log.append((t, line.strip(), event))
        t += event.busy_s
    return log


DEMO_SESSION = (
    "123456",   # ignored while off
    "LIGAR",
    "12345",    # wrong format
    "000000",
    "000001",
    "111111",   # user 1 opens the safe
    "000000",
    "000001",
    "000002",   # third wrong password in a row
    "999999",   # master password
    "2",
    "246810",
    "246810",
    "222222",   # old password of user 2 no longer works
    "246810",
)


def main(argv: List[str]) -> int:
    if len(argv) > 1:
        with open(argv[1], encoding="utf-8") as f:
            lines = f.read().splitlines()
    else:
        lines = list(DEMO_SESSION)
    print(f"{'t (s)':>7}  {'input':<8}  {'state':<16}  action")
    for t, line, event in run(lines):
        print(f"{t:7.3f}  {line:<8}  {event.state:<16}  {event.message}")
    print()
    print(f"hook travel: {steps_for_angle(180)} steps for 180 deg, "
          f"{motor_time_s():.3f} s each way")
    print(f"open cycle after a correct password: {open_cycle_s():.3f} s")
    print("model assumptions:")
    for item in ASSUMPTIONS:
        print(f"  - {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
