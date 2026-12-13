# ESP32 Vehicle Prototype

Bench prototype that simulates four automotive functions on the ESP32 of the PAT-DAELN v2.1 board: parking sensor, automatic headlights, automatic air conditioning and power window. The 3D printed PLA body is inspired by the Volkswagen Type 2, with each side dedicated to one subsystem.

![Front of the vehicle: SolidWorks model and 3D printed prototype](images/front-cad-vs-prototype.png)

## Overview

Lab project of the Microcontroller Systems course (ELN76B) at UTFPR, 2026. The four subsystems run in a single firmware. The S4 button cycles through four OLED screens (headlights, windows, air conditioning, parking), the S5 and S6 buttons open and close the window from any screen, and the air conditioning threshold is set over UART. Every subsystem passed its bench test.

## Subsystems

| Subsystem | Hardware | Behavior |
|---|---|---|
| Parking sensor | HC-SR04 (ECHO through a 1 kΩ / 2 kΩ divider), 5 LEDs, buzzer | Five distance zones instead of the three required, average of three valid readings, zone changes only after two consecutive readings agree |
| Automatic headlights | BH1750 light sensor (I2C, 0x23) | LEDs turn on below 50 lux, threshold found experimentally |
| Air conditioning | DHT11, 30 mm DC fan through the L293D | Fan on above the threshold (25 °C by default, changeable over UART), DHT11 read every 2 s |
| Power window | 28BYJ-48 with a printed rack and pinion | 694 steps (about 122°) move the window about 20 mm, one press opens or closes fully |

Parking zones:

| Zone | Distance | LEDs | Buzzer |
|---|---|---|---|
| Free | over 80 cm | 1 | off |
| Far | 50 to 80 cm | 2 | 50 ms every 900 ms |
| Medium | 25 to 50 cm | 3 | 50 ms every 400 ms |
| Near | 10 to 25 cm | 4 | 50 ms every 180 ms |
| Critical | 10 cm or less | 5 | continuous |

![Placement of the subsystems in the body](images/subsystem-layout.jpg)

## Design notes

- **Shared pin:** GPIO 17 drives both the fan (L293D) and the fifth parking LED, so the firmware suspends the fan while the parking screen is active.
- **Boot pins:** GPIO 15 and GPIO 12 are driven low first thing in `setup()`, which allows GPIO 12 to be used as the HC-SR04 trigger.
- **I2C side effect:** the auxiliary transistors of the board are switched off after every OLED update, without touching the headlight LEDs.
- **Power:** 3.3 V from the board for the BH1750, DHT11 and OLED, and an external 5 V supply for the HC-SR04, the fan and the stepper motor, with common ground.

## Mechanical design

The body was modeled in SolidWorks and printed in PLA, 150 x 140 x 120 mm and about 200 g. The power window uses a 23-tooth rack driven by a 24-tooth gear on the motor shaft, with printed guides that act as end stops.

| Window mechanism | Right side (window opening) |
|---|---|
| ![Power window rack and pinion, down and up](images/power-window-rack.jpg) | ![Right side: model and prototype](images/right-side-cad-vs-prototype.jpg) |
| **Left side (HC-SR04 and BH1750)** | **Top (PAT-DAELN board)** |
| ![Left side: model and prototype](images/left-side-cad-vs-prototype.jpg) | ![Top view: model and prototype](images/top-cad-vs-prototype.jpg) |

## Limitations

- The fan is only switched on and off, without PWM.
- The window has no physical end switches; its position comes only from step counting.
- Each parking reading blocks the loop for up to 900 ms, pausing UART, the DHT11 and the S4 button.
- The fan and the parking sensor cannot work at the same time because of the shared GPIO 17.

## Parking sensor model (simulation only)

Added in December 2026, after the original project. [`tools/parking_model.py`](tools/parking_model.py) is a Python model of the parking sensor logic described above: echo time to distance, average of three valid readings, the five zones of the table, and a zone change only after two consecutive measurements agree. It is a simulation only, written from this README, and was not tested on hardware or compared with the original firmware. Values the README does not give are parameters with typical HC-SR04 values: valid range 2 to 400 cm, speed of sound 0.0343 cm/µs, and zone limits counted as inclusive upper bounds (for example, exactly 25 cm is Near).

Run the built-in scenario, an obstacle approaching from 120 cm to 6 cm with echo timeouts and out of range readings:

```
python vehicle-prototype/tools/parking_model.py
```

Or simulate raw readings from a CSV file with one distance in cm per line:

```
python vehicle-prototype/tools/parking_model.py readings.csv
```

The output lists each averaged distance, its raw zone, the zone shown after filtering, the LED count and the buzzer duty cycle. Tests run with `python -m unittest discover -s vehicle-prototype/tools` and on every push through GitHub Actions. Only the Python standard library is needed.

## Body functions model (simulation only)

Added in December 2026, after the original project. [`tools/body_model.py`](tools/body_model.py) is a Python model of the other three subsystems and the screen logic described above: the S4 button cycling through the four screens, the headlights below 50 lux, the fan above the threshold (25 °C by default, changeable over UART) with the DHT11 read every 2 s, the fan suspended on the parking screen because of the shared GPIO 17, and the power window opened by S5 and closed by S6 from any screen with 694 counted steps. It is a simulation only, written from this README, and was not tested on hardware or compared with the original firmware. The README does not give the UART command format, so the model reads a plain number in °C; this and the other details it does not give, such as the window starting closed, are listed as assumptions in the script. As a consistency check, 694 full steps of the 28BYJ-48 (2048 steps per turn) give 122.0°, the angle stated above.

Run the built-in scenario, with the light fading, the cabin warming up, a visit to the parking screen and a threshold change over UART:

```
python vehicle-prototype/tools/body_model.py
```

Or replay a text file of timed events, one per line, such as `12 lux 45`, `22 temp 27`, `21 uart 28` or `25 S6`:

```
python vehicle-prototype/tools/body_model.py events.txt
```

The output lists each event with the screen, the headlights, the fan (on, off or suspended) and the window position after it. Tests run with `python -m unittest discover -s vehicle-prototype/tools` and on every push through GitHub Actions. Only the Python standard library is needed.

## Files

The firmware is not included in this repository; this folder documents the design and the results.

## Credits

Lab project of the Microcontroller Systems course at UTFPR by Felipe Martins and Gabriela Bosco Azevedo.
