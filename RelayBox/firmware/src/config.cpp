#include "config.h"
#include <EEPROM.h>

static void setDefaults(NetConfig &net)
{
  memset(&net, 0, sizeof(net));
  net.magic = NETCFG_MAGIC;
  net.version = NETCFG_VERSION;
  const uint8_t mask[4] = {255, 255, 255, 0};
  const uint8_t gw[4] = {192, 168, 0, 1};
  const uint8_t dns[4] = {8, 8, 8, 8};
  memcpy(net.netmask, mask, 4);
  memcpy(net.gateway, gw, 4);
  memcpy(net.dns, dns, 4);
  net.udpPort = 8888;
  net.otaPort = 80;
  net.otaIntervalMin = 0;
}

void configLoad(DeviceConfig &cfg)
{
  for (int i = 0; i < 6; i++)
  {
    cfg.mac[i] = EEPROM.read(EEPROM_MAC_ADDR + i);
  }
  for (int i = 0; i < 4; i++)
  {
    cfg.ip[i] = EEPROM.read(EEPROM_IP_ADDR + i);
  }

  EEPROM.get(EEPROM_NETCFG_ADDR, cfg.net);
  if (cfg.net.magic != NETCFG_MAGIC || cfg.net.version != NETCFG_VERSION)
  {
    // First boot after upgrading from the indexed-table firmware:
    // keep MAC/IP, fill in the values that used to be hard coded.
    setDefaults(cfg.net);
  }
  cfg.net.otaHost[OTA_HOST_LEN - 1] = '\0';
  cfg.net.otaPath[OTA_PATH_LEN - 1] = '\0';
}

void configSave(const DeviceConfig &cfg)
{
  for (int i = 0; i < 6; i++)
  {
    EEPROM.write(EEPROM_MAC_ADDR + i, cfg.mac[i]);
  }
  for (int i = 0; i < 4; i++)
  {
    EEPROM.write(EEPROM_IP_ADDR + i, cfg.ip[i]);
  }
  EEPROM.put(EEPROM_NETCFG_ADDR, cfg.net);
  EEPROM.commit();
}

static int hexval(char c)
{
  if (c >= '0' && c <= '9')
    return c - '0';
  if (c >= 'a' && c <= 'f')
    return c - 'a' + 10;
  if (c >= 'A' && c <= 'F')
    return c - 'A' + 10;
  return -1;
}

// Accepts aa:bb:cc:dd:ee:ff, aa-bb-cc-dd-ee-ff or aabbccddeeff
bool parseMac(const char *s, uint8_t *mac)
{
  uint8_t tmp[6];
  for (int i = 0; i < 6; i++)
  {
    int hi = hexval(*s++);
    if (hi < 0)
      return false;
    int lo = hexval(*s++);
    if (lo < 0)
      return false;
    tmp[i] = (hi << 4) | lo;
    if (i < 5 && (*s == ':' || *s == '-'))
      s++;
  }
  if (*s != '\0')
    return false;
  if (tmp[0] & 0x01) // multicast bit set, not usable as a station address
    return false;
  bool allZero = true;
  for (int i = 0; i < 6; i++)
    allZero &= (tmp[i] == 0);
  if (allZero)
    return false;
  memcpy(mac, tmp, 6);
  return true;
}

bool parseIp(const char *s, uint8_t *ip)
{
  uint8_t tmp[4];
  for (int i = 0; i < 4; i++)
  {
    if (*s < '0' || *s > '9')
      return false;
    int v = 0;
    int digits = 0;
    while (*s >= '0' && *s <= '9')
    {
      v = v * 10 + (*s++ - '0');
      if (++digits > 3 || v > 255)
        return false;
    }
    tmp[i] = v;
    if (i < 3)
    {
      if (*s != '.')
        return false;
      s++;
    }
  }
  if (*s != '\0')
    return false;
  memcpy(ip, tmp, 4);
  return true;
}

// http://host[:port]/path  (plain HTTP only; the W5x00 has no TLS)
bool parseOtaUrl(const char *s, NetConfig &net)
{
  if (strncasecmp(s, "http://", 7) != 0)
    return false;
  s += 7;

  const char *hostEnd = s;
  while (*hostEnd && *hostEnd != ':' && *hostEnd != '/')
    hostEnd++;
  size_t hostLen = hostEnd - s;
  if (hostLen == 0 || hostLen >= OTA_HOST_LEN)
    return false;

  uint16_t port = 80;
  const char *p = hostEnd;
  if (*p == ':')
  {
    p++;
    long v = 0;
    if (*p < '0' || *p > '9')
      return false;
    while (*p >= '0' && *p <= '9')
    {
      v = v * 10 + (*p++ - '0');
      if (v > 65535)
        return false;
    }
    if (v == 0)
      return false;
    port = v;
  }

  const char *path = (*p == '/') ? p : "/";
  if (*p != '\0' && *p != '/')
    return false;
  if (strlen(path) >= OTA_PATH_LEN)
    return false;

  memset(net.otaHost, 0, OTA_HOST_LEN);
  memcpy(net.otaHost, s, hostLen);
  net.otaPort = port;
  memset(net.otaPath, 0, OTA_PATH_LEN);
  strcpy(net.otaPath, path);
  return true;
}

void printMac(Print &out, const uint8_t *mac)
{
  char buf[18];
  snprintf(buf, sizeof(buf), "%02X:%02X:%02X:%02X:%02X:%02X",
           mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
  out.print(buf);
}

void printIp(Print &out, const uint8_t *ip)
{
  char buf[16];
  snprintf(buf, sizeof(buf), "%u.%u.%u.%u", ip[0], ip[1], ip[2], ip[3]);
  out.print(buf);
}

void printOtaUrl(Print &out, const NetConfig &net)
{
  if (net.otaHost[0] == '\0')
  {
    out.print("(not set)");
    return;
  }
  out.print("http://");
  out.print(net.otaHost);
  if (net.otaPort != 80)
  {
    out.print(":");
    out.print(net.otaPort);
  }
  out.print(net.otaPath);
}

void configPrint(const DeviceConfig &cfg, Print &out)
{
  out.print("MAC     = ");
  printMac(out, cfg.mac);
  out.println();
  out.print("IP      = ");
  printIp(out, cfg.ip);
  out.println();
  out.print("MASK    = ");
  printIp(out, cfg.net.netmask);
  out.println();
  out.print("GW      = ");
  printIp(out, cfg.net.gateway);
  out.println();
  out.print("DNS     = ");
  printIp(out, cfg.net.dns);
  out.println();
  out.print("PORT    = ");
  out.println(cfg.net.udpPort);
  out.print("OTAURL  = ");
  printOtaUrl(out, cfg.net);
  out.println();
  out.print("OTAINT  = ");
  out.print(cfg.net.otaIntervalMin);
  out.println(" min (0 = off)");
}
