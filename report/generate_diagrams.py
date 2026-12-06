"""Generate high-DPI engineering diagrams for the 5th-semester project report."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT_DIR = os.path.dirname(os.path.abspath(__file__))


def make_architecture_diagram():
    fig, ax = plt.subplots(figsize=(9.5, 4.8), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis("off")

    # Title banner inside figure
    ax.text(50, 53.5, "Three-Tier System Architecture & Signal Flow",
            ha="center", va="center", fontsize=12, fontweight="bold",
            fontfamily="serif", color="#111111")

    def draw_box(x, y, w, h, title, lines, header_bg="#222222", body_bg="#F7F7F7"):
        outer = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1.2",
                               linewidth=1.3, edgecolor="#1A1A1A", facecolor=body_bg)
        ax.add_patch(outer)
        hdr_h = 5.2
        hdr = FancyBboxPatch((x, y + h - hdr_h), w, hdr_h,
                             boxstyle="round,pad=0.3,rounding_size=1.0",
                             linewidth=1.0, edgecolor="#1A1A1A", facecolor=header_bg)
        ax.add_patch(hdr)
        ax.text(x + w / 2, y + h - hdr_h / 2, title,
                ha="center", va="center", fontsize=9.2, fontweight="bold",
                fontfamily="serif", color="white")
        start_y = y + h - hdr_h - 3.0
        for idx, line in enumerate(lines):
            ax.text(x + w / 2, start_y - idx * 3.1, line,
                    ha="center", va="center", fontsize=8.0,
                    fontfamily="serif", color="#111111")

    # 1. PC Host
    draw_box(2, 18, 27, 29, "PC HOST (BRAIN)",
             [
                 "Python + Pygame HUD",
                 "MediaPipe (Hand / Face / Body)",
                 "Gamepad HID / Keyboard Input",
                 "Tilt-First Inverse Kinematics",
                 "R Frame-Centre Calibration",
                 "0.8 s Link Heartbeat",
             ], header_bg="#1F3A52")

    # 2. ESP32 Bridge
    draw_box(36.5, 22, 26, 25, "ESP32 BRIDGE (WIRE)",
             [
                 "SoftAP: TURRET_LINK",
                 "Fixed IP: 192.168.4.1:8888",
                 "Transparent TCP <-> UART0",
                 "GPIO1 TX / GPIO3 RX @ 115200",
                 "ArduinoOTA (Port 3232)",
             ], header_bg="#2D4F38")

    # 3. STM32 Blue Pill
    draw_box(70, 19, 28, 28, "STM32 BLUE PILL (MUSCLE)",
             [
                 "STM32F103C8T6 MCU",
                 "UART1: PA9 TX / PA10 RX",
                 "Sub-degree 5 ms Servo Drive",
                 "Envelope: X 50-150, Y 40-140",
                 "2 s Watchdog -> Laser OFF",
                 "Hold Position (No Auto-Park)",
             ], header_bg="#3A2D4F")

    # 4. Bottom Actuators & External Supply
    draw_box(69.5, 1.5, 13.8, 12.5, "PAN/TILT SERVOS",
             [
                 "X (Pan): PA1 PWM",
                 "Y (Tilt): PA0 PWM",
             ], header_bg="#444444", body_bg="#EFEFEF")

    draw_box(84.7, 1.5, 13.8, 12.5, "LASER DRIVER",
             [
                 "PA2 -> 1kR -> BC547",
                 "5 V TTL Laser",
             ], header_bg="#7A1F1F", body_bg="#FDF3F3")

    draw_box(34.5, 1.5, 27.5, 15.0, "EXTERNAL 5 V BENCH SUPPLY",
             [
                 "(Used for testing; not group deliverable)",
                 "Rail 1: Fixed 5 V -> ESP32 & STM32",
                 "Rail 2: 5 V / 2 A -> Servos & Laser",
             ], header_bg="#555555", body_bg="#F2F2F2")

    # Arrows
    def arrow(p1, p2, label="", lpos=None, style="-|>"):
        arr = FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=13,
                              linewidth=1.4, color="#111111")
        ax.add_patch(arr)
        if label and lpos:
            ax.text(lpos[0], lpos[1], label, ha="center", va="center",
                    fontsize=7.6, fontweight="bold", fontfamily="serif",
                    bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#888888", lw=0.6))

    arrow((29.4, 34.5), (36.1, 34.5), "Wi-Fi TCP\nS<x>,<y> / F", (32.75, 39.2), "<|-|>")
    arrow((62.9, 34.5), (69.6, 34.5), "UART\n115200 8N1", (66.25, 39.2), "<|-|>")
    arrow((76.4, 18.6), (76.4, 14.5), "PWM", (73.4, 16.5))
    arrow((91.6, 18.6), (91.6, 14.5), "Digital", (95.1, 16.5))

    # Power lines (dashed)
    p_arr1 = FancyArrowPatch((49.5, 17.0), (49.5, 21.6), arrowstyle="-|>",
                             mutation_scale=11, linewidth=1.1, linestyle="--", color="#555555")
    ax.add_patch(p_arr1)
    p_arr2 = FancyArrowPatch((62.4, 7.5), (69.1, 7.5), arrowstyle="-|>",
                             mutation_scale=11, linewidth=1.1, linestyle="--", color="#555555")
    ax.add_patch(p_arr2)
    ax.text(65.7, 9.7, "5V / 2A\n+ GND", ha="center", va="center",
            fontsize=6.8, fontfamily="serif", color="#444444")

    # CP2102 fallback note
    ax.text(15.5, 9.0, "Optional Fallback: CP2102 USB-UART\n(Data-Only -> STM32 PA9/PA10)",
            ha="center", va="center", fontsize=7.6, style="italic", fontfamily="serif",
            bbox=dict(boxstyle="round,pad=0.4", fc="#FAFAFA", ec="#999999", ls="--", lw=0.9))

    plt.tight_layout(pad=0.3)
    out = os.path.join(OUT_DIR, "fig_architecture.png")
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("Saved:", out)


def make_kinematics_diagram():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 4.2), dpi=300)

    # Left subplot: Tilt-first physical geometry (side/front schematic in cm)
    ax1.set_xlim(-5.5, 5.5)
    ax1.set_ylim(-0.5, 6.5)
    ax1.set_aspect("equal")
    ax1.grid(True, linestyle=":", linewidth=0.6, color="#CCCCCC")
    ax1.set_title("Tilt-First Mechanical Chain (cm)", fontsize=10, fontweight="bold", fontfamily="serif")
    ax1.set_xlabel("East / Right (cm)", fontsize=8.5, fontfamily="serif")
    ax1.set_ylabel("Up (cm)", fontsize=8.5, fontfamily="serif")

    # Floor
    ax1.axhline(0, color="#222222", linewidth=1.5)
    ax1.text(4.8, 0.15, "Floor (0 cm)", fontsize=7.2, ha="right", fontfamily="serif")

    # Base support to Tilt joint A (0, 2.5)
    ax1.plot([0, 0], [0, 2.5], color="#444444", linewidth=3.5)
    ax1.scatter([0], [2.5], s=70, color="#1F3A52", zorder=5)
    ax1.text(0.35, 2.35, "A: Tilt Joint (Y)\n(0, 0, 2.5 cm)", fontsize=7.5,
             fontfamily="serif", fontweight="bold", color="#1F3A52")

    # Bracket from A(0, 2.5) to B(-2.5, 5.0)
    ax1.plot([0, -2.5, -2.5], [2.5, 2.5, 5.0], color="#2D4F38", linewidth=2.2, linestyle="-")
    ax1.scatter([-2.5], [5.0], s=70, color="#2D4F38", zorder=5)
    ax1.text(-2.5, 5.45, "B: Pan Joint (X)\n(-2.5, 0, +2.5) rel. A", fontsize=7.5,
             ha="center", fontfamily="serif", fontweight="bold", color="#2D4F38")

    # Bracket from B(-2.5, 5.0) to Laser L(0, 3.5)
    ax1.plot([-2.5, 0, 0], [5.0, 5.0, 3.5], color="#7A1F1F", linewidth=2.0, linestyle="--")
    ax1.scatter([0], [3.5], s=75, color="#B22222", marker="D", zorder=6)
    ax1.text(0.4, 3.5, "L: Laser Tip\n(0, 0, +1.0) rel. A\n(+2.5, 0, -1.5) rel. B",
             fontsize=7.3, va="center", fontfamily="serif", fontweight="bold", color="#7A1F1F")

    # Annotation arrow showing 1.0 cm above tilt axis
    ax1.annotate("", xy=(-0.4, 3.5), xytext=(-0.4, 2.5),
                 arrowprops=dict(arrowstyle="<->", color="#555555", lw=1.0))
    ax1.text(-0.6, 3.0, "1.0 cm", fontsize=7.0, ha="right", va="center", fontfamily="serif")

    # Right subplot: Safe Working Envelope (Servo Angle Space)
    ax2.set_xlim(30, 170)
    ax2.set_ylim(20, 160)
    ax2.invert_yaxis()  # lower Y = tilt UP
    ax2.grid(True, linestyle=":", linewidth=0.6, color="#CCCCCC")
    ax2.set_title("Locked Safe Working Envelope", fontsize=10, fontweight="bold", fontfamily="serif")
    ax2.set_xlabel("X / Pan Servo Angle (deg) [50..150]", fontsize=8.5, fontfamily="serif")
    ax2.set_ylabel("Y / Tilt Servo Angle (deg) [40..140]", fontsize=8.5, fontfamily="serif")

    # Occlusion zone Y < 40
    occ = patches.Rectangle((30, 20), 140, 20, facecolor="#FADBD8", edgecolor="none", alpha=0.8)
    ax2.add_patch(occ)
    ax2.text(100, 30, "FORBIDDEN: Y < 40 (Laser Occluded by Mount)",
             ha="center", va="center", fontsize=7.5, fontweight="bold", color="#922B21", fontfamily="serif")

    # Safe envelope box X: 50..150, Y: 40..140
    env = patches.Rectangle((50, 40), 100, 100, facecolor="#E8F6EF", edgecolor="#1E8449", linewidth=1.8)
    ax2.add_patch(env)

    # Centre cross
    ax2.scatter([100], [80], s=80, color="#1E8449", marker="+", linewidths=2.2, zorder=6)
    ax2.text(100, 72, "Centre (X100, Y80)\naz = 0°, el = 0°",
             ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#145A32", fontfamily="serif")

    ax2.text(52, 43, "X50, Y40\n(Left, Up)", fontsize=7.0, va="top", color="#145A32", fontfamily="serif")
    ax2.text(148, 43, "X150, Y40\n(+57.27° az, +24.40° el)", fontsize=7.0, ha="right", va="top", color="#145A32", fontfamily="serif")
    ax2.text(52, 136, "X50, Y140\n(-67.24° az, -33.83° el)", fontsize=7.0, va="bottom", color="#145A32", fontfamily="serif")
    ax2.text(148, 136, "X150, Y140\n(Right, Down)", fontsize=7.0, ha="right", va="bottom", color="#145A32", fontfamily="serif")

    for ax in (ax1, ax2):
        for label in ax.get_xticklabels() + ax.get_yticklabels():
            label.set_fontfamily("serif")
            label.set_fontsize(7.5)

    plt.tight_layout(pad=0.8)
    out = os.path.join(OUT_DIR, "fig_kinematics.png")
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("Saved:", out)


if __name__ == "__main__":
    make_architecture_diagram()
    make_kinematics_diagram()
