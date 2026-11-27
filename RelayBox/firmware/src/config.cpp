#include "config.h"
#include <EEPROM.h>
#include <pico/unique_id.h>

static bool validMac(const uint8_t *m)
{
  bool allZero = true, allFF = true;
  for (int i = 0; i < 6; i++)
  {
    allZero &= (m[i] == 0x00);
    allFF &= (m[i] == 0xFF);
  }
  return !allZero && !allFF && !(m[0] & 0x01); // multicast bit set: not a station address
}

static bool validIp(const uint8_t *ip)
{
  bool allZero = !(ip[0] | ip[1] | ip[2] | ip[3]);
  bool allFF = (ip[0] & ip[1] & ip[2] & ip[3]) == 0xFF;
  return !allZero && !allFF;
}

void configLoad(DeviceConfig &cfg)
{
  for (int i = 0; i < 6; i++)
    cfg.mac[i] = EEPROM.read(EEPROM_MAC_ADDR + i);
  for (int i = 0; i < 4; i++)
    cfg.ip[i] = EEPROM.read(EEPROM_IP_ADDR + i);
  EEPROM.get(EEPROM_NETCFG_ADDR, cfg.net);

  if (cfg.net.magic != NETCFG_MAGIC || cfg.net.version != NETCFG_VERSION)
  {
    // never configured, or upgraded from the oldest firmware: the values it used to hard-code
    cfg.net.magic = NETCFG_MAGIC;
    cfg.net.version = NETCFG_VERSION;
    const uint8_t mask[4] = {255, 255, 255, 0}, gw[4] = {192, 168, 0, 1}, dns[4] = {8, 8, 8, 8};
    memcpy(cfg.net.netmask, mask, 4);
    memcpy(cfg.net.gateway, gw, 4);
    memcpy(cfg.net.dns, dns, 4);
    cfg.net.udpPort = 8888;
  }
  if (cfg.net.udpPort == 0 || cfg.net.udpPort == 0xFFFF)
    cfg.net.udpPort = 8888;

  if (!validMac(cfg.mac))
  {
    // locally administered address from the flash chip's unique ID: different on every box
    pico_unique_board_id_t id;
    pico_get_unique_board_id(&id);
    cfg.mac[0] = 0x02;
    memcpy(cfg.mac + 1, id.id + 3, 5);
  }
  if (!validIp(cfg.ip))
  {
    const uint8_t ip[4] = {192, 168, 0, 250};
    memcpy(cfg.ip, ip, 4);
  }
}

void configSave(const DeviceConfig &cfg)
{
  for (int i = 0; i < 6; i++)
    EEPROM.write(EEPROM_MAC_ADDR + i, cfg.mac[i]);
  for (int i = 0; i < 4; i++)
    EEPROM.write(EEPROM_IP_ADDR + i, cfg.ip[i]);
  EEPROM.put(EEPROM_NETCFG_ADDR, cfg.net);
  EEPROM.commit();
}

static int hexval(char c)
{
  if (c >= '0' && c <= '9')
    return c - '0';
  c |= 0x20;
  if (c >= 'a' && c <= 'f')
    return c - 'a' + 10;
  return -1;
}

// aa:bb:cc:dd:ee:ff, aa-bb-cc-dd-ee-ff or aabbccddeeff
bool parseMac(const char *s, uint8_t *mac)
{
  uint8_t tmp[6];
  for (int i = 0; i < 6; i++)
  {
    int hi = hexval(*s++);
    int lo = hi < 0 ? -1 : hexval(*s++);
    if (lo < 0)
      return false;
    tmp[i] = (hi << 4) | lo;
    if (i < 5 && (*s == ':' || *s == '-'))
      s++;
  }
  if (*s != '\0' || !validMac(tmp))
    return false;
  memcpy(mac, tmp, 6);
  return true;
}

bool parseIp(const char *s, uint8_t *ip)
{
  uint8_t tmp[4];
  for (int i = 0; i < 4; i++)
  {
    int v = 0, digits = 0;
    while (*s >= '0' && *s <= '9')
    {
      v = v * 10 + (*s++ - '0');
      if (++digits > 3 || v > 255)
        return false;
    }
    if (digits == 0 || (i < 3 && *s++ != '.'))
      return false;
    tmp[i] = v;
  }
  if (*s != '\0')
    return false;
  memcpy(ip, tmp, 4);
  return true;
}

void printMac(Print &out, const uint8_t *mac)
{
  char buf[18];
  snprintf(buf, sizeof(buf), "%02X:%02X:%02X:%02X:%02X:%02X", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
  out.print(buf);
}

void printIp(Print &out, const uint8_t *ip)
{
  char buf[16];
  snprintf(buf, sizeof(buf), "%u.%u.%u.%u", ip[0], ip[1], ip[2], ip[3]);
  out.print(buf);
}
