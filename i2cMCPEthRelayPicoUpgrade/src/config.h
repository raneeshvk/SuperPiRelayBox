#pragma once

#include <Arduino.h>

// EEPROM layout (256 bytes)
//   0..5    MAC address        (legacy location, unchanged)
//   6..9    IP address         (legacy location, unchanged)
//   10..13  relay pin state    (legacy location, unchanged)
//   16..    NetConfig block    (new; defaults are used if magic is missing)
#define EEPROM_SIZE 256
#define EEPROM_MAC_ADDR 0
#define EEPROM_IP_ADDR 6
#define EEPROM_PINSTATE_ADDR 10
#define EEPROM_NETCFG_ADDR 16

#define NETCFG_MAGIC 0x47464352 // "RCFG"
#define NETCFG_VERSION 1

#define OTA_HOST_LEN 64
#define OTA_PATH_LEN 96

struct __attribute__((packed)) NetConfig
{
  uint32_t magic;
  uint8_t version;
  uint8_t netmask[4];
  uint8_t gateway[4];
  uint8_t dns[4];
  uint16_t udpPort;
  char otaHost[OTA_HOST_LEN]; // empty = OTA disabled
  uint16_t otaPort;
  char otaPath[OTA_PATH_LEN]; // path of the manifest on the server
  uint16_t otaIntervalMin;    // 0 = no automatic checks
};

struct DeviceConfig
{
  uint8_t mac[6];
  uint8_t ip[4];
  NetConfig net;
};

void configLoad(DeviceConfig &cfg);
void configSave(const DeviceConfig &cfg);
void configPrint(const DeviceConfig &cfg, Print &out);

bool parseMac(const char *s, uint8_t *mac);
bool parseIp(const char *s, uint8_t *ip);
bool parseOtaUrl(const char *s, NetConfig &net);
void printMac(Print &out, const uint8_t *mac);
void printIp(Print &out, const uint8_t *ip);
void printOtaUrl(Print &out, const NetConfig &net);
