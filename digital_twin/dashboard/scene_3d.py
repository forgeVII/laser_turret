"""Lightweight 60 FPS 2.5D Battlefield & Dual-Weapon Turret Renderer."""

import math
import random
from typing import List, Optional, Tuple
import pygame

from ballistics import (
    FIELD_X_MIN, FIELD_X_MAX, FIELD_Y_MIN, FIELD_Y_MAX, FIELD_Z_MIN, FIELD_Z_MAX,
    TURRET_Z,
    clamp, dir_from_az_el, compute_bore_laser_ray,
)


def _lerp_col(c1, c2, t):
    t = clamp(t, 0.0, 1.0)
    inv = 1.0 - t
    return (
        int(c1[0] * inv + c2[0] * t),
        int(c1[1] * inv + c2[1] * t),
        int(c1[2] * inv + c2[2] * t),
    )


class Explosion:
    def __init__(self, x: float, y: float, z: float, color=(255, 180, 60)):
        self.x, self.y, self.z = x, y, z
        self.color = color
        self.age = 0.0
        self.duration = 0.65
        rng = random.Random(int((x * 37 + y * 19 + z * 11) * 100))
        self.sparks = [
            [
                x, y, z,
                rng.uniform(-7.0, 7.0),
                rng.uniform(-7.0, 7.0),
                rng.uniform(2.0, 9.5),
            ]
            for _ in range(16)
        ]

    @property
    def alive(self) -> bool:
        return self.age < self.duration

    def step(self, dt: float):
        self.age += dt
        for s in self.sparks:
            s[0] += s[3] * dt
            s[1] += s[4] * dt
            s[2] = max(0.0, s[2] + s[5] * dt)
            s[5] -= 9.81 * dt


class BattlefieldScene:
    """2.5D perspective tactical field with turret placed cleanly at bottom-center."""

    # Camera pitched slightly up (-4 deg) with horizon at 42% so BOTH ground units and 20m+ Jets fit below toolbar
    CAM_X = 0.0
    CAM_Y = -7.5
    CAM_Z = 3.2
    CAM_PITCH_DEG = -4.0

    def __init__(self, w: int, h: int):
        self.w = w
        self.h = h
        self.focal = w * 0.48
        self._backdrop = self._build_backdrop(w, h)
        self.explosions: List[Explosion] = []
        self.muzzle_flash = 0.0

    def _build_backdrop(self, w: int, h: int) -> pygame.Surface:
        surf = pygame.Surface((w, h))
        horizon_y = int(h * 0.42)
        sky_top = (6, 13, 24)
        sky_bot = (15, 36, 56)
        for y in range(horizon_y):
            t = y / max(1, horizon_y - 1)
            pygame.draw.line(surf, _lerp_col(sky_top, sky_bot, t), (0, y), (w, y))

        rng = random.Random(101)
        ridge = [(0, horizon_y)]
        for x in range(0, w + 24, 24):
            ridge.append((x, horizon_y - rng.randint(5, 22)))
        ridge.append((w, horizon_y))
        pygame.draw.polygon(surf, (12, 27, 43), ridge)

        g_far = (9, 22, 31)
        g_near = (15, 33, 41)
        for y in range(horizon_y, h):
            t = (y - horizon_y) / max(1, h - horizon_y - 1)
            pygame.draw.line(surf, _lerp_col(g_far, g_near, t), (0, y), (w, y))

        pygame.draw.line(surf, (36, 84, 110), (0, horizon_y), (w, horizon_y), 1)
        return surf

    def project(self, wx: float, wy: float, wz: float) -> Optional[Tuple[int, int, float]]:
        dx = wx - self.CAM_X
        dy = wy - self.CAM_Y
        dz = wz - self.CAM_Z

        ang = math.radians(self.CAM_PITCH_DEG)
        ca, sa = math.cos(ang), math.sin(ang)
        cy = dy * ca - dz * sa
        cz = dy * sa + dz * ca
        if cy < 0.7:
            return None
        sx = self.w * 0.5 + (dx / cy) * self.focal
        sy = self.h * 0.42 - (cz / cy) * self.focal
        return int(round(sx)), int(round(sy)), cy

    def unproject_to_ground(self, sx: int, sy: int, target_z: float = 0.0) -> Optional[Tuple[float, float, float]]:
        nx = (sx - self.w * 0.5) / self.focal
        nz = (self.h * 0.42 - sy) / self.focal
        ang = math.radians(self.CAM_PITCH_DEG)
        ca, sa = math.cos(ang), math.sin(ang)
        ry = 1.0 * ca + nz * sa
        rz = -1.0 * sa + nz * ca
        rx = nx
        if abs(rz) < 1e-4:
            return None
        t = (target_z - self.CAM_Z) / rz
        if t <= 0.0:
            return None
        wx = clamp(self.CAM_X + rx * t, FIELD_X_MIN, FIELD_X_MAX)
        wy = clamp(self.CAM_Y + ry * t, FIELD_Y_MIN, FIELD_Y_MAX)
        return wx, wy, clamp(target_z, FIELD_Z_MIN, FIELD_Z_MAX)

    def trigger_shot(self):
        self.muzzle_flash = 1.0

    def spawn_explosion(self, x: float, y: float, z: float, color=(255, 190, 60)):
        self.explosions.append(Explosion(x, y, z, color))

    def step(self, dt: float):
        self.muzzle_flash = max(0.0, self.muzzle_flash - dt * 12.0)
        for ex in self.explosions:
            ex.step(dt)
        self.explosions = [ex for ex in self.explosions if ex.alive]

    def _draw_grid_and_arcs(self, surf: pygame.Surface):
        grid_col = (19, 46, 61)
        for gx in range(-40, 41, 10):
            p0 = self.project(gx, 2.0, 0.0)
            p1 = self.project(gx, 92.0, 0.0)
            if p0 and p1:
                pygame.draw.aaline(surf, grid_col, p0[:2], p1[:2])
        for gy in range(10, 91, 10):
            p0 = self.project(-40.0, gy, 0.0)
            p1 = self.project(40.0, gy, 0.0)
            if p0 and p1:
                pygame.draw.aaline(surf, grid_col, p0[:2], p1[:2])

        arc_col = (25, 76, 98)
        for r in (20, 40, 60, 80):
            pts = []
            for a in range(-50, 51, 5):
                rad = math.radians(a)
                p = self.project(r * math.sin(rad), r * math.cos(rad), 0.0)
                if p:
                    pts.append(p[:2])
            if len(pts) >= 2:
                pygame.draw.aalines(surf, arc_col, False, pts)

        for a in (-50, 50):
            rad = math.radians(a)
            p0 = self.project(0.0, 0.0, 0.0)
            p1 = self.project(92.0 * math.sin(rad), 92.0 * math.cos(rad), 0.0)
            if p0 and p1:
                pygame.draw.aaline(surf, (40, 88, 78), p0[:2], p1[:2])

    def _draw_turret(self, surf: pygame.Surface, az_deg: float, el_deg: float, laser_on: bool, weapon_mode: int):
        """Compact pan-tilt turret pedestal & emitter head (no long protruding stick)."""
        base_p = self.project(0.0, 0.0, 0.0)
        piv_p = self.project(0.0, 0.0, TURRET_Z)
        if not base_p or not piv_p:
            return
        bx, by, _ = base_p
        px, py, _ = piv_p

        # Thin clean tripod legs & mast
        for lx, ly in ((-0.85, -0.35), (0.85, -0.35), (0.0, 0.85)):
            lp = self.project(lx, ly, 0.0)
            if lp:
                pygame.draw.line(surf, (56, 78, 92), (px, py + 6), lp[:2], 2)
        pygame.draw.line(surf, (86, 120, 140), (bx, by), (px, py), 3)

        # Compact 2-axis gimbal hub + directional indicator tick (no long stick)
        pygame.draw.circle(surf, (20, 38, 54), (px, py), 11)
        pygame.draw.circle(surf, (0, 215, 240), (px, py), 11, 1)

        # Tiny muzzle indicator dot aligned with azimuth/elevation
        dx, dy, dz = dir_from_az_el(az_deg, el_deg)
        tip_p = self.project(dx * 0.45, dy * 0.45, TURRET_Z + dz * 0.45)
        if tip_p:
            tx, ty, _ = tip_p
            pygame.draw.line(surf, (210, 230, 245), (px, py), (tx, ty), 2)
            pygame.draw.circle(surf, (255, 70, 70) if laser_on else (130, 60, 60), (tx, ty), 3)

            if self.muzzle_flash > 0.05:
                r = int(5 + 9 * self.muzzle_flash)
                pygame.draw.circle(surf, (255, 225, 130), (tx, ty), r, 1)
                pygame.draw.circle(surf, (255, 255, 255), (tx, ty), max(2, r // 2))

    def render(
        self,
        surf: pygame.Surface,
        units,
        active_target,
        fc,
        az_deg: float,
        el_deg: float,
        laser_on: bool,
        projectiles,
        drawing_path: List[Tuple[float, float, float]],
        font_sm: pygame.font.Font,
        now_t: float,
    ):
        surf.blit(self._backdrop, (0, 0))
        self._draw_grid_and_arcs(surf)

        # Drawn flight path for Heli
        for u in units:
            if not u.alive or len(u.path) < 2:
                continue
            pts = [self.project(wx, wy, wz) for (wx, wy, wz) in u.path]
            pts = [p[:2] for p in pts if p is not None]
            if len(pts) >= 2:
                pygame.draw.aalines(surf, (185, 75, 82), False, pts)

        if len(drawing_path) >= 2:
            pts = [self.project(wx, wy, wz) for (wx, wy, wz) in drawing_path]
            pts = [p[:2] for p in pts if p is not None]
            if len(pts) >= 2:
                pygame.draw.aalines(surf, (255, 215, 80), False, pts)

        # Straight Laser Line coaxially aligned with turret arm (starting tangent of projectile)
        bore_ray = compute_bore_laser_ray(az_deg, el_deg, ray_len=max(65.0, fc.slant_range + 8.0))
        p0 = self.project(*bore_ray[0])
        p1 = self.project(*bore_ray[1])
        if p0 and p1:
            lcol = (255, 58, 70) if laser_on else (165, 48, 56)
            pygame.draw.aaline(surf, lcol, p0[:2], p1[:2])

        # Curved Ballistic Projectile Indicator Line (falls below the laser tangent via gravity + drag)
        if len(fc.arc_pts) >= 2:
            arc_2d = []
            for pt in fc.arc_pts:
                pr = self.project(pt[0], pt[1], pt[2])
                if pr:
                    arc_2d.append(pr[:2])
            if len(arc_2d) >= 2:
                arc_col = (0, 230, 255) if fc.fire_allowed else (255, 165, 45)
                for i in range(len(arc_2d) - 1):
                    if ((i + int(now_t * 14)) % 3) != 0:
                        pygame.draw.aaline(surf, arc_col, arc_2d[i], arc_2d[i + 1])
                if fc.in_range and fc.target is not None:
                    ip = self.project(*fc.pred_pos)
                    if ip:
                        ix, iy, _ = ip
                        pygame.draw.circle(surf, (0, 235, 255), (ix, iy), 7, 1)
                        pygame.draw.line(surf, (0, 235, 255), (ix - 10, iy), (ix + 10, iy), 1)
                        pygame.draw.line(surf, (0, 235, 255), (ix, iy - 10), (ix, iy + 10), 1)

        # Depth-sort units (far -> near)
        sorted_units = []
        for u in units:
            if not u.alive:
                continue
            pr = self.project(u.x, u.y, u.z)
            if pr:
                sorted_units.append((pr[2], u, pr))
        sorted_units.sort(key=lambda item: -item[0])

        for depth, u, (ux, uy, _) in sorted_units:
            gp = self.project(u.x, u.y, 0.0)
            sz = max(6, min(18, int(340.0 / max(9.0, depth))))
            if gp:
                pygame.draw.ellipse(surf, (7, 15, 21), (gp[0] - sz, gp[1] - sz // 3, sz * 2, max(4, sz * 2 // 3)))
                pygame.draw.aaline(surf, (52, 85, 105), (ux, uy), gp[:2])

            col = (255, 68, 82)
            edge_col = (255, 225, 225)
            prefix = "J" if u.vehicle == "JET" else ("H" if u.vehicle == "HELI" else "G")
            tag = f"{prefix}#{u.uid}"

            if u.vehicle == "JET":
                dir_x = 1 if u.vx >= 0 else -1
                w = max(8, int(sz * 1.35))
                pts = [(ux + dir_x * w, uy), (ux - dir_x * (w // 2), uy - max(5, w // 2)),
                       (ux - dir_x * w, uy), (ux - dir_x * (w // 2), uy + max(5, w // 2))]
                pygame.draw.polygon(surf, col, pts)
                pygame.draw.polygon(surf, edge_col, pts, 1)
                pygame.draw.circle(surf, (255, 210, 90), (ux - dir_x * (w + 2), uy), 2)
            elif u.vehicle == "HELI":
                bw = max(7, int(sz * 0.9))
                bh = max(4, int(sz * 0.5))
                pygame.draw.ellipse(surf, col, (ux - bw, uy - bh, bw * 2, bh * 2))
                pygame.draw.ellipse(surf, edge_col, (ux - bw, uy - bh, bw * 2, bh * 2), 1)
                dir_x = -1 if u.vx >= 0 else 1
                pygame.draw.line(surf, edge_col, (ux + dir_x * bw, uy), (ux + dir_x * (bw + 8), uy - 2), 1)
                pygame.draw.line(surf, (150, 175, 190), (ux - bw + 2, uy + bh + 3), (ux + bw - 2, uy + bh + 3), 1)
                rotor_w = max(6, int((bw + 7) * abs(math.cos(now_t * 22.0 + u.uid))))
                pygame.draw.line(surf, (220, 245, 255), (ux - rotor_w, uy - bh - 3), (ux + rotor_w, uy - bh - 3), 1)
            else:
                pts = [(ux, uy - sz), (ux + sz, uy), (ux, uy + sz), (ux - sz, uy)]
                pygame.draw.polygon(surf, col, pts)
                pygame.draw.polygon(surf, edge_col, pts, 1)

            if active_target is not None and u.uid == active_target.uid:
                pygame.draw.rect(surf, (255, 220, 70), (ux - sz - 4, uy - sz - 4, (sz + 4) * 2, (sz + 4) * 2), 1)

            lbl = font_sm.render(tag, True, (225, 238, 248))
            surf.blit(lbl, (ux - lbl.get_width() // 2, uy - sz - 15))

        # Projectiles + thin motion trails
        for prj in projectiles:
            if not prj.alive:
                continue
            gp = self.project(prj.px, prj.py, 0.0)
            pp = self.project(prj.px, prj.py, prj.pz)
            if gp:
                pygame.draw.circle(surf, (10, 18, 24), gp[:2], 3)
            if len(prj.trail) >= 2:
                tpts = [self.project(*tp) for tp in prj.trail]
                tpts = [tp[:2] for tp in tpts if tp is not None]
                if len(tpts) >= 2:
                    pygame.draw.aalines(surf, (255, 195, 75), False, tpts)
            if pp:
                pygame.draw.circle(surf, (255, 240, 140), pp[:2], 3)

        # Explosions
        for ex in self.explosions:
            alpha = 1.0 - ex.age / ex.duration
            ep = self.project(ex.x, ex.y, ex.z)
            if ep:
                rad = int(6 + (1.0 - alpha) * 24)
                pygame.draw.circle(surf, ex.color, ep[:2], rad, 1)
            for s in ex.sparks:
                sp = self.project(s[0], s[1], s[2])
                if sp:
                    pygame.draw.circle(surf, (255, 220, 110), sp[:2], max(1, int(2.5 * alpha)))

        # Compact Foreground Turret Mount
        self._draw_turret(surf, az_deg, el_deg, laser_on, 1)
