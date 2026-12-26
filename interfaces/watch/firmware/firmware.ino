// MysteryChain watch firmware: an 80x80 scene scaled 3x and pushed to the 240x240 screen in strips over SPI DMA.
// The scene is picked by the #include below; shake the board and the character plays.
// BLE (Nordic UART, name "MysteryChain"): text from the phone shows in a speech bubble, the motor buzzes twice,
// the character cheers. Messages starting with '#' are commands, see receive(). Button and shake events go to the
// phone as "button N" / "shake N".
// Button tap: the character cheers; once the phone has sent the time, the clock shows in the bubble (pets: with the
// weather icon once the phone has sent the forecast).
// Button held 3 s: off. Hold ~1 s to turn on again; plugging in USB also turns it on. Held 3 s from off: pairing mode.
// One owner phone (pairing.h): any other is turned away, until pairing mode and two taps on the button accept a new one.
// pets.h holds the five pets, the cat, Pavi, Nausicaa, Gandalf and Sauron; the phone picks the look (#set scene). The pets (SCENE_PET): stats saved in flash, double tap = feed, hold 1-3 s = the look's game,
// double tap on the case = petting, IMU step counter, settings from the app, sky follows the clock, and a music
// screen while the phone plays music (the character travels, the title scrolls over the sky; tap = play/pause, double tap =
// next track).
// No button for IDLE_OFF_MS (pets: 30 s / 1 / 5 min from the app): the screen goes dark (display cut by Q2); the button
// wakes it (pets: button, shake and/or lift, picked in the app; motion never keeps it lit: a keychain moves all day).
// Motion is tied to real time: speed stays the same if fps drops. Serial monitor prints fps once a second.
#include <Adafruit_TinyUSB.h>  // for Serial
#include <Adafruit_GC9A01A.h>
#include <LSM6DS3.h>
#include <bluefruit.h>
#include <Adafruit_LittleFS.h>
#include <InternalFileSystem.h>
#include "battery.h"
#include "pairing.h"
#include "pets.h"  // the scene: pets.h (all five, picked from the phone), cat.h, pavi.h or nausicaa.h alone

const uint8_t TFT_CS = D1, TFT_DC = D2, TFT_RST = D3, MOTOR = D6, BTN = D0, DISP_PWR = D7;
const uint32_t ON_HOLD_MS = 1000, OFF_HOLD_MS = 3000;  // power button, see powerOff()
const uint32_t PAIR_HOLD_MS = 3000;        // the power-on hold goes on this long: pairing mode
const uint32_t SPI_HZ = 32000000;          // if the image glitches: 16000000 (~17 fps)
const int SC = 240 / scene::N, BAND = 8;   // 3x scale; strip of 8 logical rows = 11.5 KB (any view size is stretched to 240)

const float SHAKE_G = 0.5;           // shake when |a| deviates from 1 g by this much (pet scene: set from the app)
const uint32_t SHAKE_GAP_MS = 400;   // don't count one shake several times
const uint32_t MOTOR_MASK_MS = 400;  // ignore shakes this long after the motor stops (use the value measured in T8)
const uint32_t CLOCK_MS = 3000;      // a button tap shows the time this long
const uint32_t FIND_MS = 60000;      // find stops by itself after this long: a keychain out of reach mustn't drain the battery
const uint32_t IDLE_OFF_MS = 20000;  // screen off after this long without the button (lit ~25 mA: each second counts; pets: set from the app)
const uint8_t WAKE_BTN = 1, WAKE_SHAKE = 2, WAKE_LIFT = 4;  // what wakes the dark screen (pets: #set wake, else the button)
const uint32_t DARK_WAIT_MS = 1000;  // screen off: the board sleeps this long between loops; the button wakes it at once
const uint16_t BLE_DARK_LATENCY = 7; // screen off: the radio may skip this many 30 ms connection events (data to send still goes at once)
const uint32_t CALL_MS = 45000;      // a call rings at most this long if "#call 0" never comes (link lost mid-call)
const uint32_t MUSIC_PAUSE_MS = 60000;  // pet scenes: paused music keeps its screen this long, so a tap can resume it
// Pet scene only:
const uint32_t GAME_HOLD_MS = 1000;  // hold the button this long and release: runner game (a buzz says "release now")
const uint32_t TAP_WAIT_MS = 300;    // a button tap waits this long for another one (double tap = feed)
const uint32_t SHAKE_WAIT_MS = 400;  // a shake is decided this late: a double tap on the case inside it is petting
const uint32_t TAP_GAP_MS = 120;     // case taps closer than this are one knock ringing through the case, not a double
const uint32_t TAP_GUARD_MS = 500;   // case taps this soon after a button press are the button's click, not petting
const uint32_t WX_MS = 4 * 3600000;  // a forecast (#weather) covers this long: no new one by then = weather unknown again
const uint8_t TAP_THS = 1;           // IMU tap threshold, x 0.5 g at the 16 g range: 2 still missed most second taps through the case
const uint32_t SAVE_S = 600;         // stats saved to flash this often (and on feed, settings, new best, power off)
const int TILT_AXIS = 1;             // Pavi's and Nausicaa's games: accel axis along the screen's left-right (0 x, 1 y, 2 z; check on the device)
const float TILT_SIGN = -1;          // ... and its sign: tilted right must read + (-1 flips it)
const int TILT2_AXIS = 0;            // Sauron's maze also rolls up-down: the accel axis along the screen's top-bottom (check on the device)
const float TILT2_SIGN = -1;         // ... and its sign: bottom edge tilted down must read +

Adafruit_GC9A01A tft(TFT_CS, TFT_DC, TFT_RST);
LSM6DS3 imu(I2C_MODE, 0x6A);
BLEUart bleuart;
bool imuOk;
// Palette entries past the scene's own: scene::NCOL pink, for hearts on any scene; NCOL + 1..3 the weather icon's
// cloud grey, rain blue and sun yellow (pet::WX_ICON letters G, B, Y).
uint16_t pal[256], palInv[256], strip[240 * SC * BAND];  // palInv: find blinks with it

void buildPal() {  // the pet scenes' palettes follow the time of day and the weather: rebuilt once a minute and on a change
  static const uint8_t EXTRA[4][3] = {{255, 120, 150}, {150, 158, 172}, {60, 120, 230}, {250, 180, 30}};
  for (int i = 0; i < scene::NCOL + 4; i++) {
    const uint8_t *rgb = i < scene::NCOL ? scene::PAL[i] : EXTRA[i - scene::NCOL];
    uint16_t c = tft.color565(rgb[0], rgb[1], rgb[2]), ci = tft.color565(255 - rgb[0], 255 - rgb[1], 255 - rgb[2]);
    pal[i] = c << 8 | c >> 8;  // display wants big endian: swap once here, no swap while sending
    palInv[i] = ci << 8 | ci >> 8;
  }
}

// Route Adafruit_GFX text drawing into the scene buffer (by color index); clip window on x.
struct FbGfx : Adafruit_GFX {
  int16_t clipL = 0, clipR = scene::N;
  FbGfx() : Adafruit_GFX(scene::N, scene::N) {}
  void drawPixel(int16_t x, int16_t y, uint16_t c) override {
    if (x >= clipL && x < clipR) scene::px(x, y, c);
  }
} gfx;

// Clock: the phone sends its local time on every connect (#time). Lost on power-off until the next connect.
uint32_t syncLocal, syncMs;  // local time in s at millis() == syncMs; syncLocal 0 = no time yet
uint32_t localNow() { return syncLocal + (millis() - syncMs) / 1000; }
uint32_t wxT;  // pets: when the last #weather came (millis)
bool wxKnown;  // ... and whether it named one
int hourNow() { return syncLocal ? localNow() / 3600 % 24 : -1; }

char msg[64];
uint8_t msgColor;
int8_t msgIcon = -1;  // the clock's weather icon (pet::Wx), -1 = none
char track[64];      // pets: the phone's track ("" = none), shown on the music screen
bool playing;        // ... and whether it plays; paused, the screen stays MUSIC_PAUSE_MS
uint32_t trackT0, pausedT;
bool dispOn;  // the screen has power, see displayOn()
bool unseen;  // msg came from the phone while dark: the next wake shows it from the start, however late
uint32_t msgT0, msgDur, buzzT0, buzzN, buzzOn = 120, buzzPer = 240;  // vibration: buzzN pulses, buzzOn ms on every buzzPer ms

void buzz(uint32_t pulses, uint32_t on = 120, uint32_t per = 240) {  // find has its own pattern and always buzzes
#ifdef SCENE_PET
  if (!pet::s.vib || pet::night(hourNow())) pulses = 0;  // vibration off, or quiet hours
#endif
  buzzT0 = millis(), buzzN = pulses, buzzOn = on, buzzPer = per;
}

void show(uint32_t pulses, uint8_t color = scene::INK, bool react = true) {  // show msg in the bubble, buzz, the character cheers
  msgT0 = millis();
  msgDur = constrain(2 * (strlen(msg) * 6 + 20) * 40, 4000, 15000);  // scrolling text loops at least twice
  msgColor = color, msgIcon = -1;
  buzz(pulses);
  if (react) scene::cheer();
  Serial.printf("screen: %s\n", msg);
}

void tell(const char *s) {  // to the serial monitor and, if it's connected, the owner's phone
  Serial.print(s);
  if (pairing::linked()) bleuart.write(s, strlen(s));
}

void showClock() {
  uint32_t t = localNow();
  snprintf(msg, sizeof msg, "%02lu:%02lu", t / 3600 % 24, t / 60 % 60);
  msgT0 = millis(), msgDur = CLOCK_MS, msgColor = scene::INK, msgIcon = -1;
#ifdef SCENE_PET
  if (wxKnown) msgIcon = pet::wx;
#endif
}

// Battery (electronics/tests/t7_battery, t10_power): VBAT on P0.31 through 1M/510k, ~CHG LOW = charging. A gauge at
// the bottom (battery.h), no percent: CLOCK_MS after a tap, all the time while on USB or low.
const uint8_t CHG = 23;                // D23 = P0.17
const float VBAT_CAL = 1.020;          // multimeter / reading, found in T7
const float VBAT_OFF_MV = 3400;        // off below this without USB (the battery's PCM cuts much lower)
const int BAT_LOW_PCT = 15;            // red from here
float vbat;      // mV, smoothed; 0 = not read yet
uint32_t batT;   // last tap
bat::Look batLook;

float readVbat() {
  uint32_t sum = 0;
  for (int i = 0; i < 16; i++) sum += analogRead(PIN_VBAT);
  return sum / 16.0f * 2400.0f / 4096.0f * 1510.0f / 510.0f * VBAT_CAL;
}

bool usbIn() {  // VBUS present (a charger or a computer); BLE is running, so through the SoftDevice
  uint32_t r = 0;
  sd_power_usbregstatus_get(&r);
  return r & POWER_USBREGSTATUS_VBUSDETECT_Msk;
}

// Every 5 s, screen on or off, but not while the motor runs or just after: its current sags the battery and the
// reading with it. Too low without USB: off, before the LiPo is drained deep.
void readBattery(uint32_t now, bool still) {
  static uint32_t readT;
  if (vbat && (now - readT < 5000 || !still)) return;
  readT = now;
  float v = readVbat();
  vbat = vbat ? vbat + (v - vbat) * 0.3f : v;
  if (vbat < VBAT_OFF_MV && !usbIn()) powerOff();
#ifdef SCENE_PET
  pet::batLow = !usbIn() && bat::percent(vbat) < BAT_LOW_PCT;
#endif
}

// Motor + is on BAT+, off the 3V3 regulator, so it no longer sags the display. The duty scales with the battery so the
// 3 V motor sees ~MOTOR_MV at any charge. Each pulse soft-starts from MOTOR_START to that duty over MOTOR_RAMP_MS
// (blocking, the loop is too slow for it with the display on): the start current still sags the battery a little.
const float MOTOR_MV = 2700;        // strength; 3100 = as on 3V3. Below ~2300 it may not start, rated max ~3.6 V
const uint32_t MOTOR_RAMP_MS = 30;  // 0 = hard start; longer = gentler but weaker short pulses
const uint8_t MOTOR_START = 80;     // first duty of 255; too low and the motor stalls until the ramp ends

void motor(bool on) {
  static bool was = false;
  uint8_t top = min(255.0f, 255 * MOTOR_MV / (vbat ? vbat : 4200));  // not read yet: assume full
  if (on && !was)
    for (uint32_t i = 0; i < MOTOR_RAMP_MS; i++) analogWrite(MOTOR, MOTOR_START + (top - MOTOR_START) * i / MOTOR_RAMP_MS), delay(1);
  if (on) analogWrite(MOTOR, top);
  else if (was) {  // stop the PWM: left running at duty 0 it keeps the 16 MHz clock on, dark or not; the pin falls back to LOW
    analogWrite(MOTOR, 0);
    for (int i = 0; i < HWPWM_MODULE_NUM; i++)
      if (HwPWMx[i]->pin2channel(MOTOR) >= 0) HwPWMx[i]->stop();
  }
  was = on;
}

void drawBattery(uint32_t now) {
  bool usb = usbIn(), chg = usb && digitalRead(CHG) == LOW;  // CHG floats without USB: only trusted with it
  int pct = bat::percent(vbat);
  bool low = !usb && pct < BAT_LOW_PCT;
  batLook.on = usb || low || now - batT <= CLOCK_MS;
  batLook.bolt = usb;
  batLook.rgb = chg ? bat::YELLOW : low ? bat::RED : bat::GREEN;
  batLook.fill = usb && !chg ? 1 : pct / 100.0f;  // USB in, charger done: full
  if (chg) {  // the fill grows to full and starts over, 2 s, easing in and out
    float t = now % 2000 / 1400.0f, e = t >= 1 ? 1 : t * t * (3 - 2 * t);
    batLook.fill += (1 - batLook.fill) * e;
  }
  if (low) batLook.fill = fmaxf(batLook.fill, 0.08f);  // a sliver even at 0 %
}

// Find: buzz-buzz-pause and a blinking screen until the button is pressed, #find 0 arrives or FIND_MS passes.
bool finding;
uint32_t findT0;

void find(bool on) {
  if (on) {
#ifdef SCENE_PET
    if (scene::game.on) scene::gameStop();
#endif
    finding = true, findT0 = millis(), unseen = false;
    strcpy(msg, "FIND ME!");
    show(0);
    msgDur = FIND_MS;
  } else if (finding) {
    finding = false, msgDur = 0;
    buzz(0);  // restarts MOTOR_MASK_MS: the last find buzz mustn't count as a shake
  }
}

// UTF-8 -> ASCII: the font has no ş ğ ı; fold Turkish letters to ASCII, anything else (emoji etc.) becomes '?'.
void toAscii(const uint8_t *s, int n, char *out, int cap) {
  static const uint16_t CP[] = {0xE7, 0xC7, 0x11F, 0x11E, 0x131, 0x130, 0xF6, 0xD6, 0x15F, 0x15E, 0xFC, 0xDC};
  static const char AS[] = "cCgGiIoOsSuU";
  int o = 0;
  for (int i = 0; i < n && o < cap - 1; i++) {
    uint8_t b = s[i];
    if (b < 0x80) {
      if (b >= 0x20) out[o++] = b;
      continue;
    }
    int len = b >= 0xF0 ? 4 : b >= 0xE0 ? 3 : 2;
    char c = '?';
    if (len == 2 && i + 1 < n)
      for (int k = 0; k < 12; k++)
        if (CP[k] == (((b & 0x1F) << 6) | (s[i + 1] & 0x3F))) c = AS[k];
    out[o++] = c;
    i += len - 1;
  }
  out[o] = 0;
}

#ifdef SCENE_PET
// ---- Pet: flash storage, stats to the phone, feeding, settings, steps, game ----
using namespace Adafruit_LittleFS_Namespace;
bool petLoaded;     // /pet read (or defaults taken): saving is safe from here on
uint32_t bootSaved;  // savedUnix of the file read at boot: the time spent off is worked out from it
bool caughtUp;      // offline time applied (first #time after boot)

void petLoad() {
  InternalFS.begin();
  File f(InternalFS);
  pet::Saved t;
  if (f.open("/pet", FILE_O_READ)) {
    // a file from before screenS (shorter) keeps its stats; wake then sits in its old padding: checked below
    if (f.read(&t, sizeof t) >= (int)offsetof(pet::Saved, screenS) && t.version == pet::VERSION) pet::s = t;  // else: defaults
    f.close();
  }
  if (pet::s.screenS != 30 && pet::s.screenS != 60 && pet::s.screenS != 300) pet::s.screenS = 30;
  if (!(pet::s.wake &= WAKE_BTN | WAKE_SHAKE | WAKE_LIFT)) pet::s.wake = WAKE_BTN;
  for (auto &n : pet::s.names) n[sizeof n - 1] = 0;
  bootSaved = pet::s.savedUnix;
  petLoaded = true;
}

void petSave() {
  if (!petLoaded) return;  // power-off before the load (a tap that goes back off) must not write defaults
  // Clock unknown this session: save as if no time had passed while off, so the next sync still counts the gaps.
  pet::s.savedUnix = syncLocal ? localNow() : bootSaved ? bootSaved + millis() / 1000 : 0;
  File f(InternalFS);
  if (f.open("/pet", FILE_O_WRITE)) {
    f.seek(0);  // FILE_O_WRITE appends; the record has a fixed size
    f.write((const uint8_t *)&pet::s, sizeof pet::s);
    f.close();
  }
}

void sendStats(bool force) {  // force: on connect and #stats; otherwise only when steps or mood changed
  static char last[64];
  char line[64];  // the 0-100 stats stay on the board: they only pick the animations
  snprintf(line, sizeof line, "stats %lu %s %d\n", (unsigned long)pet::s.steps, pet::MOOD[pet::mood(hourNow())],
           usbIn() ? -1 : bat::percent(vbat));  // battery %, -1 = on USB
  if (!force && !strcmp(line, last)) return;
  strcpy(last, line);
  tell(line);
}

void sendSettings() {
  char line[80 + sizeof pet::s.names];  // everything before the names is up to 76 characters
#ifdef SCENE_PICK
  const char *look = scene::NAMES[scene::cur];
  const int looks = scene::COUNT;
#else
  const char *look = PET_NAME;
  const int looks = 1;
#endif
  int o = snprintf(line, sizeof line, "settings vib=%d shake=%.2f night=%d-%d screen=%d wake=%d scene=%s name=", pet::s.vib,
                   pet::s.shakeG, pet::s.nightFrom, pet::s.nightTo, pet::s.screenS, pet::s.wake, look);
  for (int i = 0; i < looks; i++) o += snprintf(line + o, sizeof line - o, i ? "|%s" : "%s", pet::s.names[i]);  // per look
  snprintf(line + o, sizeof line - o, "\n");
  tell(line);
  o = snprintf(line, sizeof line, "best ");  // each look's game high score, same order
  for (int i = 0; i < looks; i++) o += snprintf(line + o, sizeof line - o, i ? "|%u" : "%u", pet::s.best[i]);
  snprintf(line + o, sizeof line - o, "\n");
  tell(line);
}

void retint();
void wakeSetup();
#ifdef SCENE_PICK
void pickScene() {  // the saved look on screen: scene, sky colors, palette, mood, a cheer to say hello
  scene::pick(pet::s.scene);
  retint();
  scene::setMood(pet::mood(hourNow()));
  scene::cheer();
}
#endif

bool setting(const char *a) {  // "#set <a>"; false: not a setting, shows as text
  int x, y;
  if (sscanf(a, "vib %d", &x) == 1) pet::s.vib = x != 0;
  else if (!strncmp(a, "shake ", 6)) pet::s.shakeG = constrain(atof(a + 6), 0.3, 1.0), wakeSetup();  // atof: no float scanf in newlib-nano
  else if (sscanf(a, "screen %d", &x) == 1 && (x == 30 || x == 60 || x == 300)) pet::s.screenS = x;
  else if (sscanf(a, "wake %d", &x) == 1 && x > 0 && x < 8) pet::s.wake = x, wakeSetup();
  else if (sscanf(a, "night %d %d", &x, &y) == 2 && x >= 0 && x < 24 && y >= 0 && y < 24) pet::s.nightFrom = x, pet::s.nightTo = y;
  else if (!strncmp(a, "name ", 5) && a[5]) {
    const char *v = a + 5;
    int i = 0;
#ifdef SCENE_PICK
    const char *sp = strchr(v, ' ');  // "name <look> <text>": each look has its own name
    char look[12] = {};
    if (sp && sp - v < (int)sizeof look) memcpy(look, v, sp - v);
    if ((i = scene::find(look)) < 0 || !sp[1]) return false;
    v = sp + 1;
#endif
    toAscii((const uint8_t *)v, strlen(v), pet::s.names[i], sizeof pet::s.names[i]);
    for (char *c = pet::s.names[i]; *c; c++)
      if (*c == '|') *c = '/';  // '|' separates the names in `settings`
  }
#ifdef SCENE_PICK
  else if (!strncmp(a, "scene ", 6) && scene::find(a + 6) >= 0) pet::s.scene = scene::find(a + 6), pickScene();
  else if (!strncmp(a, "best ", 5) && scene::find(a + 5) >= 0) pet::s.best[scene::find(a + 5)] = 0;  // reset one look's high score
#endif
  else if (!strcmp(a, "best all")) memset(pet::s.best, 0, sizeof pet::s.best);
  else return false;
  return true;
}

void feed() {  // double tap on the button or #feed
  if (pet::feed()) scene::eat(), tell("fed\n"), petSave();
  else scene::refuse(), tell("full\n");
  sendStats(true);
}

bool musicScreen(uint32_t now) {  // playing, or paused a short while: the title and media keys on the button
  return track[0] && (playing || now - pausedT < MUSIC_PAUSE_MS) && !finding && !scene::game.on;
}

void tapAction(uint8_t n) {  // one or two short button presses, once it's clear which
  if (pairing::tap(n, millis())) return;
  if (musicScreen(millis())) {  // music: tap = play/pause, double tap = next track (the phone does it)
    tell(n == 1 ? "media toggle\n" : "media next\n");
    scene::cheer();
  } else if (n == 1) {
    batT = millis();
    if (syncLocal) showClock();
    scene::cheer();
  } else feed();
}

void retint() {  // sky colors for the current minute (night look without a clock) and the weather
  scene::tint(syncLocal ? localNow() / 60 % 1440 : -1);
  buildPal();
}

// Weather (A5): "#weather clear|cloudy|wind|rain|snow|storm", the phone's forecast for the next hours; anything else
// (#weather 0) = unknown, which looks clear but shows no icon. Not saved: after a power-off the phone sends it again.
void weather(const char *kind) {
  int k = 0, n = sizeof pet::WX / sizeof *pet::WX;
  while (k < n && strcmp(kind, pet::WX[k])) k++;
  wxKnown = k < n, wxT = millis(), pet::wx = wxKnown ? k : pet::CLEAR;
  retint();
}

void startGame() {  // hold-and-release, or a press after a game over
  if (scene::game.on) scene::gameStop();
  if (!pet::canPlay()) {
    strcpy(msg, "tired");
    show(0, scene::INK, false);
    scene::yawn();
    return;
  }
  scene::gameStart();
  msgDur = 0;  // the score takes the bubble
}

void readSteps() {  // the IMU's step counter, 16 bit, restarts when the IMU loses power (off)
  static int32_t last = -1;
  uint8_t lo, hi;
  if (!imuOk || imu.readRegister(&lo, LSM6DS3_ACC_GYRO_STEP_COUNTER_L) || imu.readRegister(&hi, LSM6DS3_ACC_GYRO_STEP_COUNTER_H)) return;
  uint16_t raw = hi << 8 | lo;
  if (last >= 0) pet::addSteps(uint16_t(raw - last), syncLocal ? localNow() / 86400 : 0);
  last = raw;
}

void imuPetSetup() {  // LSM6DS3TR-C embedded functions: pedometer and double tap
  uint8_t v = 0;
  imu.readRegister(&v, LSM6DS3_ACC_GYRO_CTRL10_C);
  imu.writeRegister(LSM6DS3_ACC_GYRO_CTRL10_C, v | 0x14);  // FUNC_EN + PEDO_EN
  imu.writeRegister(LSM6DS3_ACC_GYRO_TAP_CFG1, 0x8F);       // interrupts on, tap on x/y/z, latched until TAP_SRC is read
  imu.writeRegister(LSM6DS3_ACC_GYRO_TAP_THS_6D, TAP_THS);
  imu.writeRegister(LSM6DS3_ACC_GYRO_INT_DUR2, 0x4F);       // at 416 Hz: shock 58 ms, quiet 29 ms, single-tap shape
  // single tap only: the chip's own double tap never fired through the case (measured), doubleTap() pairs singles
  wakeSetup();
}

// Shake / lift wake: the IMU's wake-up (slope over the shake threshold) and tilt (> 35 deg, the chip's own) functions,
// latched like the tap and polled while dark (they run at 26 Hz too). Lift is tilt: a keychain has no wrist to raise.
void wakeSetup() {
  if (!imuOk) return;
  uint8_t v = 0;
  imu.readRegister(&v, LSM6DS3_ACC_GYRO_CTRL10_C);
  imu.writeRegister(LSM6DS3_ACC_GYRO_CTRL10_C, pet::s.wake & WAKE_LIFT ? v | 0x08 : v & ~0x08);  // TILT_EN
  // WK_THS: 1 LSB = 16 g / 64 = 0.25 g; 0 = off (it would fire on any motion)
  imu.writeRegister(LSM6DS3_ACC_GYRO_WAKE_UP_THS, pet::s.wake & WAKE_SHAKE ? constrain(lroundf(pet::s.shakeG * 4), 1, 63) : 0);
}

bool motionWake() {  // a shake or lift since the last call (reading the sources clears the latches)
  uint8_t wu = 0, fn = 0;
  if (!imuOk) return false;
  imu.readRegister(&wu, LSM6DS3_ACC_GYRO_WAKE_UP_SRC);
  imu.readRegister(&fn, LSM6DS3_ACC_GYRO_FUNC_SRC);
  return (pet::s.wake & WAKE_SHAKE && wu & 0x08) || (pet::s.wake & WAKE_LIFT && fn & 0x20);  // WU_IA, TILT_IA
}

bool doubleTap() {  // reading TAP_SRC clears the latch, so it is read every loop
  static uint32_t lastTap = 0;
  uint8_t v = 0;
  if (!imuOk || imu.readRegister(&v, LSM6DS3_ACC_GYRO_TAP_SRC) || !(v & 0x20)) return false;
  uint32_t t = millis();
  if (lastTap && t - lastTap < TAP_GAP_MS) return false;  // the same knock again: keep the first one's time
  if (lastTap && t - lastTap < SHAKE_WAIT_MS) return lastTap = 0, true;  // second single tap in time: double
  lastTap = t;
  return false;
}

void petTick(uint32_t now) {  // once a second: stats, mood; steps, sky, save on their own periods
  static uint32_t t0 = now, secs = 0;
  if (now - t0 < 1000) return;
  t0 += 1000, secs++;
  pet::Mood m = pet::mood(hourNow());
  pet::tick(1, m == pet::SLEEP);
  scene::setMood(m);
  if (secs % 2 == 0) readSteps();
  if (secs % 60 == 0) retint(), sendStats(false);
  if (wxKnown && now - wxT > WX_MS) weather("0");  // the forecast ran out
  if (secs % SAVE_S == 0) petSave();
}
#endif

uint32_t idleMs() {
#ifdef SCENE_PET
  return pet::s.screenS * 1000UL;
#else
  return IDLE_OFF_MS;
#endif
}

bool wakeBy(uint8_t m) {
#ifdef SCENE_PET
  return pet::s.wake & m;
#else
  return m == WAKE_BTN;
#endif
}

float shakeLimit() {
#ifdef SCENE_PET
  return pet::s.shakeG;
#else
  return SHAKE_G;
#endif
}

// Screen off: the board sleeps in a semaphore wait; the button ends it at once.
SemaphoreHandle_t wakeSem;
void wakeIsr() {
  BaseType_t woke = pdFALSE;
  xSemaphoreGiveFromISR(wakeSem, &woke);
  portYIELD_FROM_ISR(woke);
}

void imuDark(bool dark) {  // dark: accel at 26 Hz low power (the pedometer still counts), lit: 416 Hz high performance for taps and shakes
  uint8_t v = 0;
  imu.readRegister(&v, LSM6DS3_ACC_GYRO_CTRL1_XL);
  imu.writeRegister(LSM6DS3_ACC_GYRO_CTRL1_XL, (v & 0x0F) | (dark ? 0x20 : 0x60));  // ODR_XL, range and bandwidth kept
  imu.readRegister(&v, LSM6DS3_ACC_GYRO_CTRL6_C);
  imu.writeRegister(LSM6DS3_ACC_GYRO_CTRL6_C, dark ? v | 0x10 : v & ~0x10);  // XL_HM_MODE: 1 = high performance off
}

void bleDark(bool dark) {  // dark: slave latency, the radio wakes ~every 240 ms instead of 30; lit: every event again
  if (Bluefruit.connected()) Bluefruit.Connection(Bluefruit.connHandle())->requestConnectionParameter(24, dark ? BLE_DARK_LATENCY : 0, 400);
}

// ---- The link: who is connected and whether it's the owner's phone (pairing.h) ----
volatile uint32_t linkGen;  // counts connects and disconnects: the loop can't miss a quick change of phones

void linkChanged() {
  linkGen++;
  xSemaphoreGive(wakeSem);  // dark: don't wait for the next look
}
void onConnect(uint16_t) { linkChanged(); }
void onDisconnect(uint16_t, uint8_t) { bleuart.flush(), linkChanged(); }

// Bluefruit agrees to pair with anyone who asks, and would save their key over the owner's: hang up instead, unless the
// button has just accepted this phone.
void onBleEvent(ble_evt_t *e) {
  if (e->header.evt_id == BLE_GAP_EVT_SEC_PARAMS_REQUEST && !pairing::accepted())
    sd_ble_gap_disconnect(e->evt.gap_evt.conn_handle, BLE_HCI_REMOTE_USER_TERMINATED_CONNECTION);
}

BLEConnection *conn() { return Bluefruit.Connection(Bluefruit.connHandle()); }  // null: none

bool owned() {  // the keychain has a phone: its key is the file in Bluefruit's folder
  using namespace Adafruit_LittleFS_Namespace;
  File dir(BOND_DIR_PRPH, FILE_O_READ, InternalFS), f(InternalFS);
  bool any = false;
  while (!any && (f = dir.openNextFile(FILE_O_READ))) any = f.size() > sizeof(bond_keys_t), f.close();
  dir.close();
  return any;
}

void hello(const char *arg) {  // "#hello <0|1> <phone's name>", the first line from every phone
  char ascii[32];
  toAscii((const uint8_t *)arg, strlen(arg), ascii, sizeof ascii);
  bond_keys_t keys;
  BLEConnection *c = conn();
  bool key = c && pairing::st == pairing::HELLO && c->loadBondKey(&keys);  // later it would undo a key still being saved
  pairing::hello(ascii, key, owned(), millis());
}

void linkTick(uint32_t now) {
  BLEConnection *c = conn();
  pairing::tick(now, c && c->secured() && c->bonded());
  if (pairing::forget) pairing::forget = false, Bluefruit.Periph.clearBonds();
  if (pairing::encrypt) {
    pairing::encrypt = false;
    if (c) c->requestPairing();  // the phone has the key: it encrypts, nothing is asked
  }
  // Encryption can reset the phone's subscription (Bluefruit): the line waits until it subscribes again
  if (pairing::say && bleuart.write(pairing::say, strlen(pairing::say))) pairing::say = nullptr;
  if (pairing::drop) {
    pairing::drop = false;
    if (c) c->disconnect();
  }
}

// One message from the phone (rx has room for the terminating 0). Commands:
//   #hello <0|1> <name>               the phone introduces itself (pairing.h); nothing else counts before it's welcome
//   #time <unix s> <utc offset min>   set the clock (the app sends it on every connect)
//   #find  /  #find 0                 start / stop find
//   #heart                            hearts in the bubble
//   #call <caller>  /  #call 0        a call rings: name in the bubble + ring buzz / answered or gone
//   #music <title - artist>  /  #music 0   playing / paused or stopped: quiet; pet scenes: music screen, else the bubble
//   pet scene: #feed, #stats, #weather <kind>, #set vib|shake|night|name <look>|scene ...  (interfaces/watch/README.md#protocol)
// Plain text, and anything else starting with '#', shows in the bubble.
void receive(uint8_t *rx, int n) {
  rx[n] = 0;
  const char *s = (const char *)rx;
  unsigned long unix;
  long ofs;
  if (!strncmp(s, "#hello ", 7)) return hello(s + 7);
  if (!pairing::linked()) return pairing::stranger(millis());
  if (sscanf(s, "#time %lu %ld", &unix, &ofs) == 2) {
    syncLocal = unix + ofs * 60, syncMs = millis();
    Serial.println("clock synced");
#ifdef SCENE_PET
    if (!caughtUp && bootSaved) {  // time spent off counts as sleep (capped in pet::offline)
      long off = (long)syncLocal - (long)bootSaved - (long)(syncMs / 1000);
      if (off > 0) pet::offline(off);
    }
    caughtUp = true;
    retint();
    sendSettings();
    sendStats(true);
#endif
  } else if (!strcmp(s, "#find")) {
    find(true);
  } else if (!strcmp(s, "#find 0")) {
    find(false);
  } else if (!strcmp(s, "#heart")) {
    strcpy(msg, "\x03 \x03 \x03");  // font glyph 3 is a heart
    show(2, scene::NCOL);  // the heart entry
    unseen = !dispOn;
#ifdef SCENE_PET
    pet::message();
#endif
  } else if (!strcmp(s, "#call 0")) {
    msgDur = 0, unseen = false;
    buzz(0);
  } else if (!strncmp(s, "#call ", 6)) {
    toAscii(rx + 6, n - 6, msg, sizeof msg);
    show(0);
    msgDur = CALL_MS;
    buzz(CALL_MS / 1000, 400, 1000);  // ring: 0.4 s every second
    unseen = !dispOn;
  } else if (!strcmp(s, "#music 0")) {
    if (playing) playing = false, pausedT = millis();
  } else if (!strncmp(s, "#music ", 7)) {
    char t[sizeof track];
    strcpy(t, "\x0E ");  // font glyph 14 is a music note (13 would be eaten as '\r')
    toAscii(rx + 7, n - 7, t + 2, sizeof t - 2);
#ifdef SCENE_PET
    if (strcmp(t, track)) strcpy(track, t), trackT0 = millis();  // a resume keeps the scroll going
    playing = true;
#else
    strcpy(msg, t);
    show(0, scene::INK, false);
#endif
#ifdef SCENE_PET
  } else if (!strcmp(s, "#feed")) {
    feed();
  } else if (!strcmp(s, "#stats")) {
    sendStats(true);
  } else if (!strncmp(s, "#weather ", 9)) {
    weather(s + 9);
  } else if (!strncmp(s, "#set ", 5) && setting(s + 5)) {
    petSave();
    sendSettings();
#endif
  } else {
    toAscii(rx, n, msg, sizeof msg);
    show(2);
    unseen = !dispOn;
#ifdef SCENE_PET
    pet::message();
#endif
  }
}

void bubble(const char *s, uint8_t color, uint32_t t0, uint32_t now, int Y = 11, int icon = -1) {
  const int L = 12, R = 68, H = 13;  // Y = 11 fits the top band of the round screen
  gfx.fillRoundRect(L, Y, R - L, H, 4, scene::INK);
  gfx.fillRoundRect(L + 1, Y + 1, R - L - 2, H - 2, 3, scene::CREAM);
  int w = strlen(s) * 6, inner = R - L - 6;
  gfx.setTextColor(color);
  gfx.setTextWrap(false);
  gfx.clipL = L + 2, gfx.clipR = R - 2;
#ifdef SCENE_PET
  if (icon >= 0) {  // the clock: weather icon, 2 px gap, the time, centered together (test/preview.cpp draws it the same)
    static const char K[] = "KGBY";
    int x0 = (L + R - (w + 11)) / 2 + 1;
    for (int r = 0; r < pet::WX_H; r++)
      for (int c = 0; c < 9; c++)
        if (const char *k = strchr(K, pet::WX_ICON[icon][r][c])) gfx.drawPixel(x0 + c, Y + 2 + r, k == K ? scene::INK : scene::NCOL + (k - K));
    gfx.setCursor(x0 + 11, Y + 3);
    gfx.print(s);
  } else
#endif
  if (w <= inner) {
    gfx.setCursor((L + R - w) / 2 + 1, Y + 3);
    gfx.print(s);
  } else {  // long text: scrolling, 25 px/s
    int x = L + 3 - (int)((now - t0) / 40 % (w + 20));
    for (int k = 0; k < 2; k++, x += w + 20) gfx.setCursor(x, Y + 3), gfx.print(s);
  }
  gfx.clipL = 0, gfx.clipR = scene::N;
}

// Music screen: no bubble; the title always scrolls in from the right over the character's trip, 25 px/s.
// test/preview.cpp redraws this the same way.
void marquee(const char *s, uint32_t t0, uint32_t now) {
  const int L = 8, R = 72, Y = 14, GAP = 24;  // L, R: where the round screen is this narrow
  int w = strlen(s) * 6, x = R - (int)((now - t0) / 40);
  while (x + w + GAP <= L) x += w + GAP;
  gfx.setTextWrap(false);
  gfx.clipL = L, gfx.clipR = R;
  for (; x < R; x += w + GAP) {  // outlined: readable over any sky
    gfx.setTextColor(scene::INK);
    for (int k = 0; k < 4; k++) gfx.setCursor(x + (k == 0) - (k == 1), Y + (k == 2) - (k == 3)), gfx.print(s);
    gfx.setTextColor(scene::CREAM);
    gfx.setCursor(x, Y), gfx.print(s);
  }
  gfx.clipL = 0, gfx.clipR = scene::N;
}

void askPanel(uint32_t now) {  // pairing: who asks, and what the button answers
  const int L = 6, Y = 13, W = 68, H = 50;
  gfx.fillRoundRect(L, Y, W, H, 5, scene::INK);
  gfx.fillRoundRect(L + 1, Y + 1, W - 2, H - 2, 4, scene::CREAM);
  bubble(pairing::name, scene::INK, pairing::t, now, Y + 13);
  auto line = [](const char *s, int y) { gfx.setCursor(41 - strlen(s) * 3, y), gfx.print(s); };
  line("Pair with", Y + 4);
  line("2 taps yes", Y + 29);
  line("1 tap no", Y + 39);
}

void drawBubble(uint32_t now) {
  if (pairing::asking()) return askPanel(now);
  if (pairing::showing()) return bubble("Pairing", scene::INK, 0, now);
#ifdef SCENE_PET
  int y = scene::game.on ? scene::game.labelY : 11;
#else
  int y = 11;
#endif
  if (msg[0] && now - msgT0 <= msgDur) return bubble(msg, msgColor, msgT0, now, y, msgIcon);  // a message, then the music again
#ifdef SCENE_PET
  if (musicScreen(now)) return marquee(track, trackT0, now);
  if (scene::game.on) {  // a message covers the score for its time, the game goes on
    char g[24];
    scene::gameLabel(g, sizeof g);
    if (g[0]) bubble(g, scene::INK, 0, now, y);  // empty: no bubble (Sauron's maze needs the screen)  // scroll clock: plain millis, so a score change doesn't restart the scroll
  }
#endif
}

// Watchdog: a frozen loop restarts the board. Once started it runs through a soft reset into the bootloader too, which
// can't feed it while an upload erases the old app (~10 s): keep it well above that.
const uint32_t WDT_S = 30;
void wdtFeed() { NRF_WDT->RR[0] = WDT_RR_RR_Reload; }
void wdtStart() {
  NRF_WDT->CONFIG = WDT_CONFIG_SLEEP_Msk;  // counts while the CPU sleeps too
  NRF_WDT->CRV = WDT_S * 32768 - 1;
  NRF_WDT->TASKS_START = 1;
}

// Power: daily on/off is the button (the battery switch on the back stays on). Hold the button OFF_HOLD_MS to turn off, about ON_HOLD_MS to turn on (PAIR_HOLD_MS: in pairing mode)
// (electronics/tests/t10_power). Off = display cut by Q2 + System OFF, a few uA; waking is a reset.
void displayOff() {  // display pins LOW first so they don't feed the display, then cut its power
  if (!dispOn) return;
  tft.fillScreen(0);  // goes dark even without Q2
  SPI.end();
  const uint8_t pins[] = {TFT_CS, TFT_DC, TFT_RST, PIN_SPI_SCK, PIN_SPI_MOSI};
  for (uint8_t p : pins) pinMode(p, OUTPUT), digitalWrite(p, LOW);
  digitalWrite(DISP_PWR, HIGH);  // Q2 off
  dispOn = false;
}

// Adafruit_GC9A01A's init sequence without its final DISPON: the module has no backlight pin, so the backlight is lit
// from power-on and DISPON over the random GRAM flashes noise. The panel stays off (black) until the GRAM is cleared.
// clang-format off
const uint8_t PROGMEM GC_INIT[] = {
  GC9A01A_INREGEN2, 0,
  0xEB, 1, 0x14, // ?
  GC9A01A_INREGEN1, 0,
  GC9A01A_INREGEN2, 0,
  0xEB, 1, 0x14, // ?
  0x84, 1, 0x40, // ?
  0x85, 1, 0xFF, // ?
  0x86, 1, 0xFF, // ?
  0x87, 1, 0xFF, // ?
  0x88, 1, 0x0A, // ?
  0x89, 1, 0x21, // ?
  0x8A, 1, 0x00, // ?
  0x8B, 1, 0x80, // ?
  0x8C, 1, 0x01, // ?
  0x8D, 1, 0x01, // ?
  0x8E, 1, 0xFF, // ?
  0x8F, 1, 0xFF, // ?
  0xB6, 2, 0x00, 0x00, // ?
  GC9A01A_MADCTL, 1, 0x48, // MX | BGR
  GC9A01A_COLMOD, 1, 0x05,
  0x90, 4, 0x08, 0x08, 0x08, 0x08, // ?
  0xBD, 1, 0x06, // ?
  0xBC, 1, 0x00, // ?
  0xFF, 3, 0x60, 0x01, 0x04, // ?
  GC9A01A1_POWER2, 1, 0x13,
  GC9A01A1_POWER3, 1, 0x13,
  GC9A01A1_POWER4, 1, 0x22,
  0xBE, 1, 0x11, // ?
  0xE1, 2, 0x10, 0x0E, // ?
  0xDF, 3, 0x21, 0x0c, 0x02, // ?
  GC9A01A_GAMMA1, 6, 0x45, 0x09, 0x08, 0x08, 0x26, 0x2A,
  GC9A01A_GAMMA2, 6, 0x43, 0x70, 0x72, 0x36, 0x37, 0x6F,
  GC9A01A_GAMMA3, 6, 0x45, 0x09, 0x08, 0x08, 0x26, 0x2A,
  GC9A01A_GAMMA4, 6, 0x43, 0x70, 0x72, 0x36, 0x37, 0x6F,
  0xED, 2, 0x1B, 0x0B, // ?
  0xAE, 1, 0x77, // ?
  0xCD, 1, 0x63, // ?
  // Unsure what this line (from manufacturer's boilerplate code) is
  // meant to do, but users reported issues, seems to work OK without:
  //0x70, 9, 0x07, 0x07, 0x04, 0x0E, 0x0F, 0x09, 0x07, 0x08, 0x03, // ?
  GC9A01A_FRAMERATE, 1, 0x34,
  0x62, 12, 0x18, 0x0D, 0x71, 0xED, 0x70, 0x70, // ?
            0x18, 0x0F, 0x71, 0xEF, 0x70, 0x70,
  0x63, 12, 0x18, 0x11, 0x71, 0xF1, 0x70, 0x70, // ?
            0x18, 0x13, 0x71, 0xF3, 0x70, 0x70,
  0x64, 7, 0x28, 0x29, 0xF1, 0x01, 0xF1, 0x00, 0x07, // ?
  0x66, 10, 0x3C, 0x00, 0xCD, 0x67, 0x45, 0x45, 0x10, 0x00, 0x00, 0x00, // ?
  0x67, 10, 0x00, 0x3C, 0x00, 0x00, 0x00, 0x01, 0x54, 0x10, 0x32, 0x98, // ?
  0x74, 7, 0x10, 0x85, 0x80, 0x00, 0x00, 0x4E, 0x00, // ?
  0x98, 2, 0x3e, 0x07, // ?
  GC9A01A_TEON, 0,
  GC9A01A_INVON, 0,
  GC9A01A_SLPOUT, 0x80, // Exit sleep
  0x00
};
// clang-format on

void displayOn() {
  pinMode(DISP_PWR, OUTPUT);
  digitalWrite(DISP_PWR, LOW);  // display power on through Q2
  delay(50);
  tft.initSPI(SPI_HZ);  // also pulses the hardware reset
  for (const uint8_t *a = GC_INIT; uint8_t cmd = pgm_read_byte(a++);) {
    uint8_t x = pgm_read_byte(a++), n = x & 0x7F;
    tft.sendCommand(cmd, a, n);
    a += n;
    if (x & 0x80) delay(150);
  }
  tft.fillScreen(0);
  tft.sendCommand(GC9A01A_DISPON);
  dispOn = true;
}

void flashSleep() {  // on-board QSPI flash into deep power-down (0xB9): ~25 uA less while off
  const uint8_t pins[] = {PIN_QSPI_CS, PIN_QSPI_SCK, PIN_QSPI_IO0, PIN_QSPI_IO2, PIN_QSPI_IO3};
  for (uint8_t p : pins) pinMode(p, OUTPUT);  // the core preloads outputs HIGH: CS, WP#, HOLD# idle
  digitalWrite(PIN_QSPI_SCK, LOW);
  digitalWrite(PIN_QSPI_CS, LOW);
  for (int i = 7; i >= 0; i--) {
    digitalWrite(PIN_QSPI_IO0, (0xB9 >> i) & 1);
    digitalWrite(PIN_QSPI_SCK, HIGH);
    digitalWrite(PIN_QSPI_SCK, LOW);
  }
  digitalWrite(PIN_QSPI_CS, HIGH);
}

void powerOff() {
  motor(false);
#ifdef SCENE_PET
  petSave();
#endif
  displayOff();
  pinMode(DISP_PWR, OUTPUT);
  digitalWrite(DISP_PWR, HIGH);  // Q2 off
  const uint8_t loads[] = {PIN_LSM6DS3TR_C_POWER, PIN_PDM_PWR};  // IMU and mic supplies
  for (uint8_t p : loads) pinMode(p, OUTPUT), digitalWrite(p, LOW);
  flashSleep();
  while (digitalRead(BTN) == LOW) wdtFeed(), delay(10);  // System OFF with the button held = instant wake
  delay(50);
  detachInterrupt(BTN);  // only the System OFF wake sense on the button from here
  systemOff(BTN, LOW);
}

void setup() {
  pinMode(VBAT_ENABLE, OUTPUT);
  digitalWrite(VBAT_ENABLE, LOW);  // the core drives it HIGH at boot; keep P0.31 safe once a battery is attached
  pinMode(MOTOR, OUTPUT);
  digitalWrite(MOTOR, LOW);  // outputs start HIGH in this core: the motor would run through setup
  pinMode(BTN, INPUT_PULLUP);
  pinMode(CHG, INPUT_PULLUP);
  analogReference(AR_INTERNAL_2_4);  // 4.2 V x 510/1510 = 1.42 V < 2.4 V
  analogReadResolution(12);
  analogSampleTime(40);  // 1 MOhm divider: a short sample time reads low
  if (readResetReason() & POWER_RESETREAS_OFF_Msk) {  // woken by the button: on only if held, a tap goes back off
    while (digitalRead(BTN) == LOW && millis() < ON_HOLD_MS) delay(10);
    if (millis() < ON_HOLD_MS) powerOff();
  }
  flashSleep();  // the QSPI flash is unused (stats live in the internal flash): asleep while on too, ~25 uA
  Serial.begin(115200);
  displayOn();
  buildPal();
  scene::init();
  imu.settings.gyroEnabled = 0;  // only the accelerometer is used: the gyro would draw ~0.5 mA all the time
  imuOk = imu.begin() == 0;
  if (!imuOk) Serial.println("NO IMU: shake won't work");
#ifdef SCENE_PET
  petLoad();
  if (imuOk) imuPetSetup();
#ifdef SCENE_PICK
  pickScene();
#else
  retint();
#endif
#endif
  wakeSem = xSemaphoreCreateBinary();
  attachInterrupt(BTN, wakeIsr, FALLING);

  Bluefruit.configPrphBandwidth(BANDWIDTH_MAX);  // large MTU: long messages arrive in one write
  Bluefruit.autoConnLed(false);  // no blue LED blinking while advertising: it shows through the case and costs power
  Bluefruit.begin();
  Bluefruit.setTxPower(-4);  // smaller radio pulses; 0 dBm if the closed-case range falls short
  Bluefruit.setName("MysteryChain");
  Bluefruit.Periph.setConnectCallback(onConnect);
  Bluefruit.Periph.setDisconnectCallback(onDisconnect);
  Bluefruit.setEventCallback(onBleEvent);
  bleuart.begin();
  Bluefruit.Advertising.addFlags(BLE_GAP_ADV_FLAGS_LE_ONLY_GENERAL_DISC_MODE);
  Bluefruit.Advertising.addTxPower();
  Bluefruit.Advertising.addName();           // name in the main packet so every scanner sees it (20/31 bytes)
  Bluefruit.ScanResponse.addService(bleuart);  // 128-bit UART UUID doesn't fit the main packet
  Bluefruit.Advertising.restartOnDisconnect(true);
  Bluefruit.Advertising.setInterval(32, 1600);  // 20 ms for the first 30 s, then 1 s (was 152.5 ms): the phone reconnects within ~1 s
  Bluefruit.Advertising.start(0);
  wdtStart();
}

void loop() {
  wdtFeed();
  static uint32_t last = millis(), n = 0, t0 = last;
  uint32_t now = millis();
#ifdef SCENE_PET
  scene::music(playing && musicScreen(now));  // paused: the title stays, the dancing stops
#endif
  if (dispOn) scene::step(min(now - last, 50UL) / 1000.0f);  // dark: nothing to animate
  last = now;
  char line[32];

  // BLE: a message is complete at a line break, or RX_GAP_MS after its last byte (senders without '\n').
  // A gap, not "no byte this loop": a write split into 20-byte packets (small MTU) must not become several messages,
  // or "#music Title - Artist" splits and its tail shows as plain text with a buzz.
  const uint32_t RX_GAP_MS = 150;
  static uint8_t rx[201];  // 200 bytes + the 0 receive() adds
  static int rxN = 0;
  static uint32_t rxT = 0;
  static uint32_t gen = 0;
  if (gen != linkGen) {  // a phone came or went: whoever is there now starts from hello
    gen = linkGen, rxN = 0;
    if (Bluefruit.connected()) pairing::connected(now);
    else pairing::disconnected();
  }
  bool got = false;
  while (bleuart.available()) {
    int c = bleuart.read();
    got = true, rxT = now;
    if (c != '\n' && c != '\r' && rxN < (int)sizeof rx - 1) rx[rxN++] = c;
    else if (rxN) receive(rx, rxN), rxN = 0;
  }
  if (!got && rxN && now - rxT >= RX_GAP_MS) receive(rx, rxN), rxN = 0;
  linkTick(now);

  static bool wasConn = false;
  if (pairing::linked() != wasConn) {
    wasConn = !wasConn;
    if (wasConn && !dispOn) bleDark(true);
    if (!wasConn && playing) playing = false, pausedT = now;  // the phone can't say it stopped any more
    if (unseen) buzz(1);  // keep the message nobody has seen yet
    else strcpy(msg, wasConn ? "connected" : "disconnected"), show(1);
  }

  static uint32_t presses = 0;
  static bool btnPrev = HIGH;
  bool btn = digitalRead(BTN);  // loop is ~45 ms: debounces itself
  static bool bootHold = btn == LOW;  // still the hold that turned it on: not a press, but going on it opens pairing mode
  if (bootHold) {
    if (btn == HIGH) bootHold = false;
    else if (millis() >= PAIR_HOLD_MS && !pairing::open) pairing::start(now), buzz(1);
    btn = HIGH;
  }
  bool changed = btn != btnPrev, pressed = changed && btn == LOW;
  btnPrev = btn;
#ifdef SCENE_PET
  bool released = changed && btn == HIGH;
  static uint32_t btnT = 0;  // last button edge, for TAP_GUARD_MS
  if (pressed || released) btnT = now;
  // Tap: clock after TAP_WAIT_MS; double tap: feed; hold 1-3 s and release: game; hold 3 s: off. Pairing: see pairing::tap.
  // In the game: the button is the jump (held = higher; Pavi steers by tilt instead, Nausicaa steers by tilt and fires), a press after a game over restarts, hold 3 s leaves.
  static uint32_t downT = 0, tapT = 0;
  static uint8_t taps = 0;  // short presses in this run, each within TAP_WAIT_MS of the last
  static bool tapPending = false, consumed = false, longBuzzed = false;  // consumed: this press is used up
  static bool reading = false;  // this press lights the screen for an unseen message: a short one is no tap
  static bool wasAsking = false;
  if (pairing::asking() != wasAsking) {
    wasAsking = !wasAsking;
    if (wasAsking) {  // taps from before the question don't answer it
      taps = 0, tapPending = false, consumed = btn == LOW;
      if (scene::game.on) scene::gameStop();
      buzz(2);
    }
  }
  if (pressed) {
    downT = now, longBuzzed = false, consumed = false;
    if (finding) {  // the press that ends a find is not a normal press
      find(false);
      tell("found\n");
      scene::cheer();
      consumed = true;
    } else if (scene::game.on) {
      if (scene::game.dead && scene::game.t > 1) startGame(), consumed = true;
    } else {
      snprintf(line, sizeof line, "button %lu\n", ++presses);
      tell(line);
      buzz(1);
      if (tapPending) tapPending = false;  // the run goes on
      else taps = 0;
      reading = unseen && wakeBy(WAKE_BTN);
    }
  }
  if (scene::game.on) scene::gameInput(btn == LOW && !consumed);
  if (scene::game.on && imuOk) {  // sideways tilt steers Pavi's and Nausicaa's games, both axes Sauron's maze (the runner ignores it)
    static float tilt = 0;
    float a = TILT_AXIS == 0 ? imu.readFloatAccelX() : TILT_AXIS == 1 ? imu.readFloatAccelY() : imu.readFloatAccelZ();
    tilt += (TILT_SIGN * a - tilt) * 0.6f;  // low-pass: a hand jolt or the motor doesn't flip the lane
    scene::gameTilt(tilt);
    if (scene::cur == 4) {
      static float tilt2 = 0;
      float b = TILT2_AXIS == 0 ? imu.readFloatAccelX() : TILT2_AXIS == 1 ? imu.readFloatAccelY() : imu.readFloatAccelZ();
      tilt2 += (TILT2_SIGN * b - tilt2) * 0.6f;
      scene::gameTilt2(tilt, tilt2);
    }
  }
  if (btn == LOW && !consumed) {
    if (!scene::game.on && !pairing::showing() && !longBuzzed && now - downT >= GAME_HOLD_MS) longBuzzed = true, buzz(1);  // "release now"
    if (now - downT >= OFF_HOLD_MS) {
      if (scene::game.on) scene::gameStop(), consumed = true;  // leave the game; no power-off until released
      else powerOff();
    }
  }
  if (released) {
    if (!consumed && !scene::game.on) {
      if (now - downT >= GAME_HOLD_MS) {
        taps = 0;
        if (!pairing::showing()) startGame();
      } else if (reading) taps = 0;
      else if (++taps >= 2) tapAction(taps), taps = 0;  // nothing longer to wait for
      else tapPending = true, tapT = now;
    }
    consumed = false;
  }
  if (tapPending && now - tapT >= TAP_WAIT_MS) tapPending = false, tapAction(taps), taps = 0;
  if (scene::game.ended) {
    scene::game.ended = false;
    snprintf(line, sizeof line, "game %d best %u\n", scene::game.score, pet::best());
    tell(line);
    if (scene::game.newBest) buzz(3), petSave(), sendSettings();  // with the new `best`
  }
  if (scene::game.buzz) buzz(scene::game.buzz), scene::game.buzz = 0;
  if (pet::palDirty) pet::palDirty = false, buildPal();
  petTick(now);
#else
  if (pressed && !pairing::tap(pairing::asking() ? 2 : 1, now)) {  // shortcut: no double tap in these scenes, one press accepts a phone; add taps if one is ever shipped
    if (finding) {  // the press that ends a find is not a normal press
      find(false);
      tell("found\n");
    } else {
      snprintf(line, sizeof line, "button %lu\n", ++presses);
      tell(line);
      buzz(1);
      batT = now;
      if (syncLocal && !unseen) showClock();
    }
    scene::cheer();
  }
  static uint32_t btnDown = 0;  // held OFF_HOLD_MS: power off
  if (btn == HIGH) btnDown = 0;
  else if (!btnDown) btnDown = now;
  else if (now - btnDown >= OFF_HOLD_MS) powerOff();
#endif
  if (finding && millis() - findT0 >= FIND_MS) {  // millis(), not now: findT0 may be set after now was read
    find(false);
    tell("find timeout\n");
  }

  uint32_t e = now - buzzT0, f = (now - findT0) % 1000;
  motor(finding ? f < 360 && f % 240 < 120 : e < buzzN * buzzPer && e % buzzPer < buzzOn);  // find: buzz-buzz, pause
  bool still = e >= buzzN * buzzPer + MOTOR_MASK_MS;  // motor vibration must not count as a shake or a tap

  static uint32_t activeT = 0;  // last button edge (dark: only if the button wakes it); finding keeps the screen on
  if ((changed && (dispOn || wakeBy(WAKE_BTN))) || finding || pairing::showing()) activeT = now;
#ifdef SCENE_PET
  if (!dispOn && imuOk && motionWake() && still) activeT = now;  // read even during a buzz: its latch must not wake later
#endif
  static uint32_t shakes = 0, lastShake = 0, shakeT = 0;
  static float shakeDev = 0;
  static bool shakeWait = false;  // a shake detected at shakeT, counted SHAKE_DELAY later
#ifdef SCENE_PET
  const uint32_t SHAKE_DELAY = SHAKE_WAIT_MS;
  if (doubleTap() && dispOn && still && !finding && now - btnT > TAP_GUARD_MS && !scene::game.on) {  // petting (dark: the IMU runs too slow for taps)
    shakeWait = false;  // the "shake" was the tap
    scene::purr();
    pet::joy(pet::PET_JOY);
    buzz(5, 40, 160);  // purr: short soft pulses
  }
#else
  const uint32_t SHAKE_DELAY = 0;  // no petting: a shake counts at once
#endif
  if (imuOk && dispOn && !finding && still) {  // dark: no polling, shakes don't wake it
    float ax = imu.readFloatAccelX(), ay = imu.readFloatAccelY(), az = imu.readFloatAccelZ();
    float dev = fabsf(sqrtf(ax * ax + ay * ay + az * az) - 1.0f);
    if (dev > shakeLimit() && now - lastShake > SHAKE_GAP_MS) {
      lastShake = now;
      if (!shakeWait) shakeWait = true, shakeT = now, shakeDev = dev;
    }
  }
  if (shakeWait && now - shakeT >= SHAKE_DELAY) {
    shakeWait = false;
    scene::shake();
    snprintf(line, sizeof line, "shake %lu (%.2f g)\n", ++shakes, shakeDev);
    tell(line);
  }

  readBattery(now, still);
  if (dispOn && now - activeT >= idleMs()) {
    displayOff(), bleDark(true);
    if (imuOk) imuDark(true);
#ifdef SCENE_PET
    if (imuOk) motionWake();  // the lit time's shakes and tilts don't count
#endif
  } else if (!dispOn && now - activeT < idleMs()) {
    displayOn(), bleDark(false);
    if (imuOk) imuDark(false);
    if (unseen) unseen = false, msgT0 = millis();
  }
  if (!dispOn) {
    bool settled = pairing::linked() || pairing::st == pairing::NONE;
    xSemaphoreTake(wakeSem, pdMS_TO_TICKS(still && !finding && settled ? DARK_WAIT_MS : 20));  // the motor runs: keep its pulses timed
    t0 = now, n = 0;  // no fps catch-up spam on wake
    return;
  }
  drawBubble(now);
  drawBattery(now);
  const uint16_t *P = finding && (now - findT0) / 250 % 2 ? palInv : pal;  // find: inverted colors 2x a second
  tft.startWrite();
  tft.setAddrWindow(0, 0, 240, 240);
  const uint8_t *fbv = scene::view();
  const int vn = scene::viewN(), rows = SC * BAND;  // screen rows per strip
  static uint8_t col[240];  // screen x -> view x (nearest; the cat's game view isn't a whole multiple)
  static int colN = 0;
  if (colN != vn) {
    for (int x = 0; x < 240; x++) col[x] = x * vn / 240;
    colN = vn;
  }
  for (int y0 = 0; y0 < 240; y0 += rows) {
    uint16_t *p = strip;
    for (int y = y0, prev = -1; y < y0 + rows; y++, p += 240) {
      int sy = y * vn / 240;
      if (sy == prev) {
        memcpy(p, p - 240, 240 * 2);
        continue;
      }
      const uint8_t *s = fbv + sy * vn;
      for (int x = 0; x < 240; x++) p[x] = P[s[col[x]]];
      prev = sy;
    }
    bat::draw(batLook, strip, y0, rows);
    tft.writePixels(strip, 240 * rows, true, true);
  }
  tft.endWrite();

  n++;
  if (now - t0 >= 1000) {
    Serial.printf("%lu fps\n", n);
    n = 0;
    t0 += 1000;
  }
}
