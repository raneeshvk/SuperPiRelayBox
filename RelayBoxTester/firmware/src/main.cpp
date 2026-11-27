// RelayBox Tester firmware
//
// Hardware: Waveshare RP2350-ETH (CH9120 UART-to-Ethernet), 2x MCP23017, 1.9" ST7789 LCD,
// buzzer, 3 buttons, Li-ion battery. The tester's DRC16-70S mates with the RelayBox DRC16-70P:
// all 32 COM pins are tied to GND in the tester, and the 32 NO pins are read by the MCP23017
// inputs (pull-ups on). A closed relay pulls its NO pin LOW.
//
// Test: the tester drives the RelayBox over UDP with its legacy protocol ("XX0"/"XX1"/"XX2",
// XX = relay 00-1f) and checks that each commanded relay closes exactly its own COM-NO circuit.

#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <EEPROM.h>
#include <Adafruit_MCP23X17.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include "pins.h"
#include "ch9120.h"

#ifndef FW_VERSION
#define FW_VERSION "dev"
#endif

static const int NRELAY = 32;
static const uint32_t SETTLE_MS = 80;     // relay operate + bounce + network latency
static const uint16_t TESTER_LOCAL_PORT = 8890;
static const uint16_t BOX_PORT = 8888;        // RelayBox UDP control port (fixed)

// ---------------------------------------------------------------- settings (flash)
struct Settings
{
  uint32_t magic;
  uint8_t boxIp[4];
  uint16_t boxPort;
  uint8_t cfgIp[4];     // what the CH9120 was last configured for (avoids rewriting its EEPROM)
  uint16_t cfgPort;
};
static const uint32_t SETTINGS_MAGIC = 0x52425431; // "RBT1"
static Settings settings;

static void loadSettings()
{
  EEPROM.get(0, settings);
  if (settings.magic != SETTINGS_MAGIC)
  {
    settings = Settings{SETTINGS_MAGIC, {192, 168, 0, 10}, BOX_PORT, {0, 0, 0, 0}, 0};
  }
  settings.boxPort = BOX_PORT; // the port is fixed; only the address is entered
}

static void saveSettings()
{
  EEPROM.put(0, settings);
  EEPROM.commit();
}

// ---------------------------------------------------------------- hardware objects
static Adafruit_ST7789 tft(&SPI, PIN_LCD_CS, PIN_LCD_DC, PIN_LCD_RST);
static Adafruit_MCP23X17 mcpA, mcpB;
static bool mcpOk[2] = {false, false};
static CH9120 eth;

// ---------------------------------------------------------------- buzzer
static void beep(uint16_t ms)
{
  digitalWrite(PIN_BUZZER, HIGH);
  delay(ms);
  digitalWrite(PIN_BUZZER, LOW);
}
static void beepPass() { beep(80); delay(80); beep(80); }
static void beepAlarm()
{
  for (int i = 0; i < 3; i++)
  {
    beep(400);
    delay(150);
  }
}

// ---------------------------------------------------------------- battery
// The ADC's reference is the 3.3 V rail. On the carrier PCB it comes from the module's LDO, fed from the
// battery through a diode, so it drops below 3.3 V when the battery is under ~3.7 V. Measuring the 2.048 V
// reference on GP28 gives the real rail voltage; without it a falling battery would read as rising.
static float adcSupplyVolts()
{
  uint32_t sum = 0;
  for (int i = 0; i < 16; i++)
    sum += analogRead(PIN_VREF_ADC);
  float raw = sum / 16.0f;
  if (raw > 2000.0f && raw < 3500.0f) // plausible: rail between 2.4 and 4.2 V
    return VREF_VOLTS * 4095.0f / raw;
  return 3.3f; // reference missing or not fitted: assume the nominal rail
}
static float batteryVolts()
{
  float vdd = adcSupplyVolts();
  uint32_t sum = 0;
  for (int i = 0; i < 16; i++)
    sum += analogRead(PIN_BAT_ADC);
  return (sum / 16.0f) * vdd / 4095.0f * 2.0f; // 100k/100k divider
}
static int batteryPercent(float v)
{
  static const float tbl[][2] = {{4.20f, 100}, {4.00f, 85}, {3.90f, 72}, {3.80f, 58}, {3.70f, 42},
                                 {3.60f, 25}, {3.50f, 12}, {3.40f, 5}, {3.30f, 0}};
  if (v >= tbl[0][0])
    return 100;
  for (size_t i = 1; i < sizeof(tbl) / sizeof(tbl[0]); i++)
    if (v >= tbl[i][0])
      return int(tbl[i][1] + (v - tbl[i][0]) / (tbl[i - 1][0] - tbl[i][0]) * (tbl[i - 1][1] - tbl[i][1]));
  return 0;
}

// ---------------------------------------------------------------- buttons
// UP:    press = digit +1, hold = repeat.
// NEXT:  short press (released within 500 ms) = next digit, hold = digit -1 (repeats).
// START: press.
enum Btn
{
  BTN_NONE,
  BTN_UP,
  BTN_UP_REPEAT,
  BTN_DOWN_REPEAT,
  BTN_NEXT,
  BTN_START
};

static const uint32_t HOLD_MS = 500;
static const uint32_t REPEAT_MS = 250; // digits only go 0-9, so a steady, readable repeat rate

static Btn readButton()
{
  static uint32_t upSince = 0, upLast = 0, nextSince = 0, nextLast = 0;
  static bool nextRepeated = false, startWas = false;
  bool up = digitalRead(PIN_BTN_UP) == LOW;
  bool nx = digitalRead(PIN_BTN_NEXT) == LOW;
  bool st = digitalRead(PIN_BTN_START) == LOW;
  uint32_t now = millis();
  Btn b = BTN_NONE;

  if (up)
  {
    if (!upSince)
    {
      upSince = upLast = now;
      b = BTN_UP;
    }
    else if (now - upSince > HOLD_MS && now - upLast > REPEAT_MS)
    {
      upLast = now;
      b = BTN_UP_REPEAT;
    }
  }
  else
    upSince = 0;

  if (nx)
  {
    if (!nextSince)
    {
      nextSince = nextLast = now;
      nextRepeated = false;
    }
    else if (now - nextSince > HOLD_MS && (!nextRepeated || now - nextLast > REPEAT_MS))
    {
      nextLast = now;
      nextRepeated = true;
      b = BTN_DOWN_REPEAT;
    }
  }
  else if (nextSince)
  {
    if (!nextRepeated && now - nextSince > 20) // released before the hold time: a normal press
      b = BTN_NEXT;
    nextSince = 0;
  }

  if (st && !startWas)
    b = BTN_START;
  startWas = st;
  if (b == BTN_UP || b == BTN_NEXT || b == BTN_START)
    delay(15); // debounce
  return b;
}

// ---------------------------------------------------------------- LCD helpers (320x170 landscape)
static const uint16_t C_BG = ST77XX_BLACK, C_FG = ST77XX_WHITE;
static const uint16_t C_OK = 0x07E0, C_FAIL = 0xF800, C_WARN = 0xFD20, C_STUCK = 0xF81F, C_IDLE = 0x4208,
                      C_ACCENT = 0x05FF;

static void header(const char *title)
{
  tft.fillRect(0, 0, 320, 20, 0x10A2);
  tft.setTextSize(1);
  tft.setTextColor(C_FG, 0x10A2);
  tft.setCursor(4, 6);
  tft.print(title);
  float v = batteryVolts();
  int pct = batteryPercent(v);
  uint16_t col = pct > 30 ? C_OK : pct > 10 ? C_WARN : C_FAIL;
  tft.drawRect(282, 5, 30, 11, C_FG);
  tft.fillRect(312, 8, 3, 5, C_FG);
  tft.fillRect(284, 7, (26 * pct) / 100, 7, col);
  tft.setCursor(250, 6);
  tft.printf("%3d%%", pct);
}

static void centerText(const char *s, int y, uint8_t size, uint16_t col)
{
  int16_t x1, y1;
  uint16_t w, h;
  tft.setTextSize(size);
  tft.getTextBounds(s, 0, 0, &x1, &y1, &w, &h);
  tft.setTextColor(col, C_BG);
  tft.setCursor((320 - w) / 2, y);
  tft.print(s);
}

static void message(const char *title, const char *l1, const char *l2 = "", uint16_t col = C_FG)
{
  tft.fillScreen(C_BG);
  header(title);
  centerText(l1, 60, 2, col);
  centerText(l2, 100, 1, C_FG);
}

// ---------------------------------------------------------------- IP entry screen
// Digit-by-digit editing of the address "192.168.000.010" (12 digits). The UDP port is fixed (BOX_PORT).
static const int NDIGITS = 12;
static int cursorPos = 0; // digit 0-11, 3 per octet

static void drawIpScreen()
{
  tft.fillScreen(C_BG);
  header("RelayBox Tester " FW_VERSION);
  tft.setTextSize(1);
  tft.setTextColor(C_FG, C_BG);
  tft.setCursor(8, 32);
  tft.print("RelayBox IP address:");

  char text[20];
  snprintf(text, sizeof(text), "%03u.%03u.%03u.%03u", settings.boxIp[0], settings.boxIp[1], settings.boxIp[2],
           settings.boxIp[3]);
  const int CW = 19; // character cell at text size 3 is 18 px; 1 px spacing keeps the cursor clear
  int x0 = (320 - int(strlen(text)) * CW) / 2, y = 56;
  int digit = 0;
  tft.setTextSize(3);
  for (int i = 0; text[i]; i++)
  {
    bool isDigit = text[i] != '.';
    bool sel = isDigit && digit == cursorPos;
    int x = x0 + i * CW;
    if (sel)
      tft.fillRect(x - 1, y - 3, CW, 28, C_ACCENT);
    tft.setTextColor(sel ? C_BG : (isDigit ? C_FG : C_IDLE), sel ? C_ACCENT : C_BG);
    tft.setCursor(x, y);
    tft.print(text[i]);
    if (isDigit)
      digit++;
  }
  tft.setTextSize(1);
  tft.setTextColor(C_IDLE, C_BG);
  tft.setCursor(x0, 90);
  tft.printf("UDP port %u", BOX_PORT);

  tft.setCursor(8, 112);
  tft.print("UP: digit +1 (hold = repeat)");
  tft.setCursor(8, 124);
  tft.print("NEXT: next digit (hold = digit -1)");
  tft.setCursor(8, 136);
  tft.print("START: connect and run the test");
  tft.setCursor(8, 150);
  tft.print("Connect the DRC16 cable and the Ethernet cable first.");
}

// An edited IP is saved to flash once the buttons have been idle for this long (one flash write per
// edit instead of one per keypress; EEPROM.commit() also skips the write if nothing changed).
static const uint32_t SAVE_DELAY_MS = 2000;
static uint32_t lastEditMs = 0;
static bool ipEdited = false;

// step = +1 / -1 on the digit under the cursor; digits wrap 9 <-> 0, address numbers are capped at 255
static void bumpDigit(int step)
{
  ipEdited = true;
  lastEditMs = millis();
  static const int POW10[] = {1, 10, 100};
  uint8_t &octet = settings.boxIp[cursorPos / 3];
  int p = POW10[2 - cursorPos % 3];
  int d = (octet / p) % 10;
  int nd = (d + step + 10) % 10;
  int nv = octet + (nd - d) * p;
  octet = uint8_t(nv > 255 ? 255 : nv);
}

// ---------------------------------------------------------------- RelayBox protocol
static bool boxPing(char *ver, size_t verMax)
{
  for (int attempt = 0; attempt < 3; attempt++)
  {
    size_t n = eth.transact("VERSION\n", 8, ver, verMax, 500, 30);
    if (n)
    {
      while (n && (ver[n - 1] == '\r' || ver[n - 1] == '\n'))
        ver[--n] = '\0';
      return true;
    }
  }
  return false;
}

// op: '0', '1' (set pin level) or '2' (status). Returns the pin level the box reports, or -1.
static int boxRelay(int relay, char op)
{
  char tx[4], rx[16];
  snprintf(tx, sizeof(tx), "%02x%c", relay, op);
  for (int attempt = 0; attempt < 3; attempt++)
  {
    size_t n = eth.transact(tx, 3, rx, sizeof(rx), 250, 15);
    if (n && (rx[0] == '0' || rx[0] == '1'))
      return rx[0] - '0';
  }
  return -1;
}

// ---------------------------------------------------------------- tester inputs
// bit (n-1) set = NO pin of relay n is pulled LOW (COM-NO circuit closed)
static uint32_t readClosed()
{
  uint32_t a = mcpOk[0] ? mcpA.readGPIOAB() : 0xFFFF;
  uint32_t b = mcpOk[1] ? mcpB.readGPIOAB() : 0xFFFF;
  return ~((b << 16) | a);
}
static uint32_t readClosedStable()
{
  uint32_t v1 = readClosed();
  delay(5);
  uint32_t v2 = readClosed();
  return v1 & v2;
}

// ---------------------------------------------------------------- test
enum Result : uint8_t
{
  R_UNTESTED,
  R_OK,
  R_OPEN,      // commanded closed, its circuit stayed open and nothing else closed
  R_MISWIRED,  // commanded closed, a different circuit closed instead
  R_SHORT,     // its circuit closed but other circuits closed too
  R_STUCK,     // circuit closed while the relay was commanded open
  R_NOREPLY    // RelayBox did not answer the command
};
static const char *resultName(Result r)
{
  switch (r)
  {
  case R_OK: return "OK";
  case R_OPEN: return "NO CONTACT";
  case R_MISWIRED: return "MISWIRED";
  case R_SHORT: return "SHORTED";
  case R_STUCK: return "STUCK CLOSED";
  case R_NOREPLY: return "NO REPLY";
  default: return "-";
  }
}
static uint16_t resultColor(Result r)
{
  switch (r)
  {
  case R_OK: return C_OK;
  case R_OPEN: return C_FAIL;
  case R_MISWIRED: return C_WARN;
  case R_SHORT: return C_WARN;
  case R_STUCK: return C_STUCK;
  case R_NOREPLY: return C_FAIL;
  default: return C_IDLE;
  }
}

static Result results[NRELAY];
static uint32_t seenWhenClosed[NRELAY]; // circuits that closed when relay n was commanded closed
static char closeCmd = '0';             // command that closes a relay (active-low boxes use '0')
static char boxVersion[32] = "";

static void drawGrid(int highlight = -1)
{
  // 8 columns x 4 rows, R1..R32
  for (int i = 0; i < NRELAY; i++)
  {
    int col = i % 8, row = i / 8;
    int x = 4 + col * 39, y = 26 + row * 28;
    uint16_t c = resultColor(results[i]);
    tft.fillRoundRect(x, y, 36, 24, 3, c);
    if (i == highlight)
      tft.drawRoundRect(x - 1, y - 1, 38, 26, 3, C_FG);
    tft.setTextSize(1);
    tft.setTextColor(results[i] == R_UNTESTED ? C_FG : C_BG, c);
    char buf[5];
    snprintf(buf, sizeof(buf), "R%d", i + 1);
    tft.setCursor(x + (36 - 6 * strlen(buf)) / 2, y + 8);
    tft.print(buf);
  }
}

static void footer(const char *s, uint16_t col)
{
  tft.fillRect(0, 140, 320, 30, C_BG);
  tft.setTextSize(1);
  tft.setTextColor(col, C_BG);
  tft.setCursor(4, 144);
  tft.print(s);
}

static void listBits(char *out, size_t max, uint32_t bits)
{
  out[0] = '\0';
  for (int m = 0; m < NRELAY; m++)
    if (bits & (1UL << m))
    {
      char t[6];
      snprintf(t, sizeof(t), "%sR%d", out[0] ? "," : "", m + 1);
      strncat(out, t, max - strlen(out) - 1);
    }
}

// Returns true when every relay passed.
static bool runTest()
{
  uint8_t saved[NRELAY];
  for (int i = 0; i < NRELAY; i++)
  {
    results[i] = R_UNTESTED;
    seenWhenClosed[i] = 0;
  }
  tft.fillScreen(C_BG);
  header("Testing...");
  drawGrid();
  footer("Reading RelayBox relay states", C_FG);

  // 1. remember the box's current states so they can be restored afterwards
  for (int i = 0; i < NRELAY; i++)
  {
    int s = boxRelay(i, '2');
    saved[i] = s < 0 ? 1 : s;
    if (s < 0)
      results[i] = R_NOREPLY;
  }

  // 2. find which command closes the contacts: all '0', then all '1'
  footer("Detecting relay polarity", C_FG);
  for (int i = 0; i < NRELAY; i++)
    boxRelay(i, '0');
  delay(SETTLE_MS * 2);
  uint32_t c0 = readClosedStable();
  for (int i = 0; i < NRELAY; i++)
    boxRelay(i, '1');
  delay(SETTLE_MS * 2);
  uint32_t c1 = readClosedStable();
  closeCmd = (__builtin_popcount(c0) > __builtin_popcount(c1)) ? '0' : '1';
  char openCmd = closeCmd == '0' ? '1' : '0';
  Serial.printf("closed with all '0': %08lx, with all '1': %08lx -> close command '%c'\n",
                (unsigned long)c0, (unsigned long)c1, closeCmd);

  // 3. everything open: anything still closed is stuck (welded contact or NO shorted to COM)
  for (int i = 0; i < NRELAY; i++)
    boxRelay(i, openCmd);
  delay(SETTLE_MS * 2);
  uint32_t baseline = readClosedStable();
  for (int i = 0; i < NRELAY; i++)
    if (baseline & (1UL << i))
      results[i] = R_STUCK;
  drawGrid();

  // 4. close one relay at a time
  for (int i = 0; i < NRELAY; i++)
  {
    char msg[48];
    snprintf(msg, sizeof(msg), "Relay R%d (box pin %02x)", i + 1, i);
    footer(msg, C_FG);
    drawGrid(i);
    if (results[i] == R_NOREPLY)
      continue;
    if (boxRelay(i, closeCmd) < 0)
    {
      results[i] = R_NOREPLY;
      continue;
    }
    delay(SETTLE_MS);
    uint32_t on = readClosedStable() & ~baseline;
    boxRelay(i, openCmd);
    delay(SETTLE_MS);
    uint32_t after = readClosedStable();
    seenWhenClosed[i] = on;
    uint32_t mine = 1UL << i;

    if (results[i] == R_STUCK)
      ; // already flagged
    else if (after & mine)
      results[i] = R_STUCK; // did not open again
    else if (on == mine)
      results[i] = R_OK;
    else if (on & mine)
      results[i] = R_SHORT;
    else if (on)
      results[i] = R_MISWIRED;
    else
      results[i] = R_OPEN;
  }

  // 5. restore the box's original states
  footer("Restoring RelayBox relay states", C_FG);
  for (int i = 0; i < NRELAY; i++)
    boxRelay(i, saved[i] ? '1' : '0');

  // serial report
  int pass = 0;
  Serial.printf("\nRelayBox FW %s, close command '%c'\n", boxVersion, closeCmd);
  for (int i = 0; i < NRELAY; i++)
  {
    char seen[128];
    listBits(seen, sizeof(seen), seenWhenClosed[i]);
    Serial.printf("R%-2d  %-12s  closed: %s\n", i + 1, resultName(results[i]), seen[0] ? seen : "-");
    pass += results[i] == R_OK;
  }
  Serial.printf("PASS %d/%d\n", pass, NRELAY);
  return pass == NRELAY;
}

// ---------------------------------------------------------------- results screens
static void drawSummary()
{
  int counts[7] = {0};
  for (int i = 0; i < NRELAY; i++)
    counts[results[i]]++;
  tft.fillScreen(C_BG);
  bool pass = counts[R_OK] == NRELAY;
  char title[48];
  snprintf(title, sizeof(title), "%s  %d/%d OK", pass ? "PASS" : "FAIL", counts[R_OK], NRELAY);
  header(title);
  drawGrid();
  char line[80];
  if (pass)
    snprintf(line, sizeof(line), "All circuits OK. Box FW %s", boxVersion);
  else
    snprintf(line, sizeof(line), "Open:%d Miswired:%d Short:%d Stuck:%d NoReply:%d", counts[R_OPEN],
             counts[R_MISWIRED], counts[R_SHORT], counts[R_STUCK], counts[R_NOREPLY]);
  footer(line, pass ? C_OK : C_FAIL);
  tft.setTextColor(C_IDLE, C_BG);
  tft.setCursor(4, 158);
  tft.print("START: retest  NEXT: details  UP: settings");
}

static int detailIndex = -1;

// shows the next failed relay; returns false when there are none left
static bool drawNextDetail()
{
  for (int k = 0; k < NRELAY; k++)
  {
    detailIndex = (detailIndex + 1) % NRELAY;
    Result r = results[detailIndex];
    if (r == R_OK)
      continue;
    tft.fillScreen(C_BG);
    char title[32];
    snprintf(title, sizeof(title), "R%d: %s", detailIndex + 1, resultName(r));
    header(title);
    drawGrid(detailIndex);
    char seen[128], line[160];
    listBits(seen, sizeof(seen), seenWhenClosed[detailIndex]);
    switch (r)
    {
    case R_OPEN: snprintf(line, sizeof(line), "Commanded closed: COM-NO stayed open"); break;
    case R_MISWIRED: snprintf(line, sizeof(line), "Closed circuit of %s instead", seen); break;
    case R_SHORT: snprintf(line, sizeof(line), "Also closed: %s", seen); break;
    case R_STUCK: snprintf(line, sizeof(line), "Closed while commanded open"); break;
    case R_NOREPLY: snprintf(line, sizeof(line), "No UDP reply for box pin %02x", detailIndex); break;
    default: line[0] = '\0';
    }
    footer(line, resultColor(r));
    tft.setTextColor(C_IDLE, C_BG);
    tft.setCursor(4, 158);
    tft.print("NEXT: next fault   START: retest   UP: summary");
    return true;
  }
  return false;
}

// ---------------------------------------------------------------- connect
static void testerIpFor(const uint8_t box[4], uint8_t out[4])
{
  memcpy(out, box, 4);
  out[3] = box[3] == 254 ? 253 : 254; // tester takes .254 (or .253) in the box's /24 subnet
}

static bool connectBox()
{
  uint8_t mine[4], mask[4] = {255, 255, 255, 0}, gw[4];
  testerIpFor(settings.boxIp, mine);
  memcpy(gw, settings.boxIp, 4);
  gw[3] = 1;
  char l2[64];
  snprintf(l2, sizeof(l2), "Tester %u.%u.%u.%u -> %u.%u.%u.%u:%u", mine[0], mine[1], mine[2], mine[3],
           settings.boxIp[0], settings.boxIp[1], settings.boxIp[2], settings.boxIp[3], settings.boxPort);

  bool needCfg = memcmp(settings.cfgIp, settings.boxIp, 4) != 0 || settings.cfgPort != settings.boxPort;
  for (int pass = 0; pass < 2; pass++)
  {
    if (needCfg)
    {
      message("Ethernet", "Configuring...", l2);
      bool ok = eth.configure(mine, mask, gw, TESTER_LOCAL_PORT, settings.boxIp, settings.boxPort, 115200);
      Serial.printf("CH9120 configure: %s\n", ok ? "ok" : "no ack");
      memcpy(settings.cfgIp, settings.boxIp, 4);
      settings.cfgPort = settings.boxPort;
      saveSettings();
    }
    message("Ethernet", "Contacting RelayBox", l2);
    if (boxPing(boxVersion, sizeof(boxVersion)))
    {
      Serial.printf("RelayBox replied, FW %s\n", boxVersion);
      return true;
    }
    needCfg = true; // retry once with a fresh CH9120 configuration
  }
  return false;
}

// ---------------------------------------------------------------- main
enum Screen
{
  SCR_SETUP,
  SCR_SUMMARY,
  SCR_DETAIL
};
static Screen screen = SCR_SETUP;

static void startTest()
{
  saveSettings();
  ipEdited = false;
  if (!connectBox())
  {
    message("Ethernet", "No reply from RelayBox", "Check cable, IP and port. Any key to return.", C_FAIL);
    beepAlarm();
    while (readButton() == BTN_NONE)
      delay(10);
    screen = SCR_SETUP;
    drawIpScreen();
    return;
  }
  bool pass = runTest();
  drawSummary();
  screen = SCR_SUMMARY;
  if (pass)
    beepPass();
  else
    beepAlarm();
}

void setup()
{
  Serial.begin(115200);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  pinMode(PIN_BTN_UP, INPUT_PULLUP);
  pinMode(PIN_BTN_NEXT, INPUT_PULLUP);
  pinMode(PIN_BTN_START, INPUT_PULLUP);
  analogReadResolution(12);
  EEPROM.begin(256);
  loadSettings();

  SPI.setSCK(PIN_LCD_SCK);
  SPI.setTX(PIN_LCD_MOSI);
  pinMode(PIN_LCD_BL, OUTPUT);
  digitalWrite(PIN_LCD_BL, HIGH);
  tft.init(170, 320);
  tft.setRotation(1); // 320x170 landscape
  tft.fillScreen(C_BG);

  Wire.setSDA(PIN_I2C_SDA);
  Wire.setSCL(PIN_I2C_SCL);
  Wire.begin();
  Wire.setClock(400000);
  mcpOk[0] = mcpA.begin_I2C(MCP_ADDR_A, &Wire);
  mcpOk[1] = mcpB.begin_I2C(MCP_ADDR_B, &Wire);
  for (uint8_t p = 0; p < 16; p++)
  {
    if (mcpOk[0])
      mcpA.pinMode(p, INPUT_PULLUP);
    if (mcpOk[1])
      mcpB.pinMode(p, INPUT_PULLUP);
  }

  eth.begin();
  beep(40);

  if (!mcpOk[0] || !mcpOk[1])
  {
    char l2[48];
    snprintf(l2, sizeof(l2), "MCP23017 U2 0x%02X:%s  U3 0x%02X:%s", MCP_ADDR_A, mcpOk[0] ? "ok" : "MISSING",
             MCP_ADDR_B, mcpOk[1] ? "ok" : "MISSING");
    message("Self test", "Tester I/O fault", l2, C_FAIL);
    beepAlarm();
    delay(3000);
  }
  if (batteryPercent(batteryVolts()) <= 5)
  {
    message("Battery", "Battery low", "Charge the tester (USB-C)", C_WARN);
    beep(600);
    delay(2000);
  }
  Serial.printf("RelayBox Tester %s\n", FW_VERSION);
  drawIpScreen();
}

void loop()
{
  static uint32_t lastHeader = 0;
  Btn b = readButton();

  switch (screen)
  {
  case SCR_SETUP:
    if (b == BTN_UP || b == BTN_UP_REPEAT)
    {
      bumpDigit(+1);
      drawIpScreen();
    }
    else if (b == BTN_DOWN_REPEAT)
    {
      bumpDigit(-1);
      drawIpScreen();
    }
    else if (b == BTN_NEXT)
    {
      cursorPos = (cursorPos + 1) % NDIGITS;
      drawIpScreen();
    }
    else if (b == BTN_START)
      startTest();
    break;

  case SCR_SUMMARY:
    if (b == BTN_START)
      startTest();
    else if (b == BTN_NEXT)
    {
      detailIndex = -1;
      if (drawNextDetail())
        screen = SCR_DETAIL;
    }
    else if (b == BTN_UP)
    {
      screen = SCR_SETUP;
      drawIpScreen();
    }
    break;

  case SCR_DETAIL:
    if (b == BTN_NEXT)
      drawNextDetail();
    else if (b == BTN_START)
      startTest();
    else if (b == BTN_UP)
    {
      drawSummary();
      screen = SCR_SUMMARY;
    }
    break;
  }

  if (ipEdited && millis() - lastEditMs >= SAVE_DELAY_MS)
  {
    saveSettings();
    ipEdited = false;
  }

  if (millis() - lastHeader > 5000) // keep the battery gauge current
  {
    lastHeader = millis();
    if (screen == SCR_SETUP)
      header("RelayBox Tester " FW_VERSION);
  }
  delay(5);
}
