# Multi-Input Laser Turret

![Platform](https://img.shields.io/badge/Platform-STM32F103C8T6-blue)
![Link](https://img.shields.io/badge/Link-ESP32%20Wi--Fi-green)
![License](https://img.shields.io/badge/License-MIT-green)
![Version](https://img.shields.io/badge/Version-v1-orange)

**Two servos, one laser, and a PC that sees. The aiming, the wireless bridge, the hardware interfacing, and the safety watchdog are all built and bench-verified here — not bought as a kit.**

This is a PC-driven pan/tilt laser turret built on a **"PC = Brain, MCU = Muscle"** architecture. The PC runs vision and tilt-first aiming, an ESP32 SoftAP carries commands over Wi-Fi (`192.168.4.1:8888`) so no USB cable ties the PC to the turret, and an STM32 Blue Pill drives the two servos and transistor-switched laser. Tracking runs on a hand, a head, or a target (hand/face/body) in a separate front camera.

The beam only stays on while a valid link is present. Lose the connection and the laser drops in **2 seconds** while the gimbal holds its last position. No auto-park, no rest, no fold.

> **Safety:** keep the beam away from eyes. `Space`, `F`, and `Esc` are the kill switches.

---

## Demo

[![Laser turret short](https://img.youtube.com/vi/UFWoeOp6Qgk/0.jpg)](https://youtube.com/shorts/UFWoeOp6Qgk)
Merged working + build short — tracking, wireless link, and bench testing.

---

## Build Photos

| Photo | Description |
|---|---|
| ![Turret](media/photos/01-turret-overview.jpg) | Finished turret assembly (STM32 Blue Pill, dual SG90 gimbal, 5 V TTL laser) |

An existing external dual-rail 5 V bench supply was used for testing. Its photo, rail map, and bring-up notes live separately in [forgeVII/Portable-Bench-PSU](https://github.com/forgeVII/Portable-Bench-PSU).

---

## Overview

| Property | Value |
|---|---|
| **MCU** | STM32F103C8T6 (Blue Pill, `Arduino_STM32` core via ST-Link) |
| **Motion** | 2× SG90 servo — sub-degree `5 ms` interpolation (`544–2400 µs`) |
| **Beam** | 650 nm 5 V TTL laser via `PA2 → 1 kΩ → BC547` low-side switch |
| **Link** | ESP32 SoftAP `TURRET_LINK` → TCP `192.168.4.1:8888` → UART0 (`115200 8N1`) |
| **Vision** | MediaPipe hand + face + pose on the PC (background thread) |
| **Travel** | X `50..150` (centre `100`), Y `40..140` (centre `80`) |
| **Watchdog** | `2 s` no-link → laser OFF, position held (`0.8 s` PC heartbeat) |
| **Power** | Dual 5 V rails (logic + `5 V / 2 A` actuator), single common GND |

---

## System Architecture

![Three-Tier Architecture and Signal Flow](media/diagrams/architecture-signal-flow.png)

### Aim pipeline

1. The PC detects a hand, face, or body torso in the active camera frame.
2. Normalized camera coordinates map to a wall point at the selected `DISTANCE_CM` (default `90 cm`, accounting for `1 cm` forward / `1 cm` down camera-to-laser offset) and solve tilt-first inverse kinematics.
3. The result is sent as `S<pan>,<tilt>\n`: clamp to safe envelope, drive servos, and hold the laser ON. `F\n` turns the laser OFF and holds.
4. Losing a target holds the last aim — nothing snaps back to centre.

### Command protocol (`115200`, `8N1`, newline-terminated ASCII)

| Command | Example | Action |
|---|---|---|
| `S<pan>,<tilt>\n` | `S110,60\n` | Engage — clamp X (`50..150`) and Y (`40..140`), move servos, laser ON, reset `2 s` watchdog |
| `F\n` | `F\n` | Release — laser OFF immediately, hold position (no auto-park), reset `2 s` watchdog |
| `H\n` | `H\n` | Print pin summary, limits, and diagnostics over `Serial1 → TCP` (does not feed watchdog) |

---

## Electronic Interface & Pin Map

![Electronic Interface, Pin Map and Low-Side Laser Driver](media/diagrams/circuit-interface.png)

### Circuit Schematic (STM32 Blue Pill, 12-Pin Interface Header & BC547 Driver)

![Turret Circuit Schematic and Header Pin Allocation](media/diagrams/turret-schematic.jpg)

### Locked STM32 GPIO & Interface Header

| Pin / Header | Function | Electrical Connection |
|---|---|---|
| **PA1** | Servo X — pan | PWM out (`544–2400 µs`, `50..150°`) |
| **PA0** | Servo Y — tilt | PWM out (`544–2400 µs`, `40..140°`) |
| **PA2** | Laser ON/OFF | `3.3 V` out → `1 kΩ` → BC547 base (emitter GND, collector laser `−`, laser `+` to `5 V`) |
| **PA9** | UART1 TX | Header Pin 4 → ESP32 `GPIO3` (`UART0 RX`) |
| **PA10** | UART1 RX | Header Pin 3 ← ESP32 `GPIO1` (`UART0 TX`) |
| **PA13 / PA14** | SWDIO / SWCLK | Reserved for ST-Link V2 flashing/debug |
| **Header 1, 2, 5** | Power & GND | Pin 1: Fixed `5 V` logic; Pin 2: `5 V / 2 A` actuator rail; Pin 5: Common GND |

- USB measured only `4.80 V / ~0.7 A` — insufficient for two servos plus the laser, so separate logic and actuator rails share a single common ground.
- Never double-feed the Blue Pill simultaneously from Header Pin 1 and ST-Link/USB `5 V`.
- The HC-SR04 ultrasonic module was evaluated and discarded; it is not part of the build.

---

## Tilt-First Kinematics & Safe Envelope

![Tilt-First Kinematic Chain and Safe Working Envelope](media/diagrams/kinematics-envelope.png)

Because the Y (tilt) servo is bolted to the base (`2.5 cm` above floor) and carries the X (pan) servo (`-2.5, 0, +2.5 cm`), with the laser mounted `(+2.5, 0, -1.5 cm)` relative to pan, the laser tip sits at `(0, 0, +1.0 cm)` directly above the tilt axis. Tilting pitches the pan axis itself, coupling azimuth and elevation (`common/kinematics.py` solves exact tilt-first FK/IK).

- **X (Pan):** clamped to `50..150` (centre `100`, reduced `10°` per side for clearance).
- **Y (Tilt):** clamped to `40..140` (centre `80`; below `40` the laser dips into the mount and is occluded).
- **`R` Frame-Centre Calibration:** Press `R` in any mode to hold frame centre with laser ON, fine-trim with arrow keys (`8°/s`, clamped to `±10°`), and press `R` again to apply degree-space bias (`Z` zeroes bias).

---

## Modes and Controls

| Key | Action |
|---|---|
| `1` | **MANUAL** — USB HID sticks (`G` toggles `STICK↔KEY`), arrows, `Space` arm, `B` toggles `KEY [PROJ]` (manual `D`/`v0` + auto drag/wind + `Enter` fire w/ 2× laser blink) |
| `2` | **HAND / FACE** tracking on the user webcam (`T` toggles source; closed `FIST` arms hand mode) |
| `3` | **ENEMY TRACK** on front/target camera (`T` cycles `HAND → FACE → BODY`; largest bbox wins) |
| `Space` | MANUAL arm toggle — controls real laser + motion (defaults OFF on startup) |
| `F` | Laser OFF, hold position |
| `R` / `Z` | Frame-centre calibration hold + safe `8°/s` trim / zero active bias |
| `N` / `[` `]` | Enter exact target distance (cm) / nudge `±10 cm` |
| `C` | Recentre head + aim (`X100 Y80`) |
| `P` / `M` / `H` | Toggle draggable webcam PIP / vision overlay / wall dot |
| `L` / `Tab` / `Esc` | Reconnect bridge / camera setup / quit |

Full key map, calibration constants, and UI details are in [`CONTEXT.md`](CONTEXT.md).

---

## Bench Verification & Fault Diagnosis

| Issue Found | Root Cause Isolated | Verified Fix |
|---|---|---|
| Stepped "dot-dot" motion & tilt judder | `J1–J4` sweeps + physical X/Y servo swap proved fault did not follow a servo (loose horn); rail check ruled out brown-out; `write(int)` + `20 ms` blocking `Serial` print | Refitted servo horns; upgraded to `5 ms` sub-degree `writeMicroseconds()` (`0.3°` deadband floor) + `100 ms` state-change-only telemetry |
| ESP32 failed to boot on power-on | Manual `EN` tap & OTA reboot worked; missing POR RC on `EN` + earlier `SD1/SD0` short & GND fault | Cleared `SD1/SD0` short & GND; `10 kΩ` pull-up + `100 nF` to GND on `EN` |
| Help (`H`) reply truncated at `~363 B` | Per-byte `Serial1.printf` debug starved `115200` `UART0` RX during bursts | Removed per-byte prints; chunked `UART → TCP` writes to `128 B` (full `494 B` intact) |
| Intermittent laser drop at idle | Loose `PA2 → 1 kΩ → BC547` base wire after rewiring | Reseated base driver jumper; laser stable `>18 s` idle |
| X servo jammed near `0°` in `R` trim | Old `55°/s` trim drove X into end-stop, breaking an internal solder joint | Repaired servo joint; capped `R` trim to `8°/s` (`±10°` clamp) + `Z` zero key |
| `BODY` mode false positives | `0.30` Pose Lite confidence locked onto background clutter | Raised confidence to `0.65` with `≥10/33` landmarks, `≥3/4` torso, area `≥4%`, & 2-frame guard |

---

## Digital Twin & 3D Ballistic Simulation (`digital_twin/` + Mode 1 `KEY [PROJ]`)

Before or alongside running the physical hardware rig, the full system is simulated and verified using a **Wokwi STM32 Digital Twin** paired with a **60 FPS Python 3D Ballistic Dashboard** (`digital_twin/`):

| Wokwi STM32 Blue Pill Circuit (`digital_twin/diagram.json`) | 60 FPS 3D Ballistic Dashboard (`digital_twin/dashboard/dashboard.py`) |
|---|---|
| ![Wokwi STM32 Digital Twin Circuit](media/diagrams/digital-twin-wokwi-circuit.png) | ![3D Ballistic Digital Twin Dashboard](media/diagrams/digital-twin-dashboard.jpg) |

- **STM32 Wokwi Twin (`digital_twin/src/main.cpp`):** Boots in Manual Mode with dual `20×4` I2C LCDs (`0x27` enemy/aim guide + `0x26` live servo readout), analog joystick (`PA3/PA4/PB1`), speed pot (`PB0`), ultrasonic sensor (`PB10/PB11`), pan/tilt/trigger servos (`PA1/PA0/PA8`), blinking Laser LED (`PA2`), 4 status LEDs (`PB12–15`), and buttons (`PB5/PB8/PB9`). Supports hands-on Manual Mode and hands-off Auto Mode synced over serial (`115200` baud).
- **3D Quadratic Air Drag & Sideways Crosswind:** Coupled 3D RK4 solver (`digital_twin/dashboard/ballistics.py`) computes both upward elevation lead and sideways wind drift (`W_x`), rendered live across the 2.5D Battlefield, Top-Down Radar, and Wide Side Elevation views.
- **Physical Simulator Projectile Mode (`simulation/main.py` Mode 1 `KEY [PROJ]`):** Toggle `B` in Manual Key Mode to drive the real turret in a physical ballistic target challenge — assign target **Distance (`D`)** and **Bullet Speed (`v0`)** manually via HUD `-` / `+` / `SET` buttons, aim the real laser manually both upward and sideways into auto-assigned **Air Drag (`k_d`)** & **Crosswind (`W_x`)**, and fire with `Enter` (`2×` physical laser blink on Shoot-Down).

---

## Firmware and Software

| Folder | Target |
|---|---|
| `digital_twin/` | Wokwi STM32 Blue Pill firmware (`PlatformIO`) + 60 FPS 3D Ballistic Dashboard |
| `firmware/turret_main/` | STM32 sub-degree servo + laser + `2 s` watchdog + `J0–J8` diagnostics |
| `firmware/esp32_bridge/` | ESP32 SoftAP `TURRET_LINK` TCP-to-UART bridge + `ArduinoOTA` (port `3232`) |
| `firmware/esp32_bridge_archive/` | Old pre-AP/BT sketches — reference only |
| `simulation/` | PC DPI-aware Pygame tactical HUD, MediaPipe vision, tilt-first kinematics & Mode 1 `KEY [PROJ]` |
| `report/` | ECE hardcopy project report generator (`generate_report.py` → PDF) |

> *Note:* Firmware, Digital Twin, and PC vision/HUD code were developed with AI and internet assistance to meet our hardware and protocol specifications; hardware assembly, interfacing, power isolation, calibration, and bench fault isolation were carried out and verified directly on the rig.

---

## Quick Start

1. **Digital Twin (optional / demo first):** Build `digital_twin/` with `pio run`, start Wokwi on `digital_twin/diagram.json`, and run `digital_twin/run_dashboard.bat` (or `python digital_twin/dashboard/dashboard.py --demo`).
2. **Physical Turret:** Power the external dual-rail `5 V` supply and join PC Wi-Fi to the open `TURRET_LINK` network.
3. Run `python main.py` from `simulation/` (install dependencies from `simulation/requirements.txt`).
4. The simulator connects to `192.168.4.1:8888` automatically (`L` forces a reconnect).
5. `Tab` opens camera setup. `F9` windowed, `F10` fullscreen, `F11` toggle.

---

## Project Structure

```
laser_turret/
├── digital_twin/               # Wokwi STM32 circuit + firmware + 3D ballistic dashboard
├── firmware/
│   ├── turret_main/            # STM32 firmware
│   ├── esp32_bridge/           # Wi-Fi SoftAP bridge + OTA
│   └── esp32_bridge_archive/   # reference only
├── simulation/                 # PC sim, vision, kinematics, HUD, KEY [PROJ] mode
├── report/                     # Hardcopy project report PDF + figure generators
├── media/
│   ├── diagrams/               # architecture, circuit, kinematics & digital twin diagrams
│   └── photos/                 # build photos
├── CONTEXT.md                  # full technical source of truth
├── TRACKER.md                  # project milestone tracker & changelog
├── UI_HANDOVER.md              # HUD constraints and display architecture
├── MEDIA.md                    # media slots and video links
├── LICENSE
└── README.md
```

---

## What's Next

- Live re-test of `R` fine trim (`8°/s`, `±10°` clamp) and mode-3 target lock after recent direction fixes.
- 3D-printed enclosure and panel-mounted `EN` / `BOOT` / status LED controls.
- Face-ID mode (`common/face_ai.py`) parked pending 5-point landmark alignment.

---

## Built By

Harish Chand — `forgeVII`.

---

## License

MIT License — use freely, build your own, share what you make.
