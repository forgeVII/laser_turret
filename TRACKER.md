# Laser Turret Project — Build & Feature Tracker

> **Project type:** Embedded Systems + PC Vision + Ballistic Digital Twin
> **Started:** 2026-09-04 · **Updated:** 2026-12-06
> **Status:** Physical wireless turret bench-verified; Wokwi 3D Ballistic Digital Twin & Mode 1 Projectile challenge upgraded and documented

---

## Project Identity

- **Name:** Multi-Input Laser Turret System
- **Philosophy:** PC = brain, MCU = muscle (plus a synchronized Wokwi + Python 3D Ballistic Digital Twin for full simulation before live hardware demonstration).
- **Physical Rig:** STM32F103C8T6 Blue Pill + 2× SG90 gimbal + 650 nm laser (BC547 low-side switch) + ESP32 SoftAP Wi-Fi bridge (`192.168.4.1:8888`).
- **Digital Twin (`digital_twin/`):** Wokwi STM32 Blue Pill circuit (dual 20×4 LCDs `0x27`/`0x26`, 3 servos, analog stick, speed pot, HC-SR04, blinking laser LED, 4 status LEDs, 3 buttons) synced with a 60 FPS Python 3D RK4 Ballistic Dashboard.

---

## Operating Modes (Current State)

### A. Wokwi + 3D Ballistic Digital Twin (`digital_twin/`)
- **Manual Mode (default startup on both Wokwi & Dashboard):** Spawns sequential static enemies (`1` at a time), computes 3D gravity + quadratic drag + crosswind aiming guide (`SET PAN / TLT` and `MV:` arrows on LCD `0x27`), operator aims via joystick (`PA3/PA4`), adjusts bullet speed (`PB0`) / range (`HC-SR04`), and fires cannon trigger (`PA8` / `Space` / `PB5`). Laser LED (`PA2`) pulse-blinks while aiming and rapid-blinks on shoot-down.
- **Auto Mode (`PB8` / `M`):** Completely hands-off autonomous tracking, 3D wind/drag lead compensation, and sequential target engagement synced live to the 3D Dashboard.

### B. Physical Turret Simulator (`simulation/main.py` → ESP32 Wi-Fi Bridge)
| # | Mode | Input / Behaviour | Status |
|---|---|---|---|
| 1 | Manual (`STICK` / `KEY`) | Analog stick (`STICK`) or arrows (`KEY`); `Space` arm toggle, `R` calibration trim, `Z` zero bias | Bench Verified |
| 1b | Manual Projectile (`KEY [PROJ]`, toggle `B`) | Static Target `A` on wall side; manual HUD controls for Distance (`D`) & Speed (`v0`) via `-`/`+`/`SET`; auto-assigned Air Drag (`k_d`) & Crosswind (`W_x`) requiring sideways + upward manual aiming to Point B; `2×` physical laser blink on shoot-down | Implemented & Verified |
| 2 | User Camera (`HAND` / `FACE`) | Webcam face-following (`FACE`) and hand tracking (`HAND`, closed `FIST` arms laser) | Bench Verified |
| 3 | Target / Enemy Track | Front DroidCam/IP stream tracking `HAND → FACE → BODY` (torso lock); holds last aim on target loss | Bench Verified |

---

## Hardware & Pin Summary

### Physical Turret (Locked Operational GPIO — `firmware/turret_main/`)
| Pin | Function | Notes |
|---|---|---|
| `PA1` | Servo X — pan | `544–2400 µs`, clamped `50..150°` (centre `100`) |
| `PA0` | Servo Y — tilt | `544–2400 µs`, clamped `40..140°` (centre `80`) |
| `PA2` | Laser ON/OFF | `3.3 V` → `1 kΩ` → BC547 low-side switch (`5 V` laser) |
| `PA9 / PA10` | UART1 TX / RX | `115200` baud ↔ ESP32 SoftAP bridge (`GPIO3/GPIO1`) |

### Wokwi Digital Twin Additional Peripherals (`digital_twin/`)
- `PA8`: Cannon trigger servo · `PA3/PA4/PB1`: Analog stick (`3.3 V`) · `PB0`: Speed pot (`35–95 m/s`, `3.3 V`) · `PB10/PB11`: HC-SR04 · `PB6/PB7`: Dual `20×4` I2C LCDs (`0x27`, `0x26`) · `PB5/PB8/PB9`: `SHOOT`, `MAN/AUTO`, `NEXT TGT` buttons · `PB12–15`: 4 Status LEDs · `PA2`: Blinking Laser LED (`220 Ω`).

---

## Demonstration & Handover Checklist

- [x] Dual-rail 5 V PSU power isolation & ST-Link STM32 bring-up ([Portable-Bench-PSU](https://github.com/forgeVII/Portable-Bench-PSU))
- [x] ESP32 AP-only Wi-Fi bridge (`TURRET_LINK`, `192.168.4.1:8888`) + ArduinoOTA
- [x] Sub-degree `5 ms` servo interpolation & `2 s` link-loss watchdog verified on bench
- [x] Upgraded Wokwi STM32 + 3D RK4 Drag/Crosswind Digital Twin synced in Manual/Auto modes
- [x] Physical Mode 1 `KEY [PROJ]` (manual Speed/Distance buttons, auto Drag/Wind, 2× laser blink)
- [x] Updated README, CONTEXT, MEDIA, TRACKER & Academic Hardcopy Report (`report/Multi_Input_Laser_Turret_Report.pdf`)
- [ ] Live hardware demonstration: Digital Twin → Mode 1 (Stick + KEY [PROJ]) → Mode 2 (Face / Hand) → Mode 3 (Enemy)

---

## Change Log

| Date | Change |
|---|---|
| 2026-09-04 | Initial planning session, modes & architecture locked, baseline Python simulator created. |
| 2026-11-19 | Mechanical re-alignment (`X50..150`, `Y40..140`), `5 ms` sub-degree servo interpolation, tilt-first `kinematics.py`, `J0–J8` diagnostics. |
| 2026-11-23 | ESP32 AP-only Wi-Fi bridge (`192.168.4.1:8888`) + OTA, tactical green HUD + gimbal scope, pushed to `forgeVII/laser_turret`. |
| 2026-12-06 | Upgraded Wokwi + Python 3D Digital Twin (dual `20×4` LCDs, manual-first startup + synced Auto mode, smooth precision joystick, cannon trigger servo, clean Wokwi wiring with `3.3 V` stick/pot rails, blinking normal Laser LED, 3D quadratic drag + sideways crosswind). |
| 2026-12-06 | Added 3D Drag & Crosswind projectile challenge to physical `simulation/main.py` Mode 1 `KEY [PROJ]` (manual `DIST`/`SPD` HUD buttons, auto drag/wind, `2×` physical laser blink), updated all docs + report PDF with sequence demonstration guide. |
