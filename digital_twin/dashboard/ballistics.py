"""3D Tilt-First Kinematics, Quadratic Air-Drag Ballistics & Moving-Path Solver."""

import math
import random
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

GRAVITY = 9.81
TURRET_Z = 1.4  # m above ground

# Locked STM32 servo envelope
CENTRE_X = 100.0
CENTRE_Y = 80.0
X_MIN, X_MAX = 50.0, 150.0
Y_MIN, Y_MAX = 40.0, 140.0

# Battlefield bounds (meters)
FIELD_X_MIN, FIELD_X_MAX = -42.0, 42.0
FIELD_Y_MIN, FIELD_Y_MAX = 4.0, 92.0
FIELD_Z_MIN, FIELD_Z_MAX = 0.0, 28.0

# Turret states (synced with STM32 LEDs & OLED)
ST_IDLE = 0
ST_DETECTED = 1
ST_SHOOT_DOWN = 2
ST_OUT_RANGE = 3
ST_UNKNOWN = 4
ST_FRIEND = 5

WPN_LASER = 0
WPN_ALL = 1  # Laser sight + ballistic trajectory indicator + gun projectile


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


# ---------------------------------------------------------------------------
# Tilt-First Turret Kinematics (matches physical & Wokwi firmware)
# ---------------------------------------------------------------------------
def servo_to_angles(x: float, y: float) -> Tuple[float, float]:
    return x - CENTRE_X, CENTRE_Y - y


def angles_to_servo(pan: float, tilt: float) -> Tuple[float, float]:
    return CENTRE_X + pan, CENTRE_Y - tilt


def beam_dir_from_servo(x: float, y: float) -> Tuple[float, float, float]:
    pan, tilt = servo_to_angles(x, y)
    cp, sp = math.cos(math.radians(pan)), math.sin(math.radians(pan))
    ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    return (sp, cp * ct, cp * st)


def beam_angles_from_servo(x: float, y: float) -> Tuple[float, float]:
    dx, dy, dz = beam_dir_from_servo(x, y)
    az = math.degrees(math.atan2(dx, dy))
    el = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
    return az, el


def direction_to_servo(az_deg: float, el_deg: float) -> Tuple[float, float, bool]:
    """Convert beam (az, el) degrees -> (servoX, servoY, in_envelope)."""
    ce, se = math.cos(math.radians(el_deg)), math.sin(math.radians(el_deg))
    ca, sa = math.cos(math.radians(az_deg)), math.sin(math.radians(az_deg))
    s_pan = ce * sa
    c_pan = math.sqrt(max(0.0, ce * ce * ca * ca + se * se))
    pan = math.degrees(math.atan2(s_pan, c_pan))
    tilt = math.degrees(math.atan2(se, ce * ca))
    sx, sy = angles_to_servo(pan, tilt)
    in_env = (X_MIN - 0.5 <= sx <= X_MAX + 0.5) and (Y_MIN - 0.5 <= sy <= Y_MAX + 0.5)
    return clamp(sx, X_MIN, X_MAX), clamp(sy, Y_MIN, Y_MAX), in_env


def dir_from_az_el(az_deg: float, el_deg: float) -> Tuple[float, float, float]:
    ca, sa = math.cos(math.radians(az_deg)), math.sin(math.radians(az_deg))
    ce, se = math.cos(math.radians(el_deg)), math.sin(math.radians(el_deg))
    return (ce * sa, ce * ca, se)


# ---------------------------------------------------------------------------
# Quadratic Air-Drag + Crosswind RK4 Ballistics
# ---------------------------------------------------------------------------
def _accel(vx: float, vy: float, vz: float, drag_k: float, wind_x: float = 0.0) -> Tuple[float, float, float]:
    rvx = vx - wind_x
    spd = math.sqrt(rvx * rvx + vy * vy + vz * vz)
    fd = drag_k * spd
    return (-fd * rvx, -fd * vy, -GRAVITY - fd * vz)


def rk4_step(
    px: float, py: float, pz: float,
    vx: float, vy: float, vz: float,
    dt: float, drag_k: float, wind_x: float = 0.0
) -> Tuple[float, float, float, float, float, float]:
    ax1, ay1, az1 = _accel(vx, vy, vz, drag_k, wind_x)
    k1_vx, k1_vy, k1_vz = ax1 * dt, ay1 * dt, az1 * dt
    k1_px, k1_py, k1_pz = vx * dt, vy * dt, vz * dt

    vx2, vy2, vz2 = vx + 0.5 * k1_vx, vy + 0.5 * k1_vy, vz + 0.5 * k1_vz
    ax2, ay2, az2 = _accel(vx2, vy2, vz2, drag_k, wind_x)
    k2_vx, k2_vy, k2_vz = ax2 * dt, ay2 * dt, az2 * dt
    k2_px, k2_py, k2_pz = vx2 * dt, vy2 * dt, vz2 * dt

    vx3, vy3, vz3 = vx + 0.5 * k2_vx, vy + 0.5 * k2_vy, vz + 0.5 * k2_vz
    ax3, ay3, az3 = _accel(vx3, vy3, vz3, drag_k, wind_x)
    k3_vx, k3_vy, k3_vz = ax3 * dt, ay3 * dt, az3 * dt
    k3_px, k3_py, k3_pz = vx3 * dt, vy3 * dt, vz3 * dt

    vx4, vy4, vz4 = vx + k3_vx, vy + k3_vy, vz + k3_vz
    ax4, ay4, az4 = _accel(vx4, vy4, vz4, drag_k, wind_x)
    k4_vx, k4_vy, k4_vz = ax4 * dt, ay4 * dt, az4 * dt
    k4_px, k4_py, k4_pz = vx4 * dt, vy4 * dt, vz4 * dt

    return (
        px + (k1_px + 2 * k2_px + 2 * k3_px + k4_px) / 6.0,
        py + (k1_py + 2 * k2_py + 2 * k3_py + k4_py) / 6.0,
        pz + (k1_pz + 2 * k2_pz + 2 * k3_pz + k4_pz) / 6.0,
        vx + (k1_vx + 2 * k2_vx + 2 * k3_vx + k4_vx) / 6.0,
        vy + (k1_vy + 2 * k2_vy + 2 * k3_vy + k4_vy) / 6.0,
        vz + (k1_vz + 2 * k2_vz + 2 * k3_vz + k4_vz) / 6.0,
    )


def simulate_trajectory(
    az_deg: float, el_deg: float, v0: float, drag_k: float,
    dt: float = 0.025, max_t: float = 5.0, wind_x: float = 0.0
) -> List[Tuple[float, float, float, float]]:
    """Return [(x, y, z, t), ...] from muzzle until ground hit or max_t."""
    dx, dy, dz = dir_from_az_el(az_deg, el_deg)
    px, py, pz = 0.0, 0.0, TURRET_Z
    vx, vy, vz = v0 * dx, v0 * dy, v0 * dz
    pts = [(px, py, pz, 0.0)]
    t = 0.0
    while t < max_t:
        nx, ny, nz, vx, vy, vz = rk4_step(px, py, pz, vx, vy, vz, dt, drag_k, wind_x)
        t += dt
        if nz <= 0.0:
            frac = pz / max(1e-6, pz - nz)
            pts.append((px + (nx - px) * frac, py + (ny - py) * frac, 0.0, t - dt * (1 - frac)))
            break
        px, py, pz = nx, ny, nz
        pts.append((px, py, pz, t))
        if math.hypot(px, py) > 125.0:
            break
    return pts


def _eval_z_at_horiz_range(
    el_deg: float, rh_target: float, v0: float, drag_k: float, dt: float = 0.025
) -> Tuple[bool, float, float]:
    """Shoot in 2D vertical plane (r, z) up to horizontal distance rh_target."""
    ce, se = math.cos(math.radians(el_deg)), math.sin(math.radians(el_deg))
    r, z = 0.0, TURRET_Z
    vr, vz = v0 * ce, v0 * se
    t = 0.0
    max_t = 6.0
    while t < max_t:
        spd = math.hypot(vr, vz)
        ar1 = -drag_k * spd * vr
        az1 = -GRAVITY - drag_k * spd * vz
        vr2, vz2 = vr + 0.5 * ar1 * dt, vz + 0.5 * az1 * dt
        spd2 = math.hypot(vr2, vz2)
        ar2 = -drag_k * spd2 * vr2
        az2 = -GRAVITY - drag_k * spd2 * vz2
        nr = r + vr2 * dt
        nz = z + vz2 * dt
        vr += ar2 * dt
        vz += az2 * dt
        t += dt
        if nr >= rh_target:
            frac = (rh_target - r) / max(1e-6, nr - r)
            z_at = z + (nz - z) * frac
            t_at = t - dt * (1.0 - frac)
            return True, z_at, t_at
        if nz < -2.0 or vr <= 0.2:
            return False, nz, t
        r, z = nr, nz
    return False, z, t


def solve_ballistic_elevation(
    rh: float, target_z: float, v0: float, drag_k: float
) -> Tuple[bool, float, float]:
    """Find low-angle ballistic elevation (deg) and flight time to hit (rh, target_z)."""
    if rh < 0.5:
        el = math.degrees(math.atan2(target_z - TURRET_Z, max(0.5, rh)))
        return True, el, 0.02

    los_el = math.degrees(math.atan2(target_z - TURRET_Z, rh))
    if los_el < -55.0 or los_el > 42.0:
        return False, los_el, 0.0

    # Sample coarse grid above LOS to bracket the low-angle trajectory solution
    best_el = None
    prev_el = max(-55.0, los_el - 1.0)
    ok_prev, z_prev, _ = _eval_z_at_horiz_range(prev_el, rh, v0, drag_k)
    err_prev = (z_prev - target_z) if ok_prev else -999.0

    lo_b, hi_b = None, None
    for cand in range(int(math.ceil(prev_el)) + 2, 46, 2):
        ok, z_at, _ = _eval_z_at_horiz_range(float(cand), rh, v0, drag_k)
        err = (z_at - target_z) if ok else -999.0
        if ok and err >= 0.0 and (not ok_prev or err_prev < 0.0):
            lo_b, hi_b = prev_el, float(cand)
            break
        if ok and abs(err) < 0.15:
            best_el = float(cand)
            break
        prev_el, ok_prev, err_prev = float(cand), ok, err

    if best_el is not None:
        _, _, t_hit = _eval_z_at_horiz_range(best_el, rh, v0, drag_k)
        return True, best_el, t_hit

    if lo_b is None or hi_b is None:
        return False, los_el, 0.0

    # Bisection refinement
    t_hit = 0.5
    for _ in range(14):
        mid = 0.5 * (lo_b + hi_b)
        ok, z_at, t_at = _eval_z_at_horiz_range(mid, rh, v0, drag_k)
        if not ok or z_at < target_z:
            lo_b = mid
        else:
            hi_b = mid
            t_hit = t_at
    el_sol = 0.5 * (lo_b + hi_b)
    ok, z_chk, t_hit = _eval_z_at_horiz_range(el_sol, rh, v0, drag_k)
    if not ok or abs(z_chk - target_z) > 0.6:
        return False, el_sol, 0.0
    return True, el_sol, t_hit


# ---------------------------------------------------------------------------
# Battlefield Entities, Drawn Paths & Fire-Control Solution
# ---------------------------------------------------------------------------
@dataclass
class Unit:
    uid: int
    kind: str  # "ENEMY"
    x: float
    y: float
    z: float = 0.8
    vehicle: str = "GROUND"  # "GROUND", "HELI", "JET"
    path: List[Tuple[float, float, float]] = field(default_factory=list)
    speed: float = 0.0
    path_s: float = 0.0
    alive: bool = True
    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0
    roam: bool = False
    roam_goal: Optional[Tuple[float, float, float]] = None
    out_of_range_timer: float = 0.0

    def _path_lengths(self) -> Tuple[List[float], float]:
        if len(self.path) < 2:
            return [], 0.0
        segs = []
        total = 0.0
        for i in range(len(self.path) - 1):
            p0, p1 = self.path[i], self.path[i + 1]
            d = math.sqrt((p1[0] - p0[0]) ** 2 + (p1[1] - p0[1]) ** 2 + (p1[2] - p0[2]) ** 2)
            segs.append(d)
            total += d
        return segs, total

    def sample_along_path(self, s_val: float) -> Tuple[float, float, float, float, float, float, bool]:
        segs, total = self._path_lengths()
        if total < 1e-4:
            return self.x, self.y, self.z, 0.0, 0.0, 0.0, True
        # Single Start -> End pass along drawn path; clears automatically at end
        if s_val >= total:
            end = self.path[-1]
            return end[0], end[1], end[2], 0.0, 0.0, 0.0, True
        dist = max(0.0, s_val)
        acc = 0.0
        for i, seg_len in enumerate(segs):
            if acc + seg_len >= dist or i == len(segs) - 1:
                p0, p1 = self.path[i], self.path[i + 1]
                t = clamp((dist - acc) / max(1e-6, seg_len), 0.0, 1.0)
                px = p0[0] + (p1[0] - p0[0]) * t
                py = p0[1] + (p1[1] - p0[1]) * t
                pz = p0[2] + (p1[2] - p0[2]) * t
                inv = self.speed / max(1e-6, seg_len)
                return px, py, pz, (p1[0] - p0[0]) * inv, (p1[1] - p0[1]) * inv, (p1[2] - p0[2]) * inv, False
            acc += seg_len
        return self.x, self.y, self.z, 0.0, 0.0, 0.0, True

    def _pick_roam_goal(self):
        rng = random.Random(self.uid * 997 + int((abs(self.x) * 13 + abs(self.y) * 29) * 10))
        if self.vehicle == "JET":
            gx = rng.uniform(-28.0, 28.0)
            gy = rng.uniform(28.0, 62.0)
            gz = rng.uniform(15.0, 24.0)
        elif self.vehicle == "HELI":
            gx = rng.uniform(-24.0, 24.0)
            gy = rng.uniform(22.0, 56.0)
            gz = rng.uniform(7.5, 14.5)
        elif self.kind == "FRIEND":
            gx = rng.uniform(-18.0, 18.0)
            gy = rng.uniform(16.0, 46.0)
            gz = rng.uniform(1.5, 6.5)
        else:
            gx = rng.uniform(-24.0, 24.0)
            gy = rng.uniform(18.0, 58.0)
            gz = rng.uniform(1.5, 7.0)
        self.roam_goal = (gx, gy, gz)

    def step(self, dt: float):
        if not self.alive:
            return
        if len(self.path) >= 2 and self.speed > 0.01:
            self.path_s += self.speed * dt
            self.x, self.y, self.z, self.vx, self.vy, self.vz, finished = self.sample_along_path(self.path_s)
            if finished:
                # Path run complete -> clear path and remove transient path unit
                self.path.clear()
                self.alive = False
        elif self.roam and self.speed > 0.01:
            if self.roam_goal is None:
                self._pick_roam_goal()
            gx, gy, gz = self.roam_goal
            dx, dy, dz = gx - self.x, gy - self.y, gz - self.z
            d = math.sqrt(dx * dx + dy * dy + dz * dz)
            if d < 2.2:
                self._pick_roam_goal()
                gx, gy, gz = self.roam_goal
                dx, dy, dz = gx - self.x, gy - self.y, gz - self.z
                d = max(1e-4, math.sqrt(dx * dx + dy * dy + dz * dz))
            inv = self.speed / max(1e-4, d)
            self.vx, self.vy, self.vz = dx * inv, dy * inv, dz * inv
            self.x = clamp(self.x + self.vx * dt, FIELD_X_MIN + 4, FIELD_X_MAX - 4)
            self.y = clamp(self.y + self.vy * dt, FIELD_Y_MIN + 6, FIELD_Y_MAX - 14)
            self.z = clamp(self.z + self.vz * dt, 1.0, FIELD_Z_MAX - 2)
        else:
            self.vx = self.vy = self.vz = 0.0

    def predict(self, dt_ahead: float) -> Tuple[float, float, float]:
        if len(self.path) >= 2 and self.speed > 0.01:
            px, py, pz, _, _, _, _ = self.sample_along_path(self.path_s + self.speed * dt_ahead)
            return px, py, pz
        if self.roam and (abs(self.vx) + abs(self.vy) + abs(self.vz)) > 0.01:
            return (
                clamp(self.x + self.vx * dt_ahead, FIELD_X_MIN, FIELD_X_MAX),
                clamp(self.y + self.vy * dt_ahead, FIELD_Y_MIN, FIELD_Y_MAX),
                clamp(self.z + self.vz * dt_ahead, FIELD_Z_MIN, FIELD_Z_MAX),
            )
        return self.x, self.y, self.z


@dataclass
class Projectile:
    px: float
    py: float
    pz: float
    vx: float
    vy: float
    vz: float
    drag_k: float
    wind_x: float = 0.0
    trail: List[Tuple[float, float, float]] = field(default_factory=list)
    alive: bool = True
    age: float = 0.0

    def step(self, dt: float):
        if not self.alive:
            return
        self.trail.append((self.px, self.py, self.pz))
        if len(self.trail) > 36:
            self.trail.pop(0)
        # Sub-step RK4 twice for accuracy
        h = dt * 0.5
        for _ in range(2):
            self.px, self.py, self.pz, self.vx, self.vy, self.vz = rk4_step(
                self.px, self.py, self.pz, self.vx, self.vy, self.vz, h, self.drag_k, self.wind_x
            )
        self.age += dt
        if self.pz <= 0.0 or self.age > 6.5 or math.hypot(self.px, self.py) > 130.0:
            self.pz = max(0.0, self.pz)
            self.alive = False


def _point_to_segment_dist(
    p: Tuple[float, float, float],
    a: Tuple[float, float, float],
    b: Tuple[float, float, float],
) -> float:
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ap = (p[0] - a[0], p[1] - a[1], p[2] - a[2])
    ab2 = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2]
    if ab2 < 1e-8:
        return math.sqrt(ap[0] * ap[0] + ap[1] * ap[1] + ap[2] * ap[2])
    t = clamp((ap[0] * ab[0] + ap[1] * ab[1] + ap[2] * ab[2]) / ab2, 0.0, 1.0)
    cx = a[0] + ab[0] * t - p[0]
    cy = a[1] + ab[1] * t - p[1]
    cz = a[2] + ab[2] * t - p[2]
    return math.sqrt(cx * cx + cy * cy + cz * cz)


def check_friend_corridor(
    friends: List[Unit],
    traj_pts: List[Tuple[float, float, float]],
    safety_radius: float = 1.9,
) -> Optional[Unit]:
    """Return the first FRIEND unit inside the trajectory safety corridor, else None."""
    if len(traj_pts) < 2:
        return None
    for fr in friends:
        if not fr.alive:
            continue
        fp = (fr.x, fr.y, fr.z)
        for i in range(len(traj_pts) - 1):
            if _point_to_segment_dist(fp, traj_pts[i], traj_pts[i + 1]) <= safety_radius:
                return fr
    return None


@dataclass
class FireControlSolution:
    target: Optional[Unit]
    servo_x: float
    servo_y: float
    az_deg: float
    el_deg: float
    los_az_deg: float
    los_el_deg: float
    slant_range: float
    flight_time: float
    in_range: bool
    fire_allowed: bool
    friend_blocked: bool
    state: int
    pred_pos: Tuple[float, float, float]
    laser_pts: List[Tuple[float, float, float]]
    arc_pts: List[Tuple[float, float, float, float]]


def compute_bore_laser_ray(
    az_deg: float, el_deg: float, ray_len: float = 85.0
) -> List[Tuple[float, float, float]]:
    """Straight optical laser aligned coaxially with turret arm (projectile launch tangent)."""
    dx, dy, dz = dir_from_az_el(az_deg, el_deg)
    # Clip at ground z = 0 if pointing downward
    if dz < -1e-4:
        t_gnd = -TURRET_Z / dz
        if 0.5 < t_gnd < ray_len:
            ray_len = t_gnd
    return [
        (0.0, 0.0, TURRET_Z),
        (dx * ray_len, dy * ray_len, TURRET_Z + dz * ray_len),
    ]


def compute_fire_control(
    target: Optional[Unit],
    v0: float,
    drag_k: float,
    shoot_down_flash: bool = False,
    wind_x: float = 0.0,
) -> FireControlSolution:
    """Solve predictive 3D drag + crosswind ballistic aiming; laser stays aligned with bore tangent."""
    if target is None or not target.alive:
        return FireControlSolution(
            target=None,
            servo_x=CENTRE_X, servo_y=CENTRE_Y,
            az_deg=0.0, el_deg=0.0, los_az_deg=0.0, los_el_deg=0.0,
            slant_range=0.0, flight_time=0.0,
            in_range=True, fire_allowed=False, friend_blocked=False,
            state=ST_SHOOT_DOWN if shoot_down_flash else ST_IDLE,
            pred_pos=(0.0, 25.0, TURRET_Z),
            laser_pts=[], arc_pts=[],
        )

    tx, ty, tz = target.x, target.y, target.z
    slant = math.sqrt(tx * tx + ty * ty + (tz - TURRET_Z) ** 2)
    los_az = math.degrees(math.atan2(tx, max(0.1, ty)))
    los_el = math.degrees(math.atan2(tz - TURRET_Z, math.hypot(tx, ty)))

    t_f = slant / max(10.0, v0)
    pred = (tx, ty, tz)
    ballistic_ok = False
    sol_az, sol_el = los_az, los_el

    for _ in range(4):
        pred = target.predict(t_f)
        px, py, pz = pred
        rh = math.hypot(px, py)
        sol_az = math.degrees(math.atan2(px, max(0.1, py)))
        ok, el_sol, new_tf = solve_ballistic_elevation(rh, pz, v0, drag_k)
        if not ok:
            ballistic_ok = False
            sol_el = los_el
            break
        ballistic_ok = True
        sol_el = el_sol
        if abs(new_tf - t_f) < 0.015:
            t_f = new_tf
            break
        t_f = new_tf

    # Coupled 3D crosswind + elevation lead refinement
    if ballistic_ok and abs(wind_x) > 0.1:
        tgt_az = math.degrees(math.atan2(pred[0], max(0.1, pred[1])))
        rh_t = math.hypot(pred[0], pred[1])
        pz_t = pred[2]
        for _ in range(4):
            tr = simulate_trajectory(sol_az, sol_el, v0, drag_k, dt=0.025, max_t=t_f + 1.2, wind_x=wind_x)
            hit_pt = tr[-1]
            for i in range(len(tr) - 1):
                r0 = math.hypot(tr[i][0], tr[i][1])
                r1 = math.hypot(tr[i + 1][0], tr[i + 1][1])
                if r1 >= rh_t and r1 > r0 + 1e-6:
                    f = (rh_t - r0) / (r1 - r0)
                    hit_pt = (
                        tr[i][0] + f * (tr[i + 1][0] - tr[i][0]),
                        tr[i][1] + f * (tr[i + 1][1] - tr[i][1]),
                        tr[i][2] + f * (tr[i + 1][2] - tr[i][2]),
                        tr[i][3] + f * (tr[i + 1][3] - tr[i][3]),
                    )
                    break
            az_hit = math.degrees(math.atan2(hit_pt[0], max(0.1, hit_pt[1])))
            sol_az -= (az_hit - tgt_az)
            sol_el -= math.degrees(math.atan2(hit_pt[2] - pz_t, max(1.0, rh_t))) * 0.9
            t_f = hit_pt[3]

    sx, sy, in_env = direction_to_servo(sol_az, sol_el)
    true_az, true_el = beam_angles_from_servo(sx, sy)
    in_range = ballistic_ok and in_env

    # Laser points straight along bore tangent (same initial angle as projectile!)
    ray_len = min(92.0, max(slant + 6.0, 25.0))
    laser_pts = compute_bore_laser_ray(true_az, true_el, ray_len=ray_len)

    full_arc = simulate_trajectory(
        true_az, true_el, v0, drag_k, dt=0.025, max_t=min(5.0, max(1.2, t_f + 0.6)), wind_x=wind_x
    )
    if in_range:
        arc_pts = [pt for pt in full_arc if pt[3] <= t_f + 0.03]
        if arc_pts:
            arc_pts.append((pred[0], pred[1], pred[2], t_f))
    else:
        arc_pts = full_arc

    if not in_range:
        st = ST_OUT_RANGE
        fire_ok = False
    else:
        st = ST_SHOOT_DOWN if shoot_down_flash else ST_DETECTED
        fire_ok = True

    return FireControlSolution(
        target=target,
        servo_x=sx, servo_y=sy,
        az_deg=true_az, el_deg=true_el, los_az_deg=los_az, los_el_deg=los_el,
        slant_range=slant, flight_time=t_f if in_range else 0.0,
        in_range=in_range, fire_allowed=fire_ok, friend_blocked=False,
        state=st,
        pred_pos=pred,
        laser_pts=laser_pts, arc_pts=arc_pts,
    )
