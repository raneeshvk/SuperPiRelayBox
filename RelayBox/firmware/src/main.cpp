#include <Arduino.h>
#include <Adafruit_MCP23017.h>
#include <Ethernet_Generic.h>
#include <EthernetUdp.h>
#include <sstream>
#include <EEPROM.h>
#include "config.h"
#include "ota.h"

#define SPI_PORT spi0
#define PIN_SCK 18
#define PIN_MOSI 19
#define PIN_MISO 16
#define PIN_CS 17
#define PIN_RST 20

// Yellow SCL <--> GP5 (7)
// Blue SDA <--> GP4 (6)
// Orange Power <--> VBUS (40)
// Green Ground <--> GND (38)

volatile unsigned int msg_milli;
volatile unsigned int pulse_delay = 500;
volatile bool led_state;

volatile unsigned int eeprom_milli;
volatile unsigned int save_delay = 600000; // 10 min
// volatile unsigned int save_delay = 30000; // 30 sec for testing

unsigned long ota_milli;
unsigned long ota_next_delay; // first check is staggered per box, see setup()

Adafruit_MCP23017 mcp1;
Adafruit_MCP23017 mcp2;

EthernetUDP Udp;

DeviceConfig cfg;
byte pinstate[4] = {0, 0, 0, 0};
byte pinstate2[4] = {0, 0, 0, 0};

byte udpStat = 0;

char lineBuf[128];
size_t lineLen = 0;

// Actions that must run after the command's reply has been sent
enum PendingAction
{
  ACT_NONE,
  ACT_REBOOT,
  ACT_OTA_CHECK,
  ACT_OTA_FORCE
};
PendingAction pending = ACT_NONE;
IPAddress otaReplyIp;
uint16_t otaReplyPort = 0;

void readpinstate(uint8_t *add, uint8_t len)
{
  int start_address = EEPROM_PINSTATE_ADDR;
  for (int i = start_address; i < (start_address + len); i++)
  {
    add[i - start_address] = EEPROM.read(i);
  }
}

void writepinstate(uint8_t *add, uint8_t len)
{
  int start_address = EEPROM_PINSTATE_ADDR;
  for (int i = start_address; i < (start_address + len); i++)
  {
    EEPROM.write(i, add[i - start_address]);
  }
  EEPROM.commit();
}

void updatepinstate(uint8_t *add, int pin, byte data)
{
  byte mask = 1 << (pin % 8);

  if ((pin / 8) == 0)
  {
    add[0] = (add[0] & ~mask) | (data << (pin % 8));
  }
  else if ((pin / 8) == 1)
  {
    add[1] = (add[1] & ~mask) | (data << (pin % 8));
  }
  else if ((pin / 8) == 2)
  {
    add[2] = (add[2] & ~mask) | (data << (pin % 8));
  }
  else if ((pin / 8) == 3)
  {
    add[3] = (add[3] & ~mask) | (data << (pin % 8));
  }
}

byte dWrite(int pin, byte data)
{
  byte ret = 0xFF;
  if ((pin >= 0 && pin < 16))
  {
    if (data == HIGH)
    {
      mcp1.digitalWrite(pin, HIGH);
      ret = mcp1.digitalRead(pin);
      updatepinstate(pinstate, pin, ret);
    }
    if (data == LOW)
    {
      mcp1.digitalWrite(pin, LOW);
      ret = mcp1.digitalRead(pin);
      updatepinstate(pinstate, pin, ret);
    }
    if (data == 2)
    {
      ret = mcp1.digitalRead(pin);
    }
  }
  else
  {
    pin = pin % 16;
    if (data == HIGH)
    {
      mcp2.digitalWrite(pin, HIGH);
      ret = mcp2.digitalRead(pin);
      updatepinstate(pinstate, pin + 16, ret);
    }
    if (data == LOW)
    {
      mcp2.digitalWrite(pin, LOW);
      ret = mcp2.digitalRead(pin);
      updatepinstate(pinstate, pin + 16, ret);
    }
    if (data == 2)
    {
      ret = mcp2.digitalRead(pin);
    }
  }

  return ret;
}

// Persist relay state and restart (used by REBOOT and after an OTA download)
void saveAndReboot()
{
  writepinstate(pinstate, 4);
  Serial.println("Restart now...");
  Serial.flush();
  delay(100);
  rp2040.reboot();
  while (1)
  {
  }
}

// Legacy 3-char relay commands: <pin hex 2 chars><'0' off | '1' on | '2' status>
// Returns the relay state, or -1 if it is not a relay command.
int legacyRelay(const char *cmd)
{
  char hexstring[3] = {cmd[0], cmd[1], '\0'};
  int pin = (int)strtol(hexstring, NULL, 16);
  pin = pin % 32;

  switch (cmd[2])
  {
  case '0':
    return dWrite(pin, LOW);
  case '1':
    return dWrite(pin, HIGH);
  case '2':
    return dWrite(pin, 2); // Status
  }
  return -1;
}

// Legacy 'XX9' over serial: pick one of 16 preset addresses
// (MAC 00:0A:75:EF:FE:E0+XX, IP 192.168.0.10+XX). Kept for existing procedures;
// SET MAC / SET IP allow any address.
void legacyPreset(int index)
{
  const uint8_t mac[6] = {0x00, 0x0A, 0x75, 0xEF, 0xFE, (uint8_t)(0xE0 + index)};
  const uint8_t ip[4] = {192, 168, 0, (uint8_t)(10 + index)};
  memcpy(cfg.mac, mac, 6);
  memcpy(cfg.ip, ip, 4);
  configSave(cfg);
  Serial.print("New IP address set => ");
  printIp(Serial, cfg.ip);
  Serial.println();
  Serial.print("New MAC address set => ");
  printMac(Serial, cfg.mac);
  Serial.println();
  saveAndReboot();
}

void printHelp(Print &out)
{
  out.println("Commands (end with newline, case-insensitive):");
  out.println("  SHOW                      current settings");
  out.println("  SET MAC aa:bb:cc:dd:ee:ff");
  out.println("  SET IP a.b.c.d");
  out.println("  SET MASK a.b.c.d");
  out.println("  SET GW a.b.c.d");
  out.println("  SET DNS a.b.c.d");
  out.println("  SET PORT n                UDP control port");
  out.println("  SET OTAURL http://server[:port]/path/manifest.txt");
  out.println("  SET OTAURL NONE           disable OTA");
  out.println("  SET OTAINT minutes        auto-check interval, 0 = off");
  out.println("  SAVE                      write settings to flash");
  out.println("  REBOOT                    restart (applies network settings)");
  out.println("  OTA CHECK                 update if the server has a newer version");
  out.println("  OTA FORCE                 update even if the version is not newer");
  out.println("  VERSION");
  out.println("Relay: XX0 off, XX1 on, XX2 status (XX = pin 00-1f)");
}

void handleSet(const char *key, const char *val, Print &out)
{
  bool ok = false;
  if (strcmp(key, "MAC") == 0)
    ok = parseMac(val, cfg.mac);
  else if (strcmp(key, "IP") == 0)
  {
    uint8_t ip[4];
    ok = parseIp(val, ip) && !(ip[0] == 0 && ip[1] == 0 && ip[2] == 0 && ip[3] == 0) &&
         !(ip[0] == 255 && ip[1] == 255 && ip[2] == 255 && ip[3] == 255);
    if (ok)
      memcpy(cfg.ip, ip, 4);
  }
  else if (strcmp(key, "MASK") == 0)
    ok = parseIp(val, cfg.net.netmask);
  else if (strcmp(key, "GW") == 0)
    ok = parseIp(val, cfg.net.gateway);
  else if (strcmp(key, "DNS") == 0)
    ok = parseIp(val, cfg.net.dns);
  else if (strcmp(key, "PORT") == 0)
  {
    long v = strtol(val, NULL, 10);
    ok = v > 0 && v <= 65535;
    if (ok)
      cfg.net.udpPort = v;
  }
  else if (strcmp(key, "OTAURL") == 0)
  {
    if (strcasecmp(val, "NONE") == 0)
    {
      cfg.net.otaHost[0] = '\0';
      ok = true;
    }
    else
      ok = parseOtaUrl(val, cfg.net);
  }
  else if (strcmp(key, "OTAINT") == 0)
  {
    long v = strtol(val, NULL, 10);
    ok = v >= 0 && v <= 65535;
    if (ok)
    {
      cfg.net.otaIntervalMin = v;
      ota_milli = millis();
      ota_next_delay = (unsigned long)v * 60000UL;
    }
  }
  else
  {
    out.print("ERR unknown setting ");
    out.println(key);
    return;
  }

  if (ok)
    out.println("OK (SAVE to keep; network changes apply after REBOOT)");
  else
    out.println("ERR invalid value");
}

void handleCommand(char *line, Print &out)
{
  char *save;
  char *verb = strtok_r(line, " \t", &save);
  char *arg1 = strtok_r(nullptr, " \t", &save);
  char *arg2 = strtok_r(nullptr, " \t", &save);
  if (!verb)
    return;
  for (char *p = verb; *p; p++)
    *p = toupper(*p);
  if (arg1)
    for (char *p = arg1; *p; p++)
      *p = toupper(*p);

  if (strcmp(verb, "HELP") == 0)
    printHelp(out);
  else if (strcmp(verb, "SHOW") == 0)
  {
    out.println("FW      = " FW_VERSION);
    configPrint(cfg, out);
  }
  else if (strcmp(verb, "VERSION") == 0)
    out.println(FW_VERSION);
  else if (strcmp(verb, "SET") == 0 && arg1 && arg2)
    handleSet(arg1, arg2, out);
  else if (strcmp(verb, "SAVE") == 0)
  {
    configSave(cfg);
    out.println("OK saved");
  }
  else if (strcmp(verb, "REBOOT") == 0)
  {
    out.println("OK rebooting");
    pending = ACT_REBOOT;
  }
  else if (strcmp(verb, "OTA") == 0 && arg1 && (strcmp(arg1, "CHECK") == 0 || strcmp(arg1, "FORCE") == 0))
  {
    if (udpStat != 1)
    {
      out.println("ERR network not running");
      return;
    }
    out.println("OK OTA started");
    pending = (strcmp(arg1, "FORCE") == 0) ? ACT_OTA_FORCE : ACT_OTA_CHECK;
  }
  else
    out.println("ERR unknown command, send HELP");
}

void runOta(bool force)
{
  OtaResult res = otaCheckAndUpdate(cfg.net, cfg.mac, force, Serial);

  if (otaReplyPort != 0)
  {
    Udp.beginPacket(otaReplyIp, otaReplyPort);
    Udp.print(res == OTA_STAGED ? "OTA staged, rebooting" : res == OTA_NO_UPDATE ? "OTA up to date"
                                                                                 : "OTA failed");
    Udp.endPacket();
    otaReplyPort = 0;
  }
  if (res == OTA_STAGED)
  {
    saveAndReboot();
  }
}

void pollSerial()
{
  while (Serial.available() > 0)
  {
    int c = Serial.peek();

    // A hex digit at the start of a line is a legacy fixed 3-char command
    // (no newline); text commands all start with a non-hex letter.
    if (lineLen == 0 && isxdigit(c))
    {
      char ab[3];
      if (Serial.readBytes(ab, 3) != 3)
        return;
      if (ab[2] == '9')
      {
        char hexstring[3] = {ab[0], ab[1], '\0'};
        int pin = (int)strtol(hexstring, NULL, 16) % 32;
        if (pin >= 0 && pin <= 15)
          legacyPreset(pin);
        else
          Serial.print(9);
      }
      else
      {
        int r = legacyRelay(ab);
        if (r >= 0)
          Serial.print(r);
      }
      continue;
    }

    Serial.read();
    if (c == '\r' || c == '\n')
    {
      if (lineLen > 0)
      {
        lineBuf[lineLen] = '\0';
        lineLen = 0;
        handleCommand(lineBuf, Serial);
      }
    }
    else if (lineLen < sizeof(lineBuf) - 1)
    {
      lineBuf[lineLen++] = c;
    }
  }
}

void pollUdp()
{
  if (!Udp.parsePacket())
    return;

  char pkt[128];
  int len = Udp.read(pkt, sizeof(pkt) - 1);
  if (len <= 0)
    return;
  pkt[len] = '\0';

  if (isxdigit(pkt[0]))
  {
    if (len < 3)
      return;
    if (pkt[2] == '9')
    {
      Udp.beginPacket(Udp.remoteIP(), Udp.remotePort());
      std::string res = std::to_string(9); // Status
      Udp.write(res.c_str());
      Udp.endPacket();
      EEPROM.commit();
      return;
    }
    int r = legacyRelay(pkt);
    if (r >= 0)
    {
      Udp.beginPacket(Udp.remoteIP(), Udp.remotePort());
      std::string res = std::to_string(r);
      Udp.write(res.c_str());
      Udp.endPacket();
    }
    return;
  }

  while (len > 0 && (pkt[len - 1] == '\r' || pkt[len - 1] == '\n'))
    pkt[--len] = '\0';

  IPAddress rip = Udp.remoteIP();
  uint16_t rport = Udp.remotePort();
  Udp.beginPacket(rip, rport);
  handleCommand(pkt, Udp);
  Udp.endPacket();

  if (pending == ACT_OTA_CHECK || pending == ACT_OTA_FORCE)
  {
    otaReplyIp = rip;
    otaReplyPort = rport;
  }
}

void setup()
{
  Serial.begin(115200);
  // while (!Serial)
  // {
  // }

  EEPROM.begin(EEPROM_SIZE);

  mcp1.begin(7); // use address 0x27
  mcp2.begin(6); // use address 0x26

  pinMode(LED_BUILTIN, OUTPUT);
  led_state = true;
  digitalWrite(LED_BUILTIN, led_state);
  msg_milli = millis();
  eeprom_milli = millis();

  configLoad(cfg);
  readpinstate(pinstate, 4);

  for (int i = 0; i < 16; i++)
  {
    mcp1.pinMode(i, OUTPUT);
    mcp1.digitalWrite(i, HIGH);
    mcp2.pinMode(i, OUTPUT);
    mcp2.digitalWrite(i, HIGH);

    if ((i / 8) == 0)
    {
      uint8_t data = ((pinstate[0] >> (i % 8)) & 0x01);
      mcp1.digitalWrite(i, data);
      data = ((pinstate[2] >> (i % 8)) & 0x01);
      mcp2.digitalWrite(i, data);
    }
    else
    {
      uint8_t data = ((pinstate[1] >> (i % 8)) & 0x01);
      mcp1.digitalWrite(i, data);
      data = ((pinstate[3] >> (i % 8)) & 0x01);
      mcp2.digitalWrite(i, data);
    }
    delay(1);
  }

  Serial.println("Relay box firmware " FW_VERSION);
  Serial.print("Current pin state => ");
  Serial.print(pinstate[3], HEX);
  Serial.print(pinstate[2], HEX);
  Serial.print(pinstate[1], HEX);
  Serial.println(pinstate[0], HEX);

  IPAddress temp_ip(cfg.ip[0], cfg.ip[1], cfg.ip[2], cfg.ip[3]);

  if (temp_ip == INADDR_NONE || temp_ip == INADDR_ANY)
  {
    while (!Serial)
    {
    }
    Serial.println("IP Address not set. Configure with:");
    Serial.println("  SET MAC aa:bb:cc:dd:ee:ff");
    Serial.println("  SET IP a.b.c.d");
    Serial.println("  SAVE");
    Serial.println("  REBOOT");
    Serial.println("Send HELP for all commands.");
  }
  else
  {
    Serial.println("Initializing Ethernet..");
    configPrint(cfg, Serial);
    Serial.println("Send HELP for configuration commands.");

    Ethernet.init(PIN_CS);
    Ethernet.setRstPin(PIN_RST);
    Ethernet.hardreset();
    Ethernet.begin(cfg.mac, temp_ip,
                   IPAddress(cfg.net.dns[0], cfg.net.dns[1], cfg.net.dns[2], cfg.net.dns[3]),
                   IPAddress(cfg.net.gateway[0], cfg.net.gateway[1], cfg.net.gateway[2], cfg.net.gateway[3]),
                   IPAddress(cfg.net.netmask[0], cfg.net.netmask[1], cfg.net.netmask[2], cfg.net.netmask[3]));
    udpStat = Udp.begin(cfg.net.udpPort);
  }

  // First automatic OTA check 1-2 min after boot, offset by the MAC so a
  // whole site of boxes powering up together does not hit the server at once
  ota_milli = millis();
  ota_next_delay = 60000UL + (cfg.mac[5] % 60) * 1000UL;
}

// the loop function runs over and over again forever
void loop()
{
  pollSerial();

  if ((millis() - msg_milli) > pulse_delay)
  {
    led_state = !led_state;
    msg_milli = millis();
    digitalWrite(LED_BUILTIN, led_state);
  }

  if ((millis() - eeprom_milli) > save_delay)
  {
    readpinstate(pinstate2, 4);

    if (memcmp(pinstate2, pinstate, 4) == 0)
    {
    }
    else
    {
      writepinstate(pinstate, 4);
      Serial.println("EEPROM commited");
    }
    eeprom_milli = millis();
  }

  if (udpStat == 1)
  {
    pollUdp();

    if (cfg.net.otaIntervalMin > 0 && cfg.net.otaHost[0] != '\0' &&
        (millis() - ota_milli) > ota_next_delay)
    {
      ota_milli = millis();
      ota_next_delay = (unsigned long)cfg.net.otaIntervalMin * 60000UL;
      if (pending == ACT_NONE)
        pending = ACT_OTA_CHECK;
    }
  }

  switch (pending)
  {
  case ACT_REBOOT:
    saveAndReboot();
    break;
  case ACT_OTA_CHECK:
  case ACT_OTA_FORCE:
  {
    bool force = (pending == ACT_OTA_FORCE);
    pending = ACT_NONE;
    runOta(force);
  }
  break;
  case ACT_NONE:
    break;
  }
}
