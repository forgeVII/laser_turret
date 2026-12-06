# Laser + Ballistic Turret Digital Twin (Wokwi STM32 + 60 FPS Python Dashboard)

Synchronized Digital Twin of the Multi-Input Laser Turret combining an **STM32F103C8T6 Blue Pill simulation in Wokwi** (`diagram.json` + `src/main.cpp`) with a **60 FPS Python 3D Ballistic Dashboard** (`dashboard/dashboard.py`).

| Wokwi STM32 Circuit (`diagram.json`) | 60 FPS 3D Ballistic Dashboard (`dashboard.py`) |
|---|---|
| ![Wokwi STM32 Digital Twin Circuit](../media/diagrams/digital-twin-wokwi-circuit.png) | ![3D Ballistic Digital Twin Dashboard](../media/diagrams/digital-twin-dashboard.jpg) |

---

## Key Features

- **Manual-First Startup Sync (Wokwi + Dashboard):** Both Wokwi and the Python Dashboard boot in **Manual Mode**. One static target spawns at a time; Wokwi LCD `0x27` displays target coordinates (`X, Y, Z`), crosswind (`W`), muzzle speed (`v`), and required target angles (`SET PAN / TLT`) plus live directional hints (`P->R / P<-L`, `T:UP^ / T:DNv`).
- **Hands-Off Auto Mode:** Toggle `MAN/AUTO` (`PB8` on Wokwi or `M` in Dashboard) to let the STM32 autonomously track and lead static targets in 3D crosswind + drag and fire sequential shots once aligned.
- **3D Quadratic Air Drag & Sideways Crosswind (`k_d`, `W_x`):**
  - Each static target assigns quadratic drag `k_d` (`0.010–0.016 /m`) and sideways crosswind `W_x` (`-14.0` to `+13.5 m/s`).
  - Aiming requires compensating **both** gravity/drag vertical drop (aim above target) and lateral wind drift (aim sideways into the wind) using coupled 3D solvers on STM32 (`solveBallistics`) and RK4 simulation on Python (`ballistics.py`).
- **Triple Synchronized Views:** 2.5D Battlefield Viewport (straight red optical laser vs. wind-curved cyan ballistic arc) + Top-Down Radar (`X / Pan ±50°`) + Wide Side Elevation Profile (`Y / Tilt + Z Height`).

---

## Hardware Architecture in Wokwi (`diagram.json`)

| Peripheral | Pin(s) | Purpose |
|---|---|---|
| **Pan Servo X** | `PA1` | Locked travel `50..150°` (centre `100°`) |
| **Tilt Servo Y** | `PA0` | Locked travel `40..140°` (centre `80°`) |
| **Cannon Trigger Servo** | `PA8` | Rest `20°`, Pull `75°` on fire |
| **Laser LED** | `PA2` (`220 Ω` → LED → `GND`) | Pulse-blinks while armed (`460/240 ms`), rapid-blinks (`140 ms`) on shoot-down |
| **Manual Analog Stick** | `PA3` (`HORZ`), `PA4` (`VERT`), `PB1` (`SEL`), `3V3` | Smooth quadratic + ramp gimbal control; click `SEL` to fire |
| **Bullet Speed Potentiometer** | `PB0` (`3V3`) | Live muzzle velocity `v0` (`35–95 m/s`) |
| **Ultrasonic Rangefinder (HC-SR04)** | `PB10` (`TRIG`), `PB11` (`ECHO`) | Live distance override (`2–72 m`) |
| **Dual 20×4 I2C LCDs** | `PB6` (`SCL`), `PB7` (`SDA`) | `0x27` Target & Aim Guide + `0x26` Live Pan/Tilt & Hit Readout |
| **Control Pushbuttons** | `PB5` (`SHOOT`), `PB9` (`NEXT TGT`), `PB8` (`MAN/AUTO`) | Hardware triggers synced with dashboard |
| **4 Status LEDs** | `PB12`–`PB15` | Detected (Yellow), Shoot Down (Green), Out of Range (Orange), On-Target/Manual (Blue) |
| **USART1 Serial Link** | `PA9` (`TX`), `PA10` (`RX`) @ `115200` | `MCU,...` 23-field stream (`~40 Hz`) + bidirectional dashboard control |

---

## Quick Start

1. Build STM32 firmware inside `digital_twin/`:
   ```powershell
   pio run
   ```
2. Open `digital_twin/diagram.json` in VS Code and click Wokwi **Play**.
3. Launch the 60 FPS Dashboard connected to Wokwi RFC2217 (`rfc2217://localhost:4000`):
   ```powershell
   .\run_dashboard.bat
   ```
   Or preview offline in built-in demo mode:
   ```powershell
   python dashboard\dashboard.py --demo
   ```

## Dashboard Controls

| Key / UI | Action |
|---|---|
| `M` | Toggle `MANUAL` ↔ `AUTO` mode (synced with Wokwi `PB8`) |
| `N` | Spawn next static target (synced with Wokwi `PB9`) |
| `Space` / Click `[SPACE] FIRE SHOT` | Pull cannon trigger / fire projectile |
| `-` / `+` buttons | Adjust muzzle speed (`v0`), air drag (`k_d`), and crosswind (`W_x`) |
| `/` | Enter direct STM32 serial command (`E x,y,z`, `V 65`, `F`, `N`, `M`, `A`) |
| `F11` | Toggle fullscreen |
