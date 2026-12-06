"""TURRET-01 Digital Twin Dashboard (60 FPS Dynamic-Fit Pygame + Wokwi STM32).

Run live with Wokwi:  python dashboard/dashboard.py
Run standalone demo:  python dashboard/dashboard.py --demo
Capture screenshot:   python dashboard/dashboard.py --demo --shot preview.png
"""

import math
import os
import random
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

import pygame

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

try:
    import serial
except ImportError:
    serial = None

from ballistics import (
    CENTRE_X, CENTRE_Y, X_MIN, X_MAX, Y_MIN, Y_MAX, TURRET_Z,
    FIELD_X_MAX, FIELD_Y_MAX,
    ST_IDLE, ST_DETECTED, ST_SHOOT_DOWN, ST_OUT_RANGE,
    Unit, Projectile, clamp,
    beam_angles_from_servo, dir_from_az_el, compute_fire_control,
    compute_bore_laser_ray, simulate_trajectory,
)
from scene_3d import BattlefieldScene

DEMO = "--demo" in sys.argv
SHOT = None
if "--shot" in sys.argv:
    idx = sys.argv.index("--shot")
    if idx + 1 < len(sys.argv):
        SHOT = sys.argv[idx + 1]

SHOT_SIZE = None
if "--size" in sys.argv:
    idx = sys.argv.index("--size")
    if idx + 1 < len(sys.argv):
        try:
            w_s, h_s = sys.argv[idx + 1].lower().split("x")
            SHOT_SIZE = (int(w_s), int(h_s))
        except Exception:
            pass

if serial is None and not DEMO:
    print("[WARN] pyserial not installed; falling back to --demo mode.")
    DEMO = True

IST = timezone(timedelta(hours=5, minutes=30))

MODE_GROUND = 1  # Static enemy on floor
MODE_AIR    = 2  # Tap = Jet, Drag = Path + Heli

# Crisp dark slate palette
BG        = (7, 14, 22)
PANEL_BG  = (10, 20, 31)
PANEL_HDR = (14, 28, 43)
BORDER    = (30, 68, 94)
CYAN      = (0, 220, 250)
GREEN     = (44, 226, 134)
YELLOW    = (255, 205, 60)
ORANGE    = (255, 145, 45)
RED       = (255, 68, 82)
TEXT      = (222, 236, 246)
DIM       = (118, 150, 174)


# ---------------------------------------------------------------------------
# Bidirectional Wokwi STM32 Link (RFC2217 localhost:4000)
# ---------------------------------------------------------------------------
mcu_lock = threading.Lock()
mcu_state = {
    "connected": False,
    "err": "DEMO MODE" if DEMO else "CONNECTING...",
    "pan": CENTRE_X,
    "tilt": CENTRE_Y,
    "laser": 1,
    "manual": 1,
    "state": ST_DETECTED,
    "shot_seq": 0,
    "enemy_num": 1,
    "enemy_alive": 1,
    "veh": 0,
    "ex": -12.0,
    "ey": 36.0,
    "ez": 0.8,
    "evx": 0.0,
    "evy": 0.0,
    "evz": 0.0,
    "v0": 58.0,
    "us_m": 36.0,
    "hits": 0,
    "kd": 0.012,
    "moving_mode": 0,
    "wind_x": 12.0,
    "seq": 0,
}

_tx_lock = threading.Lock()
_pending_cmd: Optional[str] = None
_urgent_cmds: List[str] = []


def queue_host_state(line: str):
    global _pending_cmd
    if DEMO:
        return
    with _tx_lock:
        _pending_cmd = line


def queue_raw_command(line: str):
    if DEMO:
        return
    with _tx_lock:
        _urgent_cmds.append(line.rstrip("\r\n") + "\n")


def _serial_worker():
    global _pending_cmd
    last_tx = ""
    last_tx_t = 0.0
    while True:
        ser = None
        try:
            ser = serial.serial_for_url("rfc2217://localhost:4000", baudrate=115200, timeout=0.01)
            for attr in ("_socket", "socket"):
                sock = getattr(ser, attr, None)
                if sock is not None:
                    try:
                        import socket as _sock
                        sock.setsockopt(_sock.IPPROTO_TCP, _sock.TCP_NODELAY, 1)
                    except OSError:
                        pass
            with mcu_lock:
                mcu_state["connected"] = False
                mcu_state["err"] = "WAIT MCU..."
            buf = bytearray()
            while True:
                now = time.monotonic()
                urgent = None
                with _tx_lock:
                    if _urgent_cmds:
                        urgent = _urgent_cmds.pop(0)
                if urgent is not None:
                    ser.write(urgent.encode("ascii", errors="ignore"))

                to_send = None
                with _tx_lock:
                    if _pending_cmd is not None and (now - last_tx_t) >= 0.055:
                        to_send = _pending_cmd
                        _pending_cmd = None
                if to_send is not None:
                    ser.write(to_send.encode("ascii", errors="ignore"))
                    last_tx = to_send
                    last_tx_t = now

                waiting = ser.in_waiting
                chunk = ser.read(waiting if waiting > 0 else 1)
                if not chunk:
                    continue
                buf.extend(chunk)
                if b"\n" not in buf:
                    continue
                lines = buf.split(b"\n")
                buf = bytearray(lines.pop())
                for raw in lines:
                    s = raw.decode("utf-8", errors="ignore").strip()
                    if not s.startswith("MCU,"):
                        continue
                    parts = s.split(",")
                    if len(parts) < 22:
                        continue
                    try:
                        with mcu_lock:
                            mcu_state["pan"]         = float(parts[1])
                            mcu_state["tilt"]        = float(parts[2])
                            mcu_state["laser"]       = int(parts[3])
                            mcu_state["manual"]      = int(parts[4])
                            mcu_state["state"]       = int(parts[5])
                            mcu_state["shot_seq"]    = int(parts[6])
                            mcu_state["enemy_num"]   = int(parts[7])
                            mcu_state["enemy_alive"] = int(parts[8])
                            mcu_state["veh"]         = int(parts[9])
                            mcu_state["ex"]          = float(parts[10])
                            mcu_state["ey"]          = float(parts[11])
                            mcu_state["ez"]          = float(parts[12])
                            mcu_state["evx"]         = float(parts[13])
                            mcu_state["evy"]         = float(parts[14])
                            mcu_state["evz"]         = float(parts[15])
                            mcu_state["v0"]          = float(parts[16])
                            mcu_state["us_m"]        = float(parts[17])
                            mcu_state["hits"]        = int(parts[18])
                            mcu_state["kd"]          = float(parts[19])
                            mcu_state["moving_mode"] = int(parts[20])
                            if len(parts) >= 23:
                                mcu_state["wind_x"]  = float(parts[21])
                                mcu_state["seq"]     = int(parts[22])
                            else:
                                mcu_state["seq"]     = int(parts[21])
                            mcu_state["connected"]   = True
                            mcu_state["err"]         = ""
                    except ValueError:
                        pass
        except Exception as exc:
            with mcu_lock:
                mcu_state["connected"] = False
                mcu_state["err"] = str(exc)[:34]
            time.sleep(1.0)
        finally:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# UI Helpers & Views
# ---------------------------------------------------------------------------
def blit_fit(surf: pygame.Surface, font: pygame.font.Font, text: str, col, x: int, y: int, max_w: int):
    """Render text cleanly inside max_w, smoothly scaling down slightly only if needed."""
    img = font.render(text, True, col)
    if max_w > 20 and img.get_width() > max_w:
        sc = max_w / float(img.get_width())
        nh = max(6, int(round(img.get_height() * sc)))
        img = pygame.transform.smoothscale(img, (max_w, nh))
    surf.blit(img, (x, y))


def draw_panel(surf: pygame.Surface, rect: pygame.Rect, title: str, font_hdr: pygame.font.Font,
               hh: int, accent=CYAN):
    pygame.draw.rect(surf, PANEL_BG, rect)
    pygame.draw.rect(surf, PANEL_HDR, (rect.x, rect.y, rect.w, hh))
    pygame.draw.rect(surf, accent, (rect.x, rect.y, 2, hh))
    pygame.draw.line(surf, BORDER, (rect.x, rect.y + hh), (rect.right, rect.y + hh), 1)
    pygame.draw.rect(surf, BORDER, rect, 1)
    lbl = font_hdr.render(title, True, TEXT)
    max_tw = max(40, rect.w - 14)
    if lbl.get_width() > max_tw:
        sc = max_tw / float(lbl.get_width())
        lbl = pygame.transform.smoothscale(lbl, (max_tw, max(6, int(round(lbl.get_height() * sc)))))
    surf.blit(lbl, (rect.x + 8, rect.y + (hh - lbl.get_height()) // 2))


def draw_button(surf: pygame.Surface, rect: pygame.Rect, label: str, font: pygame.font.Font,
                active: bool = False, col=CYAN):
    bg = (16, 48, 68) if active else (14, 26, 39)
    pygame.draw.rect(surf, bg, rect, border_radius=3)
    pygame.draw.rect(surf, col if active else BORDER, rect, 1, border_radius=3)
    t = font.render(label, True, TEXT if active else DIM)
    surf.blit(t, (rect.x + (rect.w - t.get_width()) // 2, rect.y + (rect.h - t.get_height()) // 2))


def draw_top_view(
    surf: pygame.Surface, rect: pygame.Rect, hh: int, units: List[Unit], active_target: Optional[Unit],
    fc, az_deg: float, el_deg: float, laser_on: bool, projectiles: List[Projectile],
    drawing_path, font_xs: pygame.font.Font,
):
    px, py, pw, ph = rect.x + 6, rect.y + hh + 4, rect.w - 12, rect.h - hh - 10
    pygame.draw.rect(surf, (7, 15, 24), (px, py, pw, ph))
    surf.set_clip((px, py, pw, ph))

    ox = px + pw // 2
    oy = py + ph - 10
    sc = min((pw * 0.46) / FIELD_X_MAX, max(1.0, ph - 16) / FIELD_Y_MAX)

    def to_px(wx, wy):
        return int(ox + wx * sc), int(oy - wy * sc)

    for r in (20, 40, 60, 80):
        rr = int(r * sc)
        pygame.draw.circle(surf, (19, 46, 62), (ox, oy), rr, 1)
        surf.blit(font_xs.render(f"{r}m", True, (68, 112, 136)), (ox + 3, oy - rr + 1))
    for a in (-50, 50):
        rad = math.radians(a)
        pygame.draw.aaline(surf, (35, 80, 76), (ox, oy), to_px(90.0 * math.sin(rad), 90.0 * math.cos(rad)))

    for u in units:
        if u.alive and len(u.path) >= 2:
            pygame.draw.aalines(surf, (150, 55, 60), False, [to_px(wx, wy) for (wx, wy, _) in u.path])
    if len(drawing_path) >= 2:
        pygame.draw.aalines(surf, YELLOW, False, [to_px(wx, wy) for (wx, wy, _) in drawing_path])

    # Arm-aligned straight laser tangent
    bore_ray = compute_bore_laser_ray(az_deg, el_deg, ray_len=max(65.0, fc.slant_range + 8.0))
    pygame.draw.aaline(surf, RED if laser_on else (160, 48, 56), to_px(bore_ray[0][0], bore_ray[0][1]), to_px(bore_ray[1][0], bore_ray[1][1]))

    if len(fc.arc_pts) >= 2:
        pygame.draw.aalines(surf, CYAN, False, [to_px(pt[0], pt[1]) for pt in fc.arc_pts])
        if fc.in_range and fc.target is not None:
            pygame.draw.circle(surf, CYAN, to_px(fc.pred_pos[0], fc.pred_pos[1]), 4, 1)

    for u in units:
        if not u.alive:
            continue
        ux, uy = to_px(u.x, u.y)
        pygame.draw.circle(surf, RED, (ux, uy), 4)
        if active_target and u.uid == active_target.uid:
            pygame.draw.circle(surf, YELLOW, (ux, uy), 7, 1)

    for prj in projectiles:
        if prj.alive:
            pygame.draw.circle(surf, YELLOW, to_px(prj.px, prj.py), 2)

    rad = math.radians(az_deg)
    pygame.draw.aaline(surf, TEXT, (ox, oy), (int(ox + 14 * math.sin(rad)), int(oy - 14 * math.cos(rad))))
    pygame.draw.circle(surf, CYAN, (ox, oy), 3)
    surf.set_clip(None)


def draw_side_view(
    surf: pygame.Surface, rect: pygame.Rect, hh: int, units: List[Unit], active_target: Optional[Unit],
    fc, az_deg: float, el_deg: float, laser_on: bool, projectiles: List[Projectile],
    font_xs: pygame.font.Font,
):
    px, py, pw, ph = rect.x + 6, rect.y + hh + 4, rect.w - 12, rect.h - hh - 10
    pygame.draw.rect(surf, (7, 15, 24), (px, py, pw, ph))
    surf.set_clip((px, py, pw, ph))

    ox = px + 26
    ground_y = py + ph - 18
    max_r, max_z = 95.0, 30.0
    sr = max(1.0, pw - 38) / max_r
    sz = max(1.0, ph - 26) / max_z

    def to_px(r_val, z_val):
        return int(ox + r_val * sr), int(ground_y - z_val * sz)

    pygame.draw.line(surf, (52, 102, 92), (px, ground_y), (px + pw, ground_y), 1)
    for r in range(10, 91, 10):
        rx, _ = to_px(r, 0)
        pygame.draw.line(surf, (16, 40, 54), (rx, py + 4), (rx, ground_y), 1)
        surf.blit(font_xs.render(f"{r}m", True, DIM), (rx - 8, ground_y + 2))
    for z in range(5, 31, 5):
        _, zy = to_px(0, z)
        pygame.draw.line(surf, (16, 40, 54), (ox, zy), (px + pw - 4, zy), 1)
        if z % 10 == 0:
            surf.blit(font_xs.render(f"{z}m", True, DIM), (px + 2, zy - 6))

    p_tur = to_px(0.0, TURRET_Z)
    for lim_a in (-35, 40):
        rad = math.radians(lim_a)
        pygame.draw.aaline(surf, (30, 66, 62), p_tur, to_px(90 * math.cos(rad), TURRET_Z + 90 * math.sin(rad)))

    # Arm-aligned straight laser tangent (exact starting tangent of projectile!)
    bore_ray = compute_bore_laser_ray(az_deg, el_deg, ray_len=max(65.0, fc.slant_range + 8.0))
    end_r = math.hypot(bore_ray[1][0], bore_ray[1][1])
    end_z = bore_ray[1][2]
    pygame.draw.aaline(surf, RED if laser_on else (160, 48, 56), p_tur, to_px(end_r, end_z))

    # Curved gravity + air-drag projectile arc falling from that tangent
    if len(fc.arc_pts) >= 2:
        pygame.draw.aalines(surf, CYAN, False, [to_px(math.hypot(pt[0], pt[1]), pt[2]) for pt in fc.arc_pts])
        if fc.in_range and fc.target is not None:
            pygame.draw.circle(surf, CYAN, to_px(math.hypot(fc.pred_pos[0], fc.pred_pos[1]), fc.pred_pos[2]), 5, 1)

    for u in units:
        if not u.alive:
            continue
        ux, uy = to_px(math.hypot(u.x, u.y), u.z)
        pygame.draw.circle(surf, RED, (ux, uy), 4)
        if active_target and u.uid == active_target.uid:
            pygame.draw.circle(surf, YELLOW, (ux, uy), 7, 1)

    for prj in projectiles:
        if prj.alive:
            pygame.draw.circle(surf, YELLOW, to_px(math.hypot(prj.px, prj.py), prj.pz), 3)

    rad = math.radians(el_deg)
    pygame.draw.aaline(surf, TEXT, p_tur, (int(p_tur[0] + 14 * math.cos(rad)), int(p_tur[1] - 14 * math.sin(rad))))
    pygame.draw.circle(surf, CYAN, p_tur, 3)
    surf.blit(font_xs.render("ARM-ALIGNED LASER TANGENT (RED)  vs  DRAG-CURVED PROJECTILE ARC (CYAN)", True, DIM), (ox + 10, py + 4))
    surf.set_clip(None)


# ---------------------------------------------------------------------------
# Dynamic Responsive Layout Calculator (Fits Any Window / Fullscreen)
# ---------------------------------------------------------------------------
class Layout:
    def __init__(self, ww: int, wh: int):
        self.ww = max(860, ww)
        self.wh = max(540, wh)
        self.sx = self.ww / 1366.0
        self.sy = self.wh / 768.0
        self.s  = min(self.sx, self.sy)

        pad = max(6, int(7 * self.s))
        hdr_h = max(32, int(36 * self.sy))
        self.hh = max(20, int(22 * self.s))
        bot_h  = max(175, int(self.wh * 0.32))
        top_w  = max(240, int(self.ww * 0.24))

        # Fonts scaled crisply to current window
        self.f_title = pygame.font.SysFont("Consolas", max(11, int(15 * self.s)), bold=True)
        self.f_hdr   = pygame.font.SysFont("Consolas", max(10, int(12 * self.s)), bold=True)
        self.f_val   = pygame.font.SysFont("Consolas", max(11, int(14 * self.s)), bold=False)
        self.f_sm    = pygame.font.SysFont("Consolas", max(9,  int(11 * self.s)), bold=False)
        self.f_xs    = pygame.font.SysFont("Consolas", max(8,  int(10 * self.s)), bold=False)

        # Size right telemetry column to comfortably hold its longest header/console text at any DPI/scale
        min_tele_w = max(
            self.f_hdr.size("WOKWI STATUS INDICATORS (PB12-15 + PA2)")[0] + 28,
            self.f_xs.size(" [/] STM32 cmd (E x,y,z / V 65 / F / N) + Enter")[0] + 30,
            int(348 * self.s),
        )
        tele_w = min(int(self.ww * 0.38), max(300, min_tele_w))

        self.hdr_rect  = pygame.Rect(pad, pad, self.ww - 2 * pad, hdr_h)
        main_y = self.hdr_rect.bottom + pad
        main_h = self.wh - main_y - bot_h - 2 * pad

        self.fld_rect  = pygame.Rect(pad, main_y, self.ww - tele_w - 3 * pad, main_h)
        self.tele_rect = pygame.Rect(self.fld_rect.right + pad, main_y, tele_w, main_h)

        bot_y = self.fld_rect.bottom + pad
        self.top_rect  = pygame.Rect(pad, bot_y, top_w, bot_h)
        self.side_rect = pygame.Rect(self.top_rect.right + pad, bot_y, self.ww - top_w - 3 * pad, bot_h)

        # Header title + buttons sized from actual font metrics (never clip or overlap at any resolution)
        self.title_txt = "TURRET-01 DIGITAL TWIN // BALLISTIC + LASER"
        if self.f_title.size(self.title_txt)[0] > self.ww * 0.36:
            self.title_txt = "TURRET-01 // BALLISTIC + LASER"

        bh = max(22, hdr_h - max(8, int(10 * self.sy)))
        by = self.hdr_rect.y + (hdr_h - bh) // 2
        bpad = max(12, int(14 * self.s))
        bgap = max(5, int(6 * self.s))

        w_full  = max(self.f_sm.size("[F11] FULL")[0], self.f_sm.size("[F11] EXIT")[0]) + bpad
        w_clear = self.f_sm.size("[N] NEXT TGT")[0] + bpad
        w_auto  = max(self.f_sm.size("[M] MODE:MANUAL")[0], self.f_sm.size("[A] MODE:AUTO")[0]) + bpad
        clk_w   = max(self.f_sm.size("WOKWI 00:00:00")[0], self.f_sm.size("DEMO 00:00:00")[0]) + max(14, int(18 * self.s))

        self.btn_full  = pygame.Rect(self.hdr_rect.right - max(6, int(8 * self.s)) - w_full, by, w_full, bh)
        bx = self.btn_full.x - clk_w
        self.btn_clear = pygame.Rect(bx - w_clear, by, w_clear, bh)
        self.btn_auto  = pygame.Rect(self.btn_clear.x - bgap - w_auto, by, w_auto, bh)

        # Battlefield scene surface
        self.scene_x = self.fld_rect.x + 1
        self.scene_y = self.fld_rect.y + self.hh + 1
        self.scene_w = max(200, self.fld_rect.w - 2)
        self.scene_h = max(140, self.fld_rect.h - self.hh - 2)

        # Right telemetry controls (scaled uniformly so rows never overlap vertically)
        tx = self.tele_rect.x + max(10, int(12 * self.s))
        tw = self.tele_rect.w - 2 * max(10, int(12 * self.s))
        self.tx0 = tx
        self.ty0 = self.tele_rect.y + self.hh + max(6, int(8 * self.sy))

        ctrl_bot = self.tele_rect.bottom - max(6, int(8 * self.sy))
        con_h  = max(22, int(24 * self.s))
        row_h  = max(20, int(21 * self.s))
        row_sp = row_h + max(4, int(5 * self.s))
        pm_w   = max(28, int(32 * self.s))
        pm_gap = max(5, int(6 * self.s))
        x_p    = self.tele_rect.right - max(10, int(12 * self.s)) - pm_w
        x_m    = x_p - pm_gap - pm_w
        fire_h = max(24, int(27 * self.s))

        self.console_rect = pygame.Rect(tx, ctrl_bot - con_h, tw, con_h)
        self.link_y = self.console_rect.y - max(15, int(18 * self.s))

        z_y  = self.link_y - max(6, int(7 * self.s)) - row_h
        kd_y = z_y - row_sp
        v0_y = kd_y - row_sp
        self.btn_z_m  = pygame.Rect(x_m, z_y, pm_w, row_h)
        self.btn_z_p  = pygame.Rect(x_p, z_y, pm_w, row_h)
        self.btn_kd_m = pygame.Rect(x_m, kd_y, pm_w, row_h)
        self.btn_kd_p = pygame.Rect(x_p, kd_y, pm_w, row_h)
        self.btn_v0_m = pygame.Rect(x_m, v0_y, pm_w, row_h)
        self.btn_v0_p = pygame.Rect(x_p, v0_y, pm_w, row_h)

        self.btn_fire_rect = pygame.Rect(tx, v0_y - max(8, int(10 * self.s)) - fire_h, tw, fire_h)


# ---------------------------------------------------------------------------
# Main Dashboard Loop
# ---------------------------------------------------------------------------
def main():
    pygame.init()
    sizes = pygame.display.get_desktop_sizes()
    disp_w, disp_h = sizes[0] if sizes else (1366, 768)

    fullscreen = False
    if SHOT:
        init_w, init_h = SHOT_SIZE if SHOT_SIZE else (1366, 768)
    else:
        init_w = min(disp_w, max(1180, int(disp_w * 0.90)))
        init_h = min(disp_h, max(680, int(disp_h * 0.88)))

    win = pygame.display.set_mode((init_w, init_h), pygame.RESIZABLE)
    pygame.display.set_caption("TURRET-01 DIGITAL TWIN // GROUND STATIC + AIR JET/HELI")
    clock = pygame.time.Clock()

    lay = Layout(*win.get_size())
    scene = BattlefieldScene(lay.scene_w, lay.scene_h)
    field_surf = pygame.Surface((lay.scene_w, lay.scene_h))

    def apply_resize(nw: int, nh: int):
        nonlocal lay, scene, field_surf
        lay = Layout(nw, nh)
        scene = BattlefieldScene(lay.scene_w, lay.scene_h)
        field_surf = pygame.Surface((lay.scene_w, lay.scene_h))

    def toggle_fullscreen():
        nonlocal win, fullscreen
        fullscreen = not fullscreen
        if fullscreen:
            win = pygame.display.set_mode((disp_w, disp_h), pygame.FULLSCREEN)
        else:
            win = pygame.display.set_mode((init_w, init_h), pygame.RESIZABLE)
        apply_resize(*win.get_size())

    if not DEMO:
        threading.Thread(target=_serial_worker, daemon=True).start()

    # Unified State (Wokwi-driven when connected; local demo fallback when --demo/offline)
    sim_mode = MODE_GROUND
    auto_engage = False
    moving_mode = False
    heli_z = 9.5
    jet_z = 18.0
    unit_speed = 6.5
    muzzle_v0 = 58.0
    drag_k = 0.012
    wind_x = 12.0

    MAX_ENEMIES = 1
    next_uid = 1
    units: List[Unit] = []
    projectiles: List[Projectile] = []
    drawing_path: List[Tuple[float, float, float]] = []
    press_pos: Optional[Tuple[int, int]] = None
    is_dragging = False

    def add_enemy(x: float, y: float, z: float, vehicle: str, path=None, roam=False, speed=6.0) -> Unit:
        nonlocal next_uid
        units.clear()
        u = Unit(
            uid=next_uid, kind="ENEMY", x=x, y=y, z=z,
            vehicle=vehicle, path=path or [], speed=speed, roam=roam,
        )
        next_uid += 1
        units.append(u)
        return u

    def spawn_random_static_enemy() -> Unit:
        rx = round(random.uniform(-19.0, 19.0), 1)
        ry = round(random.uniform(22.0, 56.0), 1)
        rz = 0.8 if not moving_mode else round(random.uniform(8.0, 18.0), 1)
        veh = "GROUND" if not moving_mode else ("JET" if rz > 13.0 else "HELI")
        return add_enemy(rx, ry, rz, veh, roam=moving_mode, speed=9.5 if moving_mode else 0.0)

    u1 = add_enemy(-12.0, 36.0, 0.8, "GROUND", roam=False, speed=0.0)
    selected_uid: Optional[int] = u1.uid

    cur_pan, cur_tilt = CENTRE_X, CENTRE_Y
    fire_cooldown = 0.0
    shoot_down_until = 0.0
    auto_respawn_at = 0.0
    kills = 0

    last_mcu_shot_seq = 0
    mcu_synced = False
    prev_rx_seq = -1
    was_alive_mcu = True
    last_mcu_pos = (-12.0, 36.0, 0.8)

    console_active = False
    console_text = ""

    def select_best_target() -> Optional[Unit]:
        nonlocal selected_uid
        alive = [u for u in units if u.alive]
        if not alive:
            selected_uid = None
            return None
        for u in alive:
            if u.uid == selected_uid:
                return u
        selected_uid = alive[0].uid
        return alive[0]

    def spawn_projectile(az_deg: float, el_deg: float):
        dx, dy, dz = dir_from_az_el(az_deg, el_deg)
        projectiles.append(Projectile(
            px=dx * 0.6, py=dy * 0.6, pz=TURRET_Z + dz * 0.6,
            vx=muzzle_v0 * dx, vy=muzzle_v0 * dy, vz=muzzle_v0 * dz,
            drag_k=drag_k, wind_x=wind_x,
        ))
        scene.trigger_shot()

    frame_count = 0
    running = True
    while running:
        dt = min(0.05, clock.tick(60) / 1000.0)
        if DEMO and SHOT:
            dt = 1.0 / 60.0
        now_t = time.monotonic()

        with mcu_lock:
            snap = dict(mcu_state)

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.VIDEORESIZE and not fullscreen:
                win = pygame.display.set_mode((max(860, ev.w), max(540, ev.h)), pygame.RESIZABLE)
                apply_resize(*win.get_size())
            elif ev.type == pygame.KEYDOWN:
                if console_active:
                    if ev.key == pygame.K_RETURN:
                        if console_text.strip():
                            queue_raw_command(console_text.strip())
                        console_text = ""
                        console_active = False
                    elif ev.key == pygame.K_ESCAPE:
                        console_active = False
                    elif ev.key == pygame.K_BACKSPACE:
                        console_text = console_text[:-1]
                    elif ev.unicode and len(console_text) < 40:
                        console_text += ev.unicode
                    continue

                if ev.key == pygame.K_ESCAPE:
                    if fullscreen:
                        toggle_fullscreen()
                    else:
                        running = False
                elif ev.key == pygame.K_F11:
                    toggle_fullscreen()
                elif ev.key == pygame.K_a or ev.key == pygame.K_m:
                    auto_engage = not auto_engage
                    queue_raw_command("A" if auto_engage else "M")
                elif ev.key == pygame.K_n:
                    if snap["connected"]:
                        queue_raw_command("N")
                    else:
                        nu = spawn_random_static_enemy()
                        selected_uid = nu.uid
                        auto_respawn_at = 0.0
                elif ev.key == pygame.K_SLASH:
                    console_active = True
                elif ev.key == pygame.K_PAGEUP:
                    heli_z = clamp(heli_z + 1.0, 5.0, 15.0)
                    jet_z = clamp(jet_z + 1.0, 14.0, 25.0)
                elif ev.key == pygame.K_PAGEDOWN:
                    heli_z = clamp(heli_z - 1.0, 5.0, 15.0)
                    jet_z = clamp(jet_z - 1.0, 14.0, 25.0)
                elif ev.key == pygame.K_LEFTBRACKET:
                    muzzle_v0 = clamp(muzzle_v0 - 3.0, 26.0, 95.0)
                    queue_raw_command(f"V {muzzle_v0:.1f}")
                elif ev.key == pygame.K_RIGHTBRACKET:
                    muzzle_v0 = clamp(muzzle_v0 + 3.0, 26.0, 95.0)
                    queue_raw_command(f"V {muzzle_v0:.1f}")
                elif ev.key == pygame.K_c:
                    queue_raw_command("C")
                    if not snap["connected"]:
                        cur_pan, cur_tilt = CENTRE_X, CENTRE_Y
                elif ev.key == pygame.K_SPACE:
                    if snap["connected"]:
                        queue_raw_command("F")
                    else:
                        cur_az_now, cur_el_now = beam_angles_from_servo(cur_pan, cur_tilt)
                        spawn_projectile(cur_az_now, cur_el_now)

            elif ev.type == pygame.MOUSEWHEEL:
                if sim_mode == MODE_AIR:
                    heli_z = clamp(heli_z + ev.y * 0.8, 5.0, 15.0)
                    jet_z = clamp(jet_z + ev.y * 0.8, 14.0, 25.0)

            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                mx, my = ev.pos
                console_active = lay.console_rect.collidepoint(mx, my)

                if lay.btn_auto.collidepoint(mx, my):
                    auto_engage = not auto_engage
                    queue_raw_command("A" if auto_engage else "M")
                elif lay.btn_clear.collidepoint(mx, my):
                    if snap["connected"]:
                        queue_raw_command("N")
                    else:
                        nu = spawn_random_static_enemy()
                        selected_uid = nu.uid
                        auto_respawn_at = 0.0
                elif lay.btn_full.collidepoint(mx, my):
                    toggle_fullscreen()
                elif lay.btn_v0_m.collidepoint(mx, my):
                    muzzle_v0 = clamp(muzzle_v0 - 3.0, 26.0, 95.0)
                    queue_raw_command(f"V {muzzle_v0:.1f}")
                elif lay.btn_v0_p.collidepoint(mx, my):
                    muzzle_v0 = clamp(muzzle_v0 + 3.0, 26.0, 95.0)
                    queue_raw_command(f"V {muzzle_v0:.1f}")
                elif lay.btn_kd_m.collidepoint(mx, my):
                    drag_k = clamp(drag_k - 0.002, 0.0, 0.030)
                    queue_raw_command(f"K {drag_k:.3f}")
                elif lay.btn_kd_p.collidepoint(mx, my):
                    drag_k = clamp(drag_k + 0.002, 0.0, 0.030)
                    queue_raw_command(f"K {drag_k:.3f}")
                elif lay.btn_z_m.collidepoint(mx, my):
                    wind_x = clamp(wind_x - 2.0, -20.0, 20.0)
                elif lay.btn_z_p.collidepoint(mx, my):
                    wind_x = clamp(wind_x + 2.0, -20.0, 20.0)
                elif lay.btn_fire_rect.collidepoint(mx, my):
                    if snap["connected"]:
                        queue_raw_command("F")
                    else:
                        cur_az_now, cur_el_now = beam_angles_from_servo(cur_pan, cur_tilt)
                        spawn_projectile(cur_az_now, cur_el_now)
                elif lay.fld_rect.collidepoint(mx, my) and my > lay.scene_y:
                    press_pos = (mx, my)
                    is_dragging = False
                    drawing_path.clear()
                    if sim_mode == MODE_AIR:
                        fx, fy = mx - lay.scene_x, my - lay.scene_y
                        wp = scene.unproject_to_ground(fx, fy, target_z=heli_z)
                        if wp:
                            drawing_path = [wp]

            elif ev.type == pygame.MOUSEMOTION and press_pos is not None and sim_mode == MODE_AIR:
                mx, my = ev.pos
                if not is_dragging and math.hypot(mx - press_pos[0], my - press_pos[1]) > 14:
                    is_dragging = True
                if is_dragging:
                    fx, fy = mx - lay.scene_x, my - lay.scene_y
                    wp = scene.unproject_to_ground(fx, fy, target_z=heli_z)
                    if wp and drawing_path:
                        last = drawing_path[-1]
                        if math.hypot(wp[0] - last[0], wp[1] - last[1]) >= 2.0:
                            drawing_path.append(wp)

            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and press_pos is not None:
                mx, my = ev.pos
                fx, fy = mx - lay.scene_x, my - lay.scene_y
                if sim_mode == MODE_GROUND or not auto_engage:
                    # Manual mode / floor mode: tap anywhere to place 1 static enemy!
                    tz_click = 0.8 if sim_mode == MODE_GROUND else heli_z
                    wp = scene.unproject_to_ground(fx, fy, target_z=tz_click)
                    if wp:
                        nu = add_enemy(*wp, vehicle="GROUND" if tz_click <= 1.2 else "HELI", roam=False, speed=0.0)
                        selected_uid = nu.uid
                        auto_respawn_at = 0.0
                else:
                    # MODE_AIR in AUTO mode: Drag = Heli along drawn path; Tap = Jet
                    if is_dragging and len(drawing_path) >= 2:
                        nu = add_enemy(*drawing_path[0], vehicle="HELI", path=list(drawing_path), roam=False, speed=unit_speed)
                        selected_uid = nu.uid
                    else:
                        wp = scene.unproject_to_ground(fx, fy, target_z=jet_z)
                        if wp:
                            nu = add_enemy(*wp, vehicle="JET", roam=True, speed=11.5)
                            selected_uid = nu.uid
                press_pos = None
                is_dragging = False
                drawing_path.clear()

            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3:
                mx, my = ev.pos
                if lay.fld_rect.collidepoint(mx, my):
                    fx, fy = mx - lay.scene_x, my - lay.scene_y
                    for i, u in enumerate(units):
                        if not u.alive:
                            continue
                        pr = scene.project(u.x, u.y, u.z)
                        if pr and math.hypot(pr[0] - fx, pr[1] - fy) < 20:
                            units.pop(i)
                            break

        # ============ UNIFIED WOKWI MASTER SYNC vs OFFLINE DEMO ============
        VEH_NAMES = ("GROUND", "HELI", "JET")
        if snap["connected"] and not DEMO:
            k_srv = 1.0 - math.exp(-dt * 28.0)
            cur_pan += (snap["pan"] - cur_pan) * k_srv
            cur_tilt += (snap["tilt"] - cur_tilt) * k_srv
            cur_az, cur_el = beam_angles_from_servo(cur_pan, cur_tilt)
            laser_on = bool(snap["laser"])
            auto_engage = not bool(snap["manual"])
            moving_mode = bool(snap["moving_mode"])
            state_code = snap["state"]
            muzzle_v0 = clamp(snap["v0"], 25.0, 120.0)
            drag_k = clamp(snap["kd"], 0.0, 0.05)
            wind_x = clamp(snap["wind_x"], -25.0, 25.0)
            kills = snap["hits"]

            if not mcu_synced:
                cur_pan, cur_tilt = snap["pan"], snap["tilt"]
                cur_az, cur_el = beam_angles_from_servo(cur_pan, cur_tilt)
                last_mcu_shot_seq = snap["shot_seq"]
                was_alive_mcu = bool(snap["enemy_alive"])
                prev_rx_seq = snap["seq"]
                mcu_synced = True
            elif snap["shot_seq"] > last_mcu_shot_seq:
                last_mcu_shot_seq = snap["shot_seq"]
                spawn_projectile(cur_az, cur_el)

            veh_str = VEH_NAMES[snap["veh"]] if 0 <= snap["veh"] < 3 else "GROUND"
            if snap["enemy_alive"]:
                was_alive_mcu = True
                last_mcu_pos = (snap["ex"], snap["ey"], snap["ez"])
                if not units or units[0].uid != snap["enemy_num"] or units[0].vehicle != veh_str:
                    units[:] = [Unit(
                        uid=snap["enemy_num"], kind="ENEMY", vehicle=veh_str,
                        x=snap["ex"], y=snap["ey"], z=snap["ez"],
                        vx=snap["evx"], vy=snap["evy"], vz=snap["evz"],
                        roam=False, speed=0.0,
                    )]
                else:
                    u0 = units[0]
                    u0.vx, u0.vy, u0.vz = snap["evx"], snap["evy"], snap["evz"]
                    u0.x += u0.vx * dt
                    u0.y += u0.vy * dt
                    u0.z += u0.vz * dt
                    if snap["seq"] != prev_rx_seq:
                        err = math.sqrt((snap["ex"] - u0.x) ** 2 + (snap["ey"] - u0.y) ** 2 + (snap["ez"] - u0.z) ** 2)
                        blend = 1.0 if err > 4.0 else 0.55
                        u0.x += (snap["ex"] - u0.x) * blend
                        u0.y += (snap["ey"] - u0.y) * blend
                        u0.z += (snap["ez"] - u0.z) * blend
            else:
                if was_alive_mcu:
                    was_alive_mcu = False
                    scene.spawn_explosion(*last_mcu_pos, ORANGE)
                    shoot_down_until = now_t + 1.4
                units.clear()

            prev_rx_seq = snap["seq"]
            active_t = units[0] if units else None
            selected_uid = active_t.uid if active_t else None
            shoot_flash = (state_code == ST_SHOOT_DOWN) or (now_t < shoot_down_until)
            fc = compute_fire_control(active_t, muzzle_v0, drag_k, shoot_down_flash=shoot_flash, wind_x=wind_x)
            fc.arc_pts = [(p[0], p[1], p[2]) for p in simulate_trajectory(cur_az, cur_el, muzzle_v0, drag_k, max_t=2.6, wind_x=wind_x)]

            for prj in projectiles:
                prj.step(dt)
                if prj.alive and active_t is not None:
                    if math.sqrt((prj.px - active_t.x) ** 2 + (prj.py - active_t.y) ** 2 + (prj.pz - active_t.z) ** 2) < 2.6:
                        prj.alive = False
                        scene.spawn_explosion(active_t.x, active_t.y, active_t.z, CYAN)
        else:
            mcu_synced = False
            if not auto_engage:
                keys = pygame.key.get_pressed()
                if keys[pygame.K_LEFT]:
                    cur_pan = clamp(cur_pan - 55.0 * dt, X_MIN, X_MAX)
                if keys[pygame.K_RIGHT]:
                    cur_pan = clamp(cur_pan + 55.0 * dt, X_MIN, X_MAX)
                if keys[pygame.K_UP]:
                    cur_tilt = clamp(cur_tilt - 55.0 * dt, Y_MIN, Y_MAX)
                if keys[pygame.K_DOWN]:
                    cur_tilt = clamp(cur_tilt + 55.0 * dt, Y_MIN, Y_MAX)

            if not units and auto_respawn_at > 0.0 and now_t >= auto_respawn_at:
                nu = spawn_random_static_enemy()
                selected_uid = nu.uid
                auto_respawn_at = 0.0

            for u in units:
                u.step(dt)
            units[:] = [u for u in units if u.alive]

            active_t = select_best_target()
            shoot_flash = now_t < shoot_down_until
            fc = compute_fire_control(active_t, muzzle_v0, drag_k, shoot_down_flash=shoot_flash, wind_x=wind_x)

            if not auto_engage:
                cur_az, cur_el = beam_angles_from_servo(cur_pan, cur_tilt)
                laser_on = True
                state_code = ST_SHOOT_DOWN if shoot_flash else (ST_OUT_RANGE if (active_t and not fc.in_range) else (ST_DETECTED if active_t else ST_IDLE))
                fc.arc_pts = [(p[0], p[1], p[2]) for p in simulate_trajectory(cur_az, cur_el, muzzle_v0, drag_k, max_t=2.6, wind_x=wind_x)]
            else:
                k_s = 1.0 - math.exp(-dt * 10.0)
                cur_pan += (fc.servo_x - cur_pan) * k_s
                cur_tilt += (fc.servo_y - cur_tilt) * k_s
                cur_az, cur_el = beam_angles_from_servo(cur_pan, cur_tilt)
                laser_on = fc.fire_allowed
                state_code = fc.state
                fire_cooldown = max(0.0, fire_cooldown - dt)
                if fc.fire_allowed and fc.target is not None:
                    if abs(cur_pan - fc.servo_x) < 4.5 and abs(cur_tilt - fc.servo_y) < 4.5 and fire_cooldown <= 0.0:
                        spawn_projectile(cur_az, cur_el)
                        fire_cooldown = 0.30

            for prj in projectiles:
                prj.step(dt)
                if prj.alive and active_t is not None:
                    if math.sqrt((prj.px - active_t.x) ** 2 + (prj.py - active_t.y) ** 2 + (prj.pz - active_t.z) ** 2) < 2.6:
                        prj.alive = False
                        kills += 1
                        shoot_down_until = now_t + 1.4
                        scene.spawn_explosion(active_t.x, active_t.y, active_t.z, ORANGE)
                        active_t.alive = False
                        auto_respawn_at = now_t + 1.5

        projectiles = [p for p in projectiles if p.alive][-12:]
        units[:] = [u for u in units if u.alive]
        scene.step(dt)
        if len(scene.explosions) > 6:
            scene.explosions = scene.explosions[-6:]

        # ==================== RENDER FULL-FIT DASHBOARD ====================
        win.fill(BG)

        # 1. Header Bar
        hr = lay.hdr_rect
        pygame.draw.rect(win, PANEL_HDR, hr)
        pygame.draw.rect(win, BORDER, hr, 1)
        pygame.draw.rect(win, CYAN, (hr.x, hr.y, 3, hr.h))
        t_lbl = lay.f_title.render(lay.title_txt, True, TEXT)
        win.blit(t_lbl, (hr.x + 12, hr.y + (hr.h - t_lbl.get_height()) // 2))

        draw_button(win, lay.btn_auto,  "[A] MODE:AUTO" if auto_engage else "[M] MODE:MANUAL", lay.f_sm, active=auto_engage, col=GREEN if auto_engage else YELLOW)
        draw_button(win, lay.btn_clear, "[N] NEXT TGT", lay.f_sm, active=False, col=ORANGE)
        draw_button(win, lay.btn_full,  "[F11] EXIT" if fullscreen else "[F11] FULL", lay.f_sm, active=fullscreen, col=CYAN)

        ist_now = datetime.now(IST).strftime("%H:%M:%S")
        link_txt = "WOKWI" if snap["connected"] else ("DEMO" if DEMO else "WAIT")
        link_col = GREEN if snap["connected"] else (YELLOW if DEMO else RED)
        l_surf = lay.f_sm.render(f"{link_txt} {ist_now}", True, link_col)
        win.blit(l_surf, (lay.btn_full.x - l_surf.get_width() - 10, hr.y + (hr.h - l_surf.get_height()) // 2))

        # 2. Main 2.5D Battlefield
        if not auto_engage:
            mode_hint = (
                "WOKWI MANUAL — SET SERVOS VIA JOYSTICK & PRESS SHOOT  |  [N] NEXT STATIC TARGET"
            )
        else:
            mode_hint = (
                "WOKWI AUTO — HANDS-OFF AUTOMATIC TRACKING & SHOOT-DOWN  |  [N] NEXT TARGET"
            )
        draw_panel(win, lay.fld_rect, mode_hint, lay.f_hdr, lay.hh, CYAN)
        scene.render(field_surf, units, active_t, fc, cur_az, cur_el, laser_on, projectiles, drawing_path, lay.f_sm, now_t)
        win.blit(field_surf, (lay.scene_x, lay.scene_y))

        # 3. Bottom Views: Top-Down + Wide Side Elevation
        draw_panel(win, lay.top_rect, "TOP-DOWN (X / PAN +/-50 DEG)", lay.f_hdr, lay.hh, CYAN)
        draw_top_view(win, lay.top_rect, lay.hh, units, active_t, fc, cur_az, cur_el, laser_on, projectiles, drawing_path, lay.f_xs)

        draw_panel(win, lay.side_rect, "WIDE SIDE ELEVATION VIEW (Y / TILT + Z HEIGHT  —  ARM LASER TANGENT vs DRAG BULLET ARC)", lay.f_hdr, lay.hh, CYAN)
        draw_side_view(win, lay.side_rect, lay.hh, units, active_t, fc, cur_az, cur_el, laser_on, projectiles, lay.f_xs)

        # 4. Right Hardware & Ballistics Column (strictly clipped & fitted inside tele_rect)
        draw_panel(win, lay.tele_rect, "STM32 WOKWI HARDWARE & BALLISTICS", lay.f_hdr, lay.hh, YELLOW)
        win.set_clip(lay.tele_rect.inflate(-2, -2))
        tx0, ty0 = lay.tx0, lay.ty0
        tw_max = max(80, lay.tele_rect.right - tx0 - 8)
        row_lbl_max = max(60, lay.btn_v0_m.x - tx0 - 8)

        blit_fit(win, lay.f_hdr, "GIMBAL & SERVO ANGLES", CYAN, tx0, ty0, tw_max)
        blit_fit(win, lay.f_val, f"PAN X: {cur_pan:5.1f} deg   AZ: {cur_az:+5.1f}", TEXT, tx0, ty0 + int(18 * lay.sy), tw_max)
        blit_fit(win, lay.f_val, f"TILT Y:{cur_tilt:5.1f} deg   EL: {cur_el:+5.1f}", TEXT, tx0, ty0 + int(37 * lay.sy), tw_max)
        if fc.target is not None:
            on_tgt = abs(cur_pan - fc.servo_x) <= 4.0 and abs(cur_tilt - fc.servo_y) <= 4.0 and fc.in_range
            guide_col = GREEN if on_tgt else YELLOW
            guide_txt = f"SET -> P:{fc.servo_x:5.1f}  T:{fc.servo_y:5.1f}" + (" [LOCK!]" if on_tgt else f"  t:{fc.flight_time:.1f}s")
        else:
            guide_col = DIM
            guide_txt = "SET -> P: ---   T: ---  (No target)"
        blit_fit(win, lay.f_sm, guide_txt, guide_col, tx0, ty0 + int(57 * lay.sy), tw_max)

        led_y = ty0 + int(78 * lay.sy)
        blit_fit(win, lay.f_hdr, "WOKWI STATUS INDICATORS (PB12-15 + PA2)", CYAN, tx0, led_y, tw_max)
        leds = [
            ("ENEMY DETECTED", state_code == ST_DETECTED, YELLOW),
            ("SHOOT DOWN / HIT", state_code == ST_SHOOT_DOWN, GREEN),
            ("OUT OF RANGE (AUTO-DEL)", state_code == ST_OUT_RANGE, ORANGE),
            ("LASER LED (PA2)", laser_on, RED),
        ]
        for idx, (lname, on, lcol) in enumerate(leds):
            ly = led_y + int((18 + idx * 17) * lay.sy)
            r_led = max(4, int(5 * lay.s))
            pygame.draw.circle(win, lcol if on else (22, 34, 44), (tx0 + 6, ly + 6), r_led)
            pygame.draw.circle(win, lcol, (tx0 + 6, ly + 6), r_led, 1)
            blit_fit(win, lay.f_sm, lname, TEXT if on else DIM, tx0 + 18, ly, tw_max - 18)

        tg_y = led_y + int(90 * lay.sy)
        blit_fit(win, lay.f_hdr, "ACTIVE TARGET TELEMETRY", CYAN, tx0, tg_y, tw_max)
        if fc.target is not None:
            blit_fit(
                win, lay.f_sm,
                f"{fc.target.vehicle} #{fc.target.uid}  ({fc.target.x:+.1f},{fc.target.y:.1f},{fc.target.z:.1f})m",
                TEXT, tx0, tg_y + int(17 * lay.sy), tw_max,
            )
            blit_fit(
                win, lay.f_sm,
                f"RNG: {fc.slant_range:.1f} m  SPD: {math.hypot(fc.target.vx, fc.target.vy):.1f} m/s",
                TEXT, tx0, tg_y + int(32 * lay.sy), tw_max,
            )
        else:
            blit_fit(win, lay.f_sm, "TARGET DESTROYED / NEXT...", DIM, tx0, tg_y + int(17 * lay.sy), tw_max)
        blit_fit(win, lay.f_sm, f"HITS: {kills}   US-HC04: {snap['us_m']:.1f} m", GREEN, tx0, tg_y + int(47 * lay.sy), tw_max)

        draw_button(win, lay.btn_fire_rect, "[SPACE] FIRE SHOT", lay.f_hdr, active=fc.fire_allowed, col=ORANGE)

        blit_fit(win, lay.f_sm, f"MUZZLE SPEED (v0): {muzzle_v0:4.0f} m/s", TEXT, tx0, lay.btn_v0_m.y + 3, row_lbl_max)
        draw_button(win, lay.btn_v0_m, "-", lay.f_sm)
        draw_button(win, lay.btn_v0_p, "+", lay.f_sm)

        blit_fit(win, lay.f_sm, f"AIR DRAG (k_d)   : {drag_k:0.3f} /m", TEXT, tx0, lay.btn_kd_m.y + 3, row_lbl_max)
        draw_button(win, lay.btn_kd_m, "-", lay.f_sm)
        draw_button(win, lay.btn_kd_p, "+", lay.f_sm)

        blit_fit(win, lay.f_sm, f"CROSSWIND (W_x)  : {wind_x:+5.1f} m/s", TEXT, tx0, lay.btn_z_m.y + 3, row_lbl_max)
        draw_button(win, lay.btn_z_m, "-", lay.f_sm)
        draw_button(win, lay.btn_z_p, "+", lay.f_sm)

        link_line = f"{'WOKWI AUTO' if auto_engage else 'WOKWI MANUAL'} | {snap['err'] or 'RFC2217:4000'} (SEQ {snap['seq']})"
        blit_fit(win, lay.f_xs, link_line, DIM, tx0, lay.link_y, tw_max)

        cr = lay.console_rect
        pygame.draw.rect(win, (7, 15, 24), cr)
        pygame.draw.rect(win, CYAN if console_active else BORDER, cr, 1)
        prompt = f"> {console_text}{'_' if console_active else ''}" if (console_active or console_text) else " [/] STM32 cmd (E x,y,z / V 65 / F / N) + Enter"
        p_surf = lay.f_xs.render(prompt, True, TEXT if console_active else DIM)
        if p_surf.get_width() > cr.w - 10:
            sc = (cr.w - 10) / float(p_surf.get_width())
            p_surf = pygame.transform.smoothscale(p_surf, (cr.w - 10, max(6, int(round(p_surf.get_height() * sc)))))
        win.blit(p_surf, (cr.x + 6, cr.y + (cr.h - p_surf.get_height()) // 2))
        win.set_clip(None)

        pygame.display.flip()

        frame_count += 1
        if SHOT and frame_count >= 90:
            pygame.image.save(win, SHOT)
            print(f"Saved screenshot: {SHOT}")
            break

    pygame.quit()


if __name__ == "__main__":
    main()
