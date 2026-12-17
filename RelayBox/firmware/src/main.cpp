// RelayBox firmware: Raspberry Pi Pico + W5x00 Ethernet + 2x MCP23017 (32 relays).
//
// Everything happens on one port (default 8888):
//   UDP  XX0 / XX1 / XX2           relay XX (hex 00-1f) off / on / status; replies the state (0 or 1)
//   UDP  VERSION                   the firmware version, e.g. 2.0.0 (firmware 1.x answers this too)
//   UDP  INFO                      one line: version, MAC, IP, mask, gateway, port, relay states
//   UDP  FIND                      the same line, sent to the broadcast address (finds boxes by broadcast)
//   UDP  SET ip=.. mask=.. gw=.. mac=.. port=..   save and restart on the new settings
//   UDP  REBOOT                    save relay states and restart
//        SET and REBOOT also take to=<MAC>: then only that box acts, and it answers by broadcast, so a
//        box can be reconfigured even when its IP is unknown or unreachable.
//   TCP  FLASH <size> <md5> + image   install new firmware (see flash.cpp), then restart
// USB serial keeps the same XX0 / XX1 / XX2 relay commands. tools/relaybox.py drives all of it.
#include <Arduino.h>
#include <Adafruit_MCP23017.h>
#include <Ethernet_Generic.h>
#include <EthernetUdp.h>
#include <EEPROM.h>
#include "config.h"
#include "flash.h"

#define PIN_CS 17 // W5x00 on SPI0 (SCK 18, MOSI 19, MISO 16)
#define PIN_RST 20

#define LED_PERIOD_MS 500
#define SAVE_PERIOD_MS 600000UL // relay states are written to flash at most every 10 min (and on restart)

Adafruit_MCP23017 mcp1; // relays 0x00-0x0f, I2C 0x27
Adafruit_MCP23017 mcp2; // relays 0x10-0x1f, I2C 0x26
EthernetUDP Udp;
EthernetServer *tcp = nullptr;

DeviceConfig cfg;
uint8_t relays[4];      // one bit per relay, as stored in EEPROM
uint8_t relaysSaved[4]; // what is in EEPROM now
unsigned long ledMs, saveMs;
bool led;

// ---- relays -------------------------------------------------------------------------------------------
void saveRelays()
{
  if (memcmp(relays, relaysSaved, 4) == 0)
    return;
  for (int i = 0; i < 4; i++)
    EEPROM.write(EEPROM_PINSTATE_ADDR + i, relays[i]);
  EEPROM.commit();
  memcpy(relaysSaved, relays, 4);
}

// action 0 = off, 1 = on, 2 = status. Returns the relay's state read back from the MCP23017.
int relay(int n, int action)
{
  Adafruit_MCP23017 &mcp = (n < 16) ? mcp1 : mcp2;
  int pin = n % 16;
  if (action == 0 || action == 1)
    mcp.digitalWrite(pin, action);
  int state = mcp.digitalRead(pin);
  if (action != 2)
    relays[n / 8] = (relays[n / 8] & ~(1 << (n % 8))) | (state << (n % 8));
  return state;
}

// "XXa": XX = relay in hex (00-1f), a = 0 off / 1 on / 2 status. Returns -1 if it is not one.
int relayCommand(const char *s)
{
  if (!isxdigit(s[0]) || !isxdigit(s[1]) || s[2] < '0' || s[2] > '2')
    return -1;
  char hex[3] = {s[0], s[1], '\0'};
  return relay(strtol(hex, nullptr, 16) % 32, s[2] - '0');
}

void restart()
{
  saveRelays();
  Serial.println("Restarting");
  Serial.flush();
  delay(100);
  rp2040.reboot();
}

// ---- network commands -----------------------------------------------------------------------------------
struct StringPrint : Print // collects printed text into a String
{
  String &s;
  explicit StringPrint(String &str) : s(str) {}
  size_t write(uint8_t c) override
  {
    s += (char)c;
    return 1;
  }
};

void info(Print &out)
{
  out.print("RelayBox " FW_VERSION " mac=");
  printMac(out, cfg.mac);
  out.print(" ip=");
  printIp(out, cfg.ip);
  out.print(" mask=");
  printIp(out, cfg.net.netmask);
  out.print(" gw=");
  printIp(out, cfg.net.gateway);
  out.print(" port=");
  out.print(cfg.net.udpPort);
  char hex[10];
  snprintf(hex, sizeof(hex), "%02X%02X%02X%02X", relays[3], relays[2], relays[1], relays[0]);
  out.print(" relays=");
  out.print(hex);
}

// Applies key=value pairs to a copy of the settings; only if every one is valid does it become current.
bool applySettings(char *args, DeviceConfig &c, String &err)
{
  char *save;
  for (char *kv = strtok_r(args, " ", &save); kv; kv = strtok_r(nullptr, " ", &save))
  {
    char *eq = strchr(kv, '=');
    if (!eq)
    {
      err = String("expected key=value: ") + kv;
      return false;
    }
    *eq = '\0';
    const char *k = kv, *v = eq + 1;
    bool ok;
    if (!strcasecmp(k, "to"))
      ok = true; // handled by the caller
    else if (!strcasecmp(k, "ip"))
    {
      uint8_t ip[4];
      ok = parseIp(v, ip) && (ip[0] | ip[1] | ip[2] | ip[3]) && (ip[0] & ip[1] & ip[2] & ip[3]) != 0xFF;
      if (ok)
        memcpy(c.ip, ip, 4);
    }
    else if (!strcasecmp(k, "mask"))
      ok = parseIp(v, c.net.netmask);
    else if (!strcasecmp(k, "gw"))
      ok = parseIp(v, c.net.gateway);
    else if (!strcasecmp(k, "mac"))
      ok = parseMac(v, c.mac);
    else if (!strcasecmp(k, "port"))
    {
      long p = strtol(v, nullptr, 10);
      ok = p > 0 && p <= 65535;
      if (ok)
        c.net.udpPort = p;
    }
    else
    {
      err = String("unknown setting ") + k;
      return false;
    }
    if (!ok)
    {
      err = String("invalid ") + k;
      return false;
    }
  }
  return true;
}

// to=<MAC> in the arguments: true if it names another box (so this one ignores the command)
bool addressedElsewhere(const char *args, bool &addressed)
{
  const char *p = args;
  while (*p && strncasecmp(p, "to=", 3) != 0)
    p++;
  if (!*p)
    p = nullptr;
  addressed = p != nullptr;
  if (!p)
    return false;
  char mac[18];
  size_t n = strcspn(p + 3, " ");
  if (n >= sizeof(mac))
    return true;
  memcpy(mac, p + 3, n);
  mac[n] = '\0';
  uint8_t m[6];
  return !parseMac(mac, m) || memcmp(m, cfg.mac, 6) != 0;
}

void reply(IPAddress ip, uint16_t port, const String &text)
{
  Udp.beginPacket(ip, port);
  Udp.print(text);
  Udp.endPacket();
}

void pollUdp()
{
  if (!Udp.parsePacket())
    return;
  char pkt[160];
  int len = Udp.read(pkt, sizeof(pkt) - 1);
  if (len <= 0)
    return;
  pkt[len] = '\0';
  while (len > 0 && isspace(pkt[len - 1]))
    pkt[--len] = '\0';
  IPAddress from = Udp.remoteIP();
  uint16_t port = Udp.remotePort();
  const IPAddress broadcast(255, 255, 255, 255);

  int state = len >= 3 ? relayCommand(pkt) : -1; // the legacy relay protocol, unchanged
  if (state >= 0)
  {
    reply(from, port, String(state));
    return;
  }

  char *args = strchr(pkt, ' ');
  if (args)
    *args++ = '\0';
  else
    args = pkt + len;
  bool addressed;
  if (addressedElsewhere(args, addressed))
    return;
  IPAddress to = addressed ? broadcast : from;

  if (!strcasecmp(pkt, "VERSION"))
    reply(to, port, FW_VERSION);
  else if (!strcasecmp(pkt, "INFO") || !strcasecmp(pkt, "FIND"))
  {
    String s;
    StringPrint sp(s);
    info(sp);
    if (!strcasecmp(pkt, "FIND"))
    {
      delay(cfg.mac[5] % 40); // many boxes answering one broadcast: spread the replies a little
      to = broadcast;
    }
    reply(to, port, s);
  }
  else if (!strcasecmp(pkt, "SET"))
  {
    DeviceConfig next = cfg;
    String err;
    if (!*args)
      err = "nothing to set (ip=, mask=, gw=, mac=, port=)";
    if (!*args || !applySettings(args, next, err))
    {
      reply(to, port, "ERR " + err);
      return;
    }
    cfg = next;
    configSave(cfg);
    reply(to, port, "OK restarting");
    restart();
  }
  else if (!strcasecmp(pkt, "REBOOT"))
  {
    reply(to, port, "OK restarting");
    restart();
  }
  else
    reply(to, port, "ERR unknown command (VERSION, INFO, FIND, SET, REBOOT, or XX0/XX1/XX2)");
}

void pollTcp()
{
  EthernetClient c = tcp->available();
  if (!c)
    return;
  Serial.println("Firmware upload");
  bool staged = receiveFirmware(c);
  c.flush();
  delay(50);
  c.stop();
  if (staged)
  {
    Serial.println("Firmware staged, it is installed while restarting");
    restart();
  }
}

// ---- serial: relay commands only --------------------------------------------------------------------
void pollSerial()
{
  static char cmd[3];
  static int n = 0;
  while (Serial.available() > 0)
  {
    char ch = Serial.read();
    if (isspace(ch))
      continue;
    cmd[n++] = ch;
    if (n == 3)
    {
      n = 0;
      int r = relayCommand(cmd);
      if (r >= 0)
        Serial.print(r);
    }
  }
}

// ---- setup / loop -------------------------------------------------------------------------------------
void setup()
{
  Serial.begin(115200);
  EEPROM.begin(EEPROM_SIZE);
  pinMode(LED_BUILTIN, OUTPUT);

  configLoad(cfg);
  if (configApplyUsbSettings(cfg))
    Serial.println("Network settings from USB flashing applied");
  for (int i = 0; i < 4; i++)
    relays[i] = relaysSaved[i] = EEPROM.read(EEPROM_PINSTATE_ADDR + i);

  // restore the saved relay states. Load the output latches while the pins are still inputs, then
  // switch them to outputs: OLAT is 0 after reset, and a relay input driven LOW energises the relay.
  mcp1.begin(7);
  mcp2.begin(6);
  mcp1.writeGPIOAB(relays[0] | (relays[1] << 8));
  mcp2.writeGPIOAB(relays[2] | (relays[3] << 8));
  for (int i = 0; i < 16; i++)
  {
    mcp1.pinMode(i, OUTPUT);
    mcp2.pinMode(i, OUTPUT);
    delay(1);
  }

  Ethernet.init(PIN_CS);
  Ethernet.setRstPin(PIN_RST);
  Ethernet.hardreset();
  IPAddress ip(cfg.ip), gw(cfg.net.gateway), mask(cfg.net.netmask);
  Ethernet.begin(cfg.mac, ip, gw, gw, mask);
  Udp.begin(cfg.net.udpPort);
  tcp = new EthernetServer(cfg.net.udpPort);
  tcp->begin();

  info(Serial);
  Serial.println();
  ledMs = saveMs = millis();
}

void loop()
{
  pollSerial();
  pollUdp();
  pollTcp();

  if (millis() - ledMs > LED_PERIOD_MS)
  {
    ledMs = millis();
    digitalWrite(LED_BUILTIN, led = !led);
  }
  if (millis() - saveMs > SAVE_PERIOD_MS)
  {
    saveMs = millis();
    saveRelays();
  }
}
