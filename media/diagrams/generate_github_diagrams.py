"""Generate crisp hardware & architecture diagrams for GitHub README."""
import os
import shutil
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(SCRIPT_DIR))
REPORT_DIR = os.path.join(REPO_DIR, "report")


def copy_existing_diagrams():
    shutil.copyfile(
        os.path.join(REPORT_DIR, "fig_architecture.png"),
        os.path.join(SCRIPT_DIR, "architecture-signal-flow.png"),
    )
    shutil.copyfile(
        os.path.join(REPORT_DIR, "fig_kinematics.png"),
        os.path.join(SCRIPT_DIR, "kinematics-envelope.png"),
    )
    print("Copied architecture-signal-flow.png and kinematics-envelope.png")


def make_circuit_interface_diagram():
    fig, ax = plt.subplots(figsize=(9.8, 5.2), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")

    ax.text(50, 57.5, "Electronic Interface, Pin Map & Low-Side Laser Driver",
            ha="center", va="center", fontsize=12, fontweight="bold",
            fontfamily="serif", color="#111111")

    def box(x, y, w, h, title, lines, hcol="#222222", bcol="#F8F9FA", line_step=2.75):
        outer = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1.0",
                               linewidth=1.2, edgecolor="#1A1A1A", facecolor=bcol)
        ax.add_patch(outer)
        hh = 4.4
        hdr = FancyBboxPatch((x, y + h - hh), w, hh,
                             boxstyle="round,pad=0.3,rounding_size=0.9",
                             linewidth=1.0, edgecolor="#1A1A1A", facecolor=hcol)
        ax.add_patch(hdr)
        ax.text(x + w / 2, y + h - hh / 2, title, ha="center", va="center",
                fontsize=8.6, fontweight="bold", fontfamily="serif", color="white")
        sy = y + h - hh - 2.4
        for i, ln in enumerate(lines):
            ax.text(x + w / 2, sy - i * line_step, ln, ha="center", va="center",
                    fontsize=7.5, fontfamily="serif", color="#111111")

    # External Dual-Rail Supply (Top Left)
    box(2, 32.5, 26, 17, "EXTERNAL 5 V BENCH SUPPLY",
        [
            "(Used for testing; separate PSU repo)",
            "Pin 1: Fixed 5 V Logic Rail",
            "Pin 2: 5 V / 2 A Actuator Rail",
            "Pin 5: Single Common GND",
        ], hcol="#555555", bcol="#F2F2F2")

    # ESP32 Bridge (Bottom Left)
    box(2, 7.5, 26, 19.5, "ESP32 SoftAP BRIDGE",
        [
            "SSID: TURRET_LINK (192.168.4.1)",
            "TCP Port: 8888 | OTA: 3232",
            "GPIO1 (TX) -> Header Pin 3",
            "GPIO3 (RX) <- Header Pin 4",
            "EN: 10 kR pull-up + 100 nF GND",
        ], hcol="#2D4F38", bcol="#F4F8F5")

    # STM32 Blue Pill (Center, sits cleanly below top actuator rail)
    box(36, 13.5, 27, 32.5, "STM32F103C8T6 (BLUE PILL)",
        [
            "5 V Pin <- Logic Rail (Pin 1)",
            "GND <- Common GND (Pin 5)",
            "PA10 (UART1 RX) <- ESP32 TX",
            "PA9  (UART1 TX) -> ESP32 RX",
            "PA1  (PWM Out)  -> X / Pan Servo",
            "PA0  (PWM Out)  -> Y / Tilt Servo",
            "PA2  (3.3V Out) -> Laser Switch",
            "PA13 / PA14: SWDIO / SWCLK",
            "2 s Watchdog -> Laser OFF, Hold",
        ], hcol="#1F3A52", bcol="#F4F7FA", line_step=2.85)

    # Servos (Top Right)
    box(71, 33.5, 27, 16, "2x SG90 SERVOS",
        [
            "V+ <- 5 V / 2 A Actuator Rail",
            "GND <- Common GND",
            "X (Pan): PA1 | 50..150 deg (C=100)",
            "Y (Tilt): PA0 | 40..140 deg (C=80)",
        ], hcol="#444444", bcol="#F6F6F6", line_step=2.65)

    # Laser Low-Side Driver (Bottom Right)
    box(71, 7.5, 27, 21, "BC547 LOW-SIDE LASER DRIVER",
        [
            "PA2 (3.3 V) -> 1 kOhm -> BC547 Base",
            "BC547 Emitter -> Common GND",
            "BC547 Collector -> Laser (-)",
            "Laser (+) -> 5 V Actuator Rail",
            "650 nm 5 V TTL Laser Module",
            "3.3 V GPIO safely switches 5 V load",
        ], hcol="#7A1F1F", bcol="#FDF4F4", line_step=2.55)

    # Connections
    def conn(p1, p2, lbl="", lpos=None, style="-|>", ls="-", col="#111111"):
        arr = FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=12,
                              linewidth=1.3, linestyle=ls, color=col)
        ax.add_patch(arr)
        if lbl and lpos:
            ax.text(lpos[0], lpos[1], lbl, ha="center", va="center",
                    fontsize=7.2, fontweight="bold", fontfamily="serif",
                    bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="#888888", lw=0.6))

    # Logic 5V to STM32 & ESP32
    conn((28.4, 39.5), (35.6, 39.5), "5V Logic", (32.0, 41.8), ls="--", col="#444444")
    conn((15, 32.1), (15, 27.4), "5V + GND", (20.2, 29.7), ls="--", col="#444444")

    # Actuator 5V routed ABOVE STM32 cleanly (y=49 -> 51.5 -> 49.9)
    ax.plot([15, 15, 84.5, 84.5], [49.8, 52.2, 52.2, 50.2],
            linestyle="--", linewidth=1.3, color="#555555")
    arr_top = FancyArrowPatch((84.5, 50.8), (84.5, 49.7), arrowstyle="-|>",
                              mutation_scale=11, linewidth=1.3, color="#555555")
    ax.add_patch(arr_top)
    ax.text(49.5, 52.2, "5 V / 2 A Actuator Rail + Common GND", ha="center", va="center",
            fontsize=7.4, fontweight="bold", fontfamily="serif",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#888888", lw=0.6))

    conn((84.5, 33.1), (84.5, 28.9), "5V + GND", (90.0, 31.0), ls="--", col="#555555")

    # UART crossing
    conn((28.4, 17.5), (35.6, 22), "UART\n115200", (32.0, 17.0), style="<|-|>")

    # PWM to Servos
    conn((63.4, 37.5), (70.6, 39.5), "PA1/PA0\nPWM", (67.0, 41.2))
    # PA2 to BC547
    conn((63.4, 21.5), (70.6, 18.0), "PA2\n1 kR", (67.0, 22.3))

    # Protocol strip cleanly in dedicated bottom margin (y=2.2)
    ax.text(50, 2.5,
            "Protocol (115200 8N1):  S<pan>,<tilt> = engage + laser ON  |  F = laser OFF, hold  |  2 s no-link = laser OFF",
            ha="center", va="center", fontsize=7.6, fontweight="bold", fontfamily="serif",
            bbox=dict(boxstyle="round,pad=0.4", fc="#F9F9F9", ec="#555555", lw=0.8))

    plt.tight_layout(pad=0.3)
    out = os.path.join(SCRIPT_DIR, "circuit-interface.png")
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("Saved:", out)


if __name__ == "__main__":
    copy_existing_diagrams()
    make_circuit_interface_diagram()
