/*
  TURRET-01 UNIFIED WOKWI MASTER FIRMWARE (STM32F103C8T6 Blue Pill)
  ==================================================================
  Static-target Digital Twin (works standalone AND synced live with Dashboard):
    - Boots in MANUAL MODE with 1 static enemy.
    - AUTO / MANUAL button (PB8) or Dashboard [M/A] switches Manual <-> Auto.
    - NEXT TGT button (PB9) or Dashboard [N] spawns next static enemy.
    - SHOOT (PB5) / SEL (PB1) / Dashboard [SPACE] pulls Cannon Trigger Servo (PA8).
    - Auto Mode aims servos automatically with air-drag + gravity compensation,
      turns Laser ON, and fires until target is destroyed.
    - Streams complete turret + enemy + bullet + telemetry state via MCU,... (~40 Hz).

  Pinout:
    PA0  -> Tilt Servo Y       (40..140 deg, centre 80)   [Locked]
    PA1  -> Pan Servo X        (50..150 deg, centre 100)  [Locked]
    PA2  -> Laser BC547 Driver (HIGH = Laser ON)          [Locked]
    PA8  -> Cannon Trigger Servo (Rest 20 deg, Pull 75 deg)
    PA3  -> Joystick HORZ      (Analog Pan)
    PA4  -> Joystick VERT      (Analog Tilt)
    PB1  -> Joystick SEL       (Shoot / Fire Trigger, PULLUP)
    PB0  -> Potentiometer V0   (Bullet Speed 35..95 m/s)
    PB5  -> Button             (SHOOT / FIRE, PULLUP)
    PB9  -> Button             (NEXT ENEMY, PULLUP)
    PB8  -> Button             (MODE MANUAL / AUTO, PULLUP)
    PB6/PB7   -> I2C1 (SCL/SDA, 400 kHz) to lcdAim (0x27) & lcdLive (0x26)
    PB10/PB11 -> HC-SR04 Ultrasonic Sensor (TRIG / ECHO)
    PB12 -> LED Yellow (ENEMY DETECTED)
    PB13 -> LED Green  (SHOOT DOWN)
    PB14 -> LED Orange (OUT OF RANGE)
    PB15 -> LED Blue   (MANUAL / ON-TARGET BLINK)
    PC13 -> Onboard LED (Active LOW flash on fire)
*/

#include <Arduino.h>
#include <Servo.h>
#include <Wire.h>
#include <math.h>

// ---------- Pin Definitions ----------
static const int PIN_TILT_SERVO  = PA0;
static const int PIN_PAN_SERVO   = PA1;
static const int PIN_LASER       = PA2;
static const int PIN_TRIG_SERVO  = PA8;

static const int PIN_JOY_X       = PA3; // HORZ
static const int PIN_JOY_Y       = PA4; // VERT
static const int PIN_JOY_SEL     = PB1; // SEL
static const int PIN_POT_V0      = PB0;

static const int PIN_US_TRIG     = PB10;
static const int PIN_US_ECHO     = PB11;

static const int PIN_LED_DET     = PB12;
static const int PIN_LED_SHOOT   = PB13;
static const int PIN_LED_OUT     = PB14;
static const int PIN_LED_MAN     = PB15;
static const int PIN_LED_ONBOARD = PC13;

static const int PIN_BTN_FIRE    = PB5;
static const int PIN_BTN_NEXT    = PB9;
static const int PIN_BTN_MODE    = PB8;

// ---------- Mechanical & Ballistic Constants ----------
static const float CENTRE_X    = 100.0f;
static const float CENTRE_Y    = 80.0f;
static const float X_MIN       = 50.0f,  X_MAX = 150.0f;
static const float Y_MIN       = 40.0f,  Y_MAX = 140.0f;

static const float TRIG_REST_DEG = 20.0f;
static const float TRIG_PULL_DEG = 75.0f;

static const float TURRET_Z    = 0.8f;
static const float GRAVITY     = 9.81f;
static const float MAX_RANGE_M = 72.0f;
static const float HIT_TOL_MAN = 4.5f;
static const float HIT_TOL_AUTO = 2.8f;

enum TurretState {
  ST_IDLE       = 0,
  ST_DETECTED   = 1,
  ST_SHOOT_DOWN = 2,
  ST_OUT_RANGE  = 3
};

// ---------- Servos ----------
Servo servoPan;
Servo servoTilt;
Servo servoTrig;

// ---------- Dual PCF8574 20x4 I2C LCD Driver (0x27 & 0x26) ----------
struct I2cLcd {
  uint8_t addr;
  bool present;
  char prev[4][21];
};

static I2cLcd lcdAim  = { 0x27, false, {{0},{0},{0},{0}} };
static I2cLcd lcdLive = { 0x26, false, {{0},{0},{0},{0}} };

static void lcdWriteByte(uint8_t addr, uint8_t val) {
  Wire.beginTransmission(addr);
  Wire.write(val | 0x08);
  Wire.endTransmission();
}

static void lcdPulseEnable(uint8_t addr, uint8_t val) {
  lcdWriteByte(addr, val | 0x04);
  delayMicroseconds(1);
  lcdWriteByte(addr, val & ~0x04);
  delayMicroseconds(45);
}

static void lcdSendNibble(uint8_t addr, uint8_t nib, uint8_t mode) {
  uint8_t b = (nib & 0xF0) | (mode ? 0x01 : 0x00);
  lcdWriteByte(addr, b);
  lcdPulseEnable(addr, b);
}

static void lcdCmd(uint8_t addr, uint8_t cmd) {
  lcdSendNibble(addr, cmd & 0xF0, 0);
  lcdSendNibble(addr, (cmd << 4) & 0xF0, 0);
}

static void lcdData(uint8_t addr, uint8_t ch) {
  lcdSendNibble(addr, ch & 0xF0, 1);
  lcdSendNibble(addr, (ch << 4) & 0xF0, 1);
}

static void lcdInit(I2cLcd &lcd) {
  Wire.beginTransmission(lcd.addr);
  if (Wire.endTransmission() != 0) {
    lcd.present = false;
    return;
  }
  lcd.present = true;
  delay(45);
  lcdSendNibble(lcd.addr, 0x30, 0); delay(5);
  lcdSendNibble(lcd.addr, 0x30, 0); delayMicroseconds(150);
  lcdSendNibble(lcd.addr, 0x30, 0);
  lcdSendNibble(lcd.addr, 0x20, 0);
  lcdCmd(lcd.addr, 0x28);
  lcdCmd(lcd.addr, 0x0C);
  lcdCmd(lcd.addr, 0x06);
  lcdCmd(lcd.addr, 0x01);
  delay(2);
}

static void lcdSetRow(I2cLcd &lcd, uint8_t row, const char *text) {
  if (!lcd.present || row >= 4) return;
  char line[21];
  int i = 0;
  for (; i < 20 && text[i] != '\0'; ++i) line[i] = text[i];
  for (; i < 20; ++i) line[i] = ' ';
  line[20] = '\0';

  if (strncmp(lcd.prev[row], line, 20) == 0) return;
  memcpy(lcd.prev[row], line, 21);

  static const uint8_t rowOffsets[4] = {0x00, 0x40, 0x14, 0x54};
  lcdCmd(lcd.addr, 0x80 | rowOffsets[row]);
  for (int j = 0; j < 20; ++j) {
    lcdData(lcd.addr, (uint8_t)line[j]);
  }
}

// ---------- Formatting & Parsing ----------
static float clampf(float v, float lo, float hi) {
  return (v < lo) ? lo : ((v > hi) ? hi : v);
}

static void fmtInt(char *out, long val, int width) {
  char tmp[14];
  bool neg = val < 0;
  unsigned long uv = neg ? (unsigned long)(-val) : (unsigned long)val;
  int n = 0;
  if (uv == 0) tmp[n++] = '0';
  else {
    while (uv > 0 && n < 12) {
      tmp[n++] = (char)('0' + (uv % 10UL));
      uv /= 10UL;
    }
  }
  if (neg) tmp[n++] = '-';
  int k = 0;
  int pad = width - n;
  while (pad-- > 0) out[k++] = ' ';
  while (n > 0) out[k++] = tmp[--n];
  out[k] = '\0';
}

static void fmt1(char *out, float v, int width) {
  bool neg = v < 0.0f;
  float av = fabsf(v);
  long tenths = (long)(av * 10.0f + 0.5f);
  long ip = tenths / 10L;
  long fp = tenths % 10L;
  char tmp[16];
  int n = 0;
  if (neg) tmp[n++] = '-';
  char digits[12];
  int d = 0;
  if (ip == 0) digits[d++] = '0';
  else {
    while (ip > 0 && d < 10) {
      digits[d++] = (char)('0' + (ip % 10L));
      ip /= 10L;
    }
  }
  while (d > 0) tmp[n++] = digits[--d];
  tmp[n++] = '.';
  tmp[n++] = (char)('0' + fp);
  tmp[n] = '\0';
  int pad = width - n;
  int k = 0;
  while (pad-- > 0) out[k++] = ' ';
  for (int i = 0; i < n; ++i) out[k++] = tmp[i];
  out[k] = '\0';
}

static void fmt3(char *out, float v) {
  long thou = (long)(fabsf(v) * 1000.0f + 0.5f);
  long ip = thou / 1000L;
  long fp = thou % 1000L;
  out[0] = (char)('0' + (ip % 10L));
  out[1] = '.';
  out[2] = (char)('0' + ((fp / 100L) % 10L));
  out[3] = (char)('0' + ((fp / 10L) % 10L));
  out[4] = (char)('0' + (fp % 10L));
  out[5] = '\0';
}

static float parseFloatNext(char *&p) {
  while (*p == ' ' || *p == ',' || *p == '\t') p++;
  bool neg = false;
  if (*p == '-') { neg = true; p++; }
  else if (*p == '+') { p++; }
  float val = 0.0f;
  while (*p >= '0' && *p <= '9') {
    val = val * 10.0f + (float)(*p - '0');
    p++;
  }
  if (*p == '.') {
    p++;
    float frac = 0.1f;
    while (*p >= '0' && *p <= '9') {
      val += (float)(*p - '0') * frac;
      frac *= 0.1f;
      p++;
    }
  }
  return neg ? -val : val;
}

static void serPrint1(float v) {
  char b[12];
  fmt1(b, v, 0);
  Serial.print(b);
}

static void appendStr(char *dst, int &k, const char *s) {
  while (*s && k < 20) dst[k++] = *s++;
}

// ---------- State Variables ----------
struct StaticPreset {
  float x, y, z, kd, wind;
};

static const StaticPreset STATIC_POOL[] = {
  { -12.0f, 36.0f, 0.8f, 0.012f, +12.0f },
  { +14.0f, 44.0f, 0.8f, 0.015f, -14.0f },
  {  -6.0f, 32.0f, 0.8f, 0.010f,  +9.5f },
  { +16.0f, 50.0f, 0.8f, 0.018f, -11.0f },
  {  +2.0f, 40.0f, 0.8f, 0.014f, +13.5f },
  { -15.0f, 46.0f, 0.8f, 0.011f, -10.0f }
};
static const int STATIC_LEN = sizeof(STATIC_POOL) / sizeof(STATIC_POOL[0]);

static int   enemyNum       = 1;
static int   staticIdx      = 0;
static bool  enemyAlive     = true;

static float enemyX         = -12.0f;
static float enemyY         = 36.0f;
static float enemyZ         = 0.8f;

static float bulletV0       = 58.0f;
static float dragK          = 0.012f;
static float windX          = +12.0f;
static bool  usePotV0       = true;
static float lastPotV0      = 58.0f;

static float usDistCm       = 144.0f;
static float prevSliderCm   = -1.0f;
static float usRangeM       = 36.0f;

static float calcPan        = CENTRE_X;
static float calcTilt       = CENTRE_Y;
static float lastFlightSec  = 0.7f;
static bool  enemyInRange   = true;

static float targetPan      = CENTRE_X;
static float targetTilt     = CENTRE_Y;
static float smoothPan      = CENTRE_X;
static float smoothTilt     = CENTRE_Y;

static bool  manualMode     = true; // Always boot in MANUAL mode
static bool  laserActive    = true;
static int   turretState    = ST_DETECTED;
static uint32_t hits        = 0;
static uint32_t shotCount   = 0;

// Auto-calibrated joystick state
static float joyCenterX     = 2048.0f;
static float joyCenterY     = 2048.0f;
static float adcMaxVal      = 4095.0f;
static unsigned long joyHoldXMs = 0;
static unsigned long joyHoldYMs = 0;

// Timers
static bool          trigPulling      = false;
static unsigned long trigUntilMs      = 0;
static unsigned long inFlightHitAtMs  = 0;
static unsigned long shootDownUntilMs = 0;
static unsigned long respawnAtMs      = 0;
static unsigned long autoNextFireMs   = 0;

static unsigned long lastJoyMs        = 0;
static unsigned long lastDriveMs      = 0;
static unsigned long lastUsMs         = 0;
static unsigned long lastLcdMs        = 0;
static unsigned long lastTxMs         = 0;
static uint32_t      txSeq            = 0;

static bool prevBtnFire = HIGH;
static bool prevBtnNext = HIGH;
static bool prevBtnMode = HIGH;
static bool prevJoySel  = HIGH;

static char    rxBuf[96];
static uint8_t rxLen = 0;

// ---------- Kinematics & Ballistics ----------
static uint16_t degToUs(float a) {
  a = clampf(a, 0.0f, 180.0f);
  int lo = (int)a;
  if (lo > 179) lo = 179;
  float frac = a - (float)lo;
  uint32_t u0 = 544UL + ((uint32_t)lo * 1856UL) / 180UL;
  uint32_t u1 = 544UL + ((uint32_t)(lo + 1) * 1856UL) / 180UL;
  return (uint16_t)(u0 + frac * (float)(u1 - u0) + 0.5f);
}

static float approachDeg(float cur, float tgt) {
  float d = tgt - cur;
  if (fabsf(d) < 0.03f) return tgt;
  float gain = manualMode ? 0.42f : 0.72f;
  float minStep = manualMode ? 0.06f : 0.25f;
  float step = d * gain;
  if (step > 0.0f && step < minStep) step = minStep;
  if (step < 0.0f && step > -minStep) step = -minStep;
  if (fabsf(step) >= fabsf(d)) return tgt;
  return cur + step;
}

static void directionToServo(float azDeg, float elDeg, float &sx, float &sy, bool &inEnv) {
  float er = elDeg * DEG_TO_RAD;
  float ar = azDeg * DEG_TO_RAD;
  float ce = cosf(er), se = sinf(er);
  float ca = cosf(ar), sa = sinf(ar);

  float sPan = ce * sa;
  float cPan = sqrtf(fmaxf(0.0f, ce * ce * ca * ca + se * se));
  float pan  = atan2f(sPan, cPan) * RAD_TO_DEG;
  float tilt = atan2f(se, ce * ca) * RAD_TO_DEG;

  sx = CENTRE_X + pan;
  sy = CENTRE_Y - tilt;
  inEnv = (sx >= X_MIN - 0.5f && sx <= X_MAX + 0.5f &&
           sy >= Y_MIN - 0.5f && sy <= Y_MAX + 0.5f);
  sx = clampf(sx, X_MIN, X_MAX);
  sy = clampf(sy, Y_MIN, Y_MAX);
}

static float evalHeightAtRange(float horzR, float v0, float elDeg, float &tOut) {
  float er = elDeg * DEG_TO_RAD;
  float vr = v0 * cosf(er);
  float vz = v0 * sinf(er);
  if (vr < 1.0f) { tOut = 0.0f; return -999.0f; }

  float r = 0.0f, z = TURRET_Z, t = 0.0f;
  const float dt = 0.06f;
  for (int i = 0; i < 60; ++i) {
    float spd = sqrtf(vr * vr + vz * vz);
    float fd = dragK * spd;
    float vrNext = vr - fd * vr * dt;
    float vzNext = vz + (-GRAVITY - fd * vz) * dt;
    float rNext = r + 0.5f * (vr + vrNext) * dt;
    float zNext = z + 0.5f * (vz + vzNext) * dt;
    if (rNext >= horzR) {
      float f = (horzR - r) / fmaxf(1e-4f, rNext - r);
      tOut = t + f * dt;
      return z + f * (zNext - z);
    }
    r = rNext; z = zNext; vr = vrNext; vz = vzNext; t += dt;
    if (z < -2.0f || vr < 0.8f) break;
  }
  tOut = t;
  return -999.0f;
}

static float evalAzDriftAtRange(float azDeg, float elDeg, float horzR, float v0, float &zOut, float &tOut) {
  float ca = cosf(azDeg * DEG_TO_RAD), sa = sinf(azDeg * DEG_TO_RAD);
  float ce = cosf(elDeg * DEG_TO_RAD), se = sinf(elDeg * DEG_TO_RAD);
  float vx = v0 * ce * sa;
  float vy = v0 * ce * ca;
  float vz = v0 * se;
  float px = 0.0f, py = 0.0f, pz = TURRET_Z;
  const float dt = 0.06f;
  for (int i = 0; i < 60; ++i) {
    float rvx = vx - windX;
    float spd = sqrtf(rvx * rvx + vy * vy + vz * vz);
    float fd = dragK * spd;
    float ax = -fd * rvx;
    float ay = -fd * vy;
    float az = -GRAVITY - fd * vz;
    vx += ax * dt; vy += ay * dt; vz += az * dt;
    float nx = px + vx * dt;
    float ny = py + vy * dt;
    float nz = pz + vz * dt;
    if (hypotf(nx, ny) >= horzR) {
      float r0 = hypotf(px, py);
      float r1 = hypotf(nx, ny);
      float f = (horzR - r0) / fmaxf(1e-4f, r1 - r0);
      px = px + f * (nx - px);
      py = py + f * (ny - py);
      zOut = pz + f * (nz - pz);
      tOut = (i + f) * dt;
      return atan2f(px, fmaxf(0.1f, py)) * RAD_TO_DEG;
    }
    px = nx; py = ny; pz = nz;
  }
  zOut = pz;
  tOut = 3.6f;
  return atan2f(px, fmaxf(0.1f, py)) * RAD_TO_DEG;
}

static void solveBallistics() {
  float horzR = hypotf(enemyX, enemyY);
  float tgtAz = atan2f(enemyX, enemyY) * RAD_TO_DEG;

  if (horzR < 3.0f || horzR > MAX_RANGE_M || fabsf(tgtAz) > 48.0f) {
    enemyInRange = false;
    float el = atan2f(enemyZ - TURRET_Z, fmaxf(1.0f, horzR)) * RAD_TO_DEG;
    bool dummy = false;
    directionToServo(tgtAz, el, calcPan, calcTilt, dummy);
    lastFlightSec = horzR / fmaxf(10.0f, bulletV0);
    return;
  }

  float lo = -30.0f, hi = 42.0f;
  float bestEl = 0.0f, bestErr = 999.0f, bestT = 0.5f;
  for (int iter = 0; iter < 10; ++iter) {
    float mid = 0.5f * (lo + hi);
    float tHit = 0.0f;
    float zHit = evalHeightAtRange(horzR, bulletV0, mid, tHit);
    float err = zHit - enemyZ;
    if (fabsf(err) < bestErr) {
      bestErr = fabsf(err);
      bestEl = mid;
      bestT = tHit;
    }
    if (zHit < enemyZ) lo = mid;
    else hi = mid;
  }

  // Compensate coupled 3D crosswind drift (azimuth + vertical drop)
  float solAz = tgtAz;
  if (fabsf(windX) > 0.1f) {
    for (int pass = 0; pass < 3; ++pass) {
      float z3d = enemyZ, t3d = bestT;
      float hitAz = evalAzDriftAtRange(solAz, bestEl, horzR, bulletV0, z3d, t3d);
      solAz -= (hitAz - tgtAz);
      bestEl -= atan2f(z3d - enemyZ, fmaxf(1.0f, horzR)) * RAD_TO_DEG * 0.85f;
      bestErr = fabsf(z3d - enemyZ);
      bestT = t3d;
    }
  }

  bool inEnv = false;
  directionToServo(solAz, bestEl, calcPan, calcTilt, inEnv);
  lastFlightSec = bestT;
  enemyInRange = inEnv && (bestErr < 1.5f);
}

static void setLaser(bool on) {
  laserActive = on;
}

static void updateLaserBlink(unsigned long now) {
  if (!laserActive) {
    digitalWrite(PIN_LASER, LOW);
    return;
  }
  if (now < shootDownUntilMs) {
    // Rapid shoot-down blink
    digitalWrite(PIN_LASER, ((now / 140UL) % 2UL) == 0 ? HIGH : LOW);
  } else if (trigPulling) {
    digitalWrite(PIN_LASER, HIGH);
  } else {
    // Normal laser pulse blink while armed/aiming (460 ms ON / 240 ms OFF)
    digitalWrite(PIN_LASER, ((now % 700UL) < 460UL) ? HIGH : LOW);
  }
}

static void spawnNextEnemy() {
  inFlightHitAtMs = 0;
  respawnAtMs = 0;
  shootDownUntilMs = 0;
  staticIdx = (staticIdx + 1) % STATIC_LEN;
  enemyX = STATIC_POOL[staticIdx].x;
  enemyY = STATIC_POOL[staticIdx].y;
  enemyZ = STATIC_POOL[staticIdx].z;
  dragK  = STATIC_POOL[staticIdx].kd;
  windX  = STATIC_POOL[staticIdx].wind;
  enemyAlive = true;
  solveBallistics();
}

static bool isAligned() {
  if (!enemyAlive || !enemyInRange) return false;
  float tol = manualMode ? HIT_TOL_MAN : HIT_TOL_AUTO;
  return fabsf(smoothPan - calcPan) <= tol && fabsf(smoothTilt - calcTilt) <= tol;
}

static void triggerHitExplosion() {
  hits++;
  enemyAlive = false;
  inFlightHitAtMs = 0;
  shootDownUntilMs = millis() + 1400UL;
  respawnAtMs = millis() + 1500UL;
  enemyNum++;
  turretState = ST_SHOOT_DOWN;
}

static void pullCannonTrigger() {
  if (trigPulling) return;
  unsigned long now = millis();
  trigPulling = true;
  trigUntilMs = now + (manualMode ? 280UL : 140UL);
  servoTrig.writeMicroseconds(degToUs(TRIG_PULL_DEG));
  digitalWrite(PIN_LED_ONBOARD, LOW);
  shotCount++;

  if (isAligned() && inFlightHitAtMs == 0) {
    unsigned long flightMs = (unsigned long)clampf(lastFlightSec * 1000.0f, 220.0f, 1200.0f);
    inFlightHitAtMs = now + flightMs;
  }
}

static void measureUltrasonic() {
  digitalWrite(PIN_US_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_US_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_US_TRIG, LOW);

  unsigned long dur = pulseIn(PIN_US_ECHO, HIGH, 10000UL);
  if (dur > 0UL) {
    usDistCm = (float)dur * 0.01715f;
    usRangeM = clampf(usDistCm * 0.25f, 2.0f, 100.0f);
    if (prevSliderCm < 0.0f) {
      prevSliderCm = usDistCm;
    } else if (enemyAlive && fabsf(usDistCm - prevSliderCm) >= 4.0f) {
      prevSliderCm = usDistCm;
      enemyY = clampf(usRangeM, 3.0f, 92.0f);
      solveBallistics();
    }
  }
}

// ---------- Dual Clean 20x4 LCD Updates ----------
static void updateLcds() {
  char r[21], b1[12], b2[12], b3[12];
  int k;

  // --- LCD 1 (0x27): ENEMY + TARGET SERVO GUIDE ---
  if (!enemyAlive) {
    lcdSetRow(lcdAim, 0, "** SHOOT DOWN! **   ");
    k = 0; appendStr(r, k, "TARGET DESTROYED #"); fmtInt(b1, (long)(enemyNum - 1), 0); appendStr(r, k, b1);
    while (k < 20) r[k++] = ' '; r[20] = '\0';
    lcdSetRow(lcdAim, 1, r);

    k = 0; appendStr(r, k, "TOTAL HITS: "); fmtInt(b1, (long)hits, 0); appendStr(r, k, b1);
    while (k < 20) r[k++] = ' '; r[20] = '\0';
    lcdSetRow(lcdAim, 2, r);
    lcdSetRow(lcdAim, 3, "NEXT ENEMY COMING...");
  } else {
    fmtInt(b1, (long)roundf(enemyX), 3);
    fmtInt(b2, (long)roundf(enemyY), 2);
    fmtInt(b3, (long)roundf(enemyZ), 2);
    k = 0;
    appendStr(r, k, "TGT#"); fmtInt(r + k, (long)enemyNum, 0); k = (int)strlen(r);
    if (k < 6) r[k++] = ' ';
    appendStr(r, k, "X"); appendStr(r, k, b1);
    appendStr(r, k, "Y"); appendStr(r, k, b2);
    appendStr(r, k, "Z"); appendStr(r, k, b3);
    while (k < 20) r[k++] = ' '; r[20] = '\0';
    lcdSetRow(lcdAim, 0, r);

    fmtInt(b1, (long)roundf(bulletV0), 2);
    fmtInt(b2, (long)roundf(windX), 3);
    fmt1(b3, usRangeM, 4);
    k = 0;
    appendStr(r, k, "v:"); appendStr(r, k, b1);
    appendStr(r, k, " W:"); if (windX >= 0) r[k++] = '+'; fmtInt(r + k, (long)roundf(windX), 0); k = (int)strlen(r);
    while (k < 12) r[k++] = ' ';
    appendStr(r, k, "US:"); appendStr(r, k, b3);
    while (k < 20) r[k++] = ' '; r[20] = '\0';
    lcdSetRow(lcdAim, 1, r);

    if (!enemyInRange) {
      lcdSetRow(lcdAim, 2, "OUT OF RANGE (>72m) ");
      lcdSetRow(lcdAim, 3, "SLIDE US / HIT NEXT ");
    } else {
      fmtInt(b1, (long)roundf(calcPan), 3);
      fmtInt(b2, (long)roundf(calcTilt), 3);
      k = 0;
      appendStr(r, k, "SET PAN:"); appendStr(r, k, b1);
      appendStr(r, k, " TLT:"); appendStr(r, k, b2);
      while (k < 20) r[k++] = ' '; r[20] = '\0';
      lcdSetRow(lcdAim, 2, r);

      if (!manualMode) {
        lcdSetRow(lcdAim, 3, isAligned() ? ">> AUTO FIRING! <<  " : ">> AUTO TRACKING << ");
      } else if (isAligned()) {
        lcdSetRow(lcdAim, 3, ">> LOCKED! SHOOT! <<");
      } else {
        float dPan = calcPan - smoothPan;
        float dTilt = calcTilt - smoothTilt;
        k = 0;
        appendStr(r, k, "MV: ");
        if (fabsf(dPan) <= HIT_TOL_MAN) appendStr(r, k, "P:OK ");
        else appendStr(r, k, dPan > 0.0f ? "P->R " : "P<-L ");
        if (fabsf(dTilt) <= HIT_TOL_MAN) appendStr(r, k, "T:OK    ");
        else appendStr(r, k, dTilt < 0.0f ? "T:UP^   " : "T:DNv   ");
        while (k < 20) r[k++] = ' '; r[20] = '\0';
        lcdSetRow(lcdAim, 3, r);
      }
    }
  }

  // --- LCD 2 (0x26): LIVE SERVO POSITION READOUT ---
  k = 0;
  appendStr(r, k, manualMode ? "MANUAL MODE " : "AUTO MODE   ");
  appendStr(r, k, "LSR:");
  appendStr(r, k, laserActive ? "ON " : "OFF");
  while (k < 20) r[k++] = ' '; r[20] = '\0';
  lcdSetRow(lcdLive, 0, r);

  fmt1(b1, smoothPan, 5);
  k = 0; appendStr(r, k, "LIVE PAN : "); appendStr(r, k, b1); appendStr(r, k, " deg");
  while (k < 20) r[k++] = ' '; r[20] = '\0';
  lcdSetRow(lcdLive, 1, r);

  fmt1(b2, smoothTilt, 5);
  k = 0; appendStr(r, k, "LIVE TILT: "); appendStr(r, k, b2); appendStr(r, k, " deg");
  while (k < 20) r[k++] = ' '; r[20] = '\0';
  lcdSetRow(lcdLive, 2, r);

  fmtInt(b1, (long)hits, 0);
  k = 0;
  appendStr(r, k, "TRIG:");
  appendStr(r, k, trigPulling ? "FIRE " : "RDY  ");
  appendStr(r, k, "HITS:");
  appendStr(r, k, b1);
  while (k < 20) r[k++] = ' '; r[20] = '\0';
  lcdSetRow(lcdLive, 3, r);
}

static void updateLeds(unsigned long now) {
  bool locked = isAligned();
  bool fastBlink = ((now / 150UL) % 2UL) == 0;
  digitalWrite(PIN_LED_DET,   (turretState == ST_DETECTED) ? HIGH : LOW);
  digitalWrite(PIN_LED_SHOOT, (turretState == ST_SHOOT_DOWN) ? HIGH : LOW);
  digitalWrite(PIN_LED_OUT,   (turretState == ST_OUT_RANGE) ? HIGH : LOW);
  digitalWrite(PIN_LED_MAN,   manualMode ? (locked ? (fastBlink ? HIGH : LOW) : HIGH) : LOW);
}

// ---------- Serial Command Interface ----------
static void handleSerialLine(char *cmd) {
  while (*cmd == ' ' || *cmd == '\t') cmd++;
  int len = (int)strlen(cmd);
  while (len > 0 && (cmd[len - 1] == ' ' || cmd[len - 1] == '\t')) cmd[--len] = '\0';
  if (len == 0) return;

  if (strcasecmp(cmd, "M") == 0) {
    manualMode = true;
    joyHoldXMs = joyHoldYMs = 0;
  } else if (strcasecmp(cmd, "A") == 0) {
    manualMode = false;
  } else if (strcasecmp(cmd, "N") == 0) {
    enemyNum++;
    spawnNextEnemy();
  } else if (strcasecmp(cmd, "F") == 0 || strcasecmp(cmd, "FIRE") == 0) {
    pullCannonTrigger();
  } else if (strcasecmp(cmd, "C") == 0) {
    manualMode = true;
    targetPan = CENTRE_X;
    targetTilt = CENTRE_Y;
  } else if ((cmd[0] == 'V' || cmd[0] == 'v') && cmd[1] == ' ') {
    char *arg = cmd + 2;
    while (*arg == ' ') arg++;
    if (arg[0] == 'P' || arg[0] == 'p') {
      usePotV0 = true;
    } else {
      usePotV0 = false;
      char *p = arg;
      bulletV0 = clampf(parseFloatNext(p), 25.0f, 120.0f);
      if (enemyAlive) solveBallistics();
    }
  } else if ((cmd[0] == 'K' || cmd[0] == 'k') && cmd[1] == ' ') {
    char *p = cmd + 2;
    dragK = clampf(parseFloatNext(p), 0.0f, 0.05f);
    if (enemyAlive) solveBallistics();
  } else if ((cmd[0] == 'E' || cmd[0] == 'e') && (cmd[1] == ' ' || cmd[1] == ',')) {
    char *p = cmd + 2;
    enemyX = clampf(parseFloatNext(p), -35.0f, 35.0f);
    enemyY = clampf(parseFloatNext(p), 3.0f, 95.0f);
    enemyZ = clampf(parseFloatNext(p), 0.0f, 30.0f);
    enemyAlive = true;
    inFlightHitAtMs = 0;
    respawnAtMs = 0;
    solveBallistics();
  }
}

static void pollSerial() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n') {
      rxBuf[rxLen] = '\0';
      handleSerialLine(rxBuf);
      rxLen = 0;
    } else if (c != '\r') {
      if (rxLen < sizeof(rxBuf) - 1) rxBuf[rxLen++] = c;
    }
  }
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_LASER, OUTPUT);
  digitalWrite(PIN_LASER, HIGH);

  pinMode(PIN_LED_DET, OUTPUT);
  pinMode(PIN_LED_SHOOT, OUTPUT);
  pinMode(PIN_LED_OUT, OUTPUT);
  pinMode(PIN_LED_MAN, OUTPUT);
  pinMode(PIN_LED_ONBOARD, OUTPUT);
  digitalWrite(PIN_LED_ONBOARD, HIGH);

  pinMode(PIN_US_TRIG, OUTPUT);
  digitalWrite(PIN_US_TRIG, LOW);
  pinMode(PIN_US_ECHO, INPUT);

  pinMode(PIN_JOY_SEL, INPUT_PULLUP);
  pinMode(PIN_BTN_FIRE, INPUT_PULLUP);
  pinMode(PIN_BTN_NEXT, INPUT_PULLUP);
  pinMode(PIN_BTN_MODE, INPUT_PULLUP);

  analogReadResolution(12);
  delay(20);
  int jx0 = analogRead(PIN_JOY_X);
  int jy0 = analogRead(PIN_JOY_Y);
  adcMaxVal = (jx0 > 1300 || jy0 > 1300) ? 4095.0f : 1023.0f;
  joyCenterX = (float)jx0;
  joyCenterY = (float)jy0;

  servoPan.attach(PIN_PAN_SERVO);
  servoTilt.attach(PIN_TILT_SERVO);
  servoTrig.attach(PIN_TRIG_SERVO);
  servoPan.writeMicroseconds(degToUs(CENTRE_X));
  servoTilt.writeMicroseconds(degToUs(CENTRE_Y));
  servoTrig.writeMicroseconds(degToUs(TRIG_REST_DEG));

  Wire.setSDA(PB7);
  Wire.setSCL(PB6);
  Wire.begin();
  Wire.setClock(400000UL);
  lcdInit(lcdAim);
  lcdInit(lcdLive);

  staticIdx = -1;
  spawnNextEnemy();
  measureUltrasonic();
  updateLcds();
}

void loop() {
  pollSerial();
  unsigned long now = millis();

  // Resolve bullet flight arrival hit
  if (enemyAlive && inFlightHitAtMs > 0 && now >= inFlightHitAtMs) {
    triggerHitExplosion();
  }

  // Spawn next static enemy 1.5s after Shoot-Down
  if (!enemyAlive && respawnAtMs > 0 && now >= respawnAtMs) {
    spawnNextEnemy();
  }

  // Potentiometer bullet speed (Manual mode only)
  if (manualMode) {
    float rawPot = (float)analogRead(PIN_POT_V0);
    float potV = 35.0f + clampf(rawPot / adcMaxVal, 0.0f, 1.0f) * 60.0f;
    if (fabsf(potV - lastPotV0) > 1.8f) {
      lastPotV0 = potV;
      usePotV0 = true;
    }
    if (usePotV0 && fabsf(potV - bulletV0) > 1.0f) {
      bulletV0 = potV;
      if (enemyAlive) solveBallistics();
    }
  }

  // Ultrasonic showcase every 400ms
  if (now - lastUsMs >= 400UL) {
    lastUsMs = now;
    measureUltrasonic();
    pollSerial();
  }

  // Hardware buttons
  bool joySel  = digitalRead(PIN_JOY_SEL);
  bool btnFire = digitalRead(PIN_BTN_FIRE);
  bool btnNext = digitalRead(PIN_BTN_NEXT);
  bool btnMode = digitalRead(PIN_BTN_MODE);

  if (manualMode) {
    if ((btnFire == LOW && prevBtnFire == HIGH) || (joySel == LOW && prevJoySel == HIGH)) {
      pullCannonTrigger();
    }
    if (btnNext == LOW && prevBtnNext == HIGH) {
      enemyNum++;
      spawnNextEnemy();
    }
  }
  if (btnMode == LOW && prevBtnMode == HIGH) {
    manualMode = !manualMode;
    joyHoldXMs = joyHoldYMs = 0;
  }

  prevBtnFire = btnFire;
  prevBtnNext = btnNext;
  prevBtnMode = btnMode;
  prevJoySel  = joySel;

  if (trigPulling && now >= trigUntilMs) {
    trigPulling = false;
    servoTrig.writeMicroseconds(degToUs(TRIG_REST_DEG));
    digitalWrite(PIN_LED_ONBOARD, HIGH);
  }

  // Servos & Fire Control
  int rawJoyX = analogRead(PIN_JOY_X);
  int rawJoyY = analogRead(PIN_JOY_Y);

  if (manualMode) {
    if (now - lastJoyMs >= 15UL) {
      lastJoyMs = now;
      float halfSpan = adcMaxVal * 0.5f;
      float rightDef = clampf((joyCenterX - (float)rawJoyX) / halfSpan, -1.0f, 1.0f);
      float upDef    = clampf(((float)rawJoyY - joyCenterY) / halfSpan, -1.0f, 1.0f);

      if (fabsf(rightDef) > 0.12f) {
        joyHoldXMs += 15UL;
        float mag = (fabsf(rightDef) - 0.12f) / 0.88f;
        float curve = mag * (0.28f + 0.72f * mag);
        float ramp = 0.25f + 0.75f * clampf((float)joyHoldXMs / 520.0f, 0.0f, 1.0f);
        targetPan = clampf(targetPan + (rightDef > 0.0f ? 1.0f : -1.0f) * (0.85f * curve * ramp), X_MIN, X_MAX);
      } else {
        joyHoldXMs = 0;
      }

      if (fabsf(upDef) > 0.12f) {
        joyHoldYMs += 15UL;
        float mag = (fabsf(upDef) - 0.12f) / 0.88f;
        float curve = mag * (0.28f + 0.72f * mag);
        float ramp = 0.25f + 0.75f * clampf((float)joyHoldYMs / 520.0f, 0.0f, 1.0f);
        targetTilt = clampf(targetTilt - (upDef > 0.0f ? 1.0f : -1.0f) * (0.85f * curve * ramp), Y_MIN, Y_MAX);
      } else {
        joyHoldYMs = 0;
      }
    }
    setLaser(true);
    turretState = (now < shootDownUntilMs) ? ST_SHOOT_DOWN : (enemyAlive ? (enemyInRange ? ST_DETECTED : ST_OUT_RANGE) : ST_IDLE);
  } else {
    // AUTO MODE: completely hands-off in Wokwi, auto-aims & shoots static enemies sequentially
    if (enemyAlive && enemyInRange) {
      targetPan  = calcPan;
      targetTilt = calcTilt;
      setLaser(true);
      if (isAligned() && !trigPulling && now >= autoNextFireMs) {
        pullCannonTrigger();
        autoNextFireMs = now + 320UL;
      }
      turretState = (now < shootDownUntilMs) ? ST_SHOOT_DOWN : ST_DETECTED;
    } else {
      setLaser(false);
      turretState = (now < shootDownUntilMs) ? ST_SHOOT_DOWN : (enemyAlive ? ST_OUT_RANGE : ST_IDLE);
    }
  }

  if (now - lastDriveMs >= 5UL) {
    lastDriveMs = now;
    smoothPan  = approachDeg(smoothPan, targetPan);
    smoothTilt = approachDeg(smoothTilt, targetTilt);
    servoPan.writeMicroseconds(degToUs(smoothPan));
    servoTilt.writeMicroseconds(degToUs(smoothTilt));
  }

  updateLaserBlink(now);
  updateLeds(now);

  if (now - lastLcdMs >= 160UL) {
    lastLcdMs = now;
    updateLcds();
  }

  // Stream telemetry (~40 Hz)
  if (now - lastTxMs >= 25UL) {
    lastTxMs = now;
    char kdStr[10];
    fmt3(kdStr, dragK);
    Serial.print("MCU,");
    serPrint1(smoothPan);  Serial.print(',');
    serPrint1(smoothTilt); Serial.print(',');
    Serial.print(laserActive ? 1 : 0); Serial.print(',');
    Serial.print(manualMode ? 1 : 0);  Serial.print(',');
    Serial.print(turretState);         Serial.print(',');
    Serial.print(shotCount);           Serial.print(',');
    Serial.print(enemyNum);            Serial.print(',');
    Serial.print(enemyAlive ? 1 : 0);  Serial.print(",0,");
    serPrint1(enemyX);     Serial.print(',');
    serPrint1(enemyY);     Serial.print(',');
    serPrint1(enemyZ);     Serial.print(",0,0,0,");
    serPrint1(bulletV0);   Serial.print(',');
    serPrint1(usRangeM);   Serial.print(',');
    Serial.print(hits);    Serial.print(',');
    Serial.print(kdStr);   Serial.print(",0,");
    serPrint1(windX);      Serial.print(',');
    Serial.println(++txSeq);
  }
}
