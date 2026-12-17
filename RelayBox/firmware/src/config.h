#pragma once

#include <Arduino.h>

// EEPROM layout (256 bytes), unchanged from firmware 1.x so an upgraded box keeps its settings:
//   0..5    MAC address
//   6..9    IP address
//   10..13  relay states (one bit per relay)
//   16..    NetConfig block. Firmware 1.x stored more after udpPort (OTA settings, up to byte 198);
//           those bytes are simply left alone.
//   248..251 id of the last USB-flashing settings applied (see configApplyUsbSettings)
#define EEPROM_SIZE 256
#define EEPROM_MAC_ADDR 0
#define EEPROM_IP_ADDR 6
#define EEPROM_PINSTATE_ADDR 10
#define EEPROM_NETCFG_ADDR 16
#define EEPROM_USBSETTINGS_ID_ADDR 248

#define NETCFG_MAGIC 0x47464352 // "RCFG"
#define NETCFG_VERSION 1

struct __attribute__((packed)) NetConfig
{
  uint32_t magic;
  uint8_t version;
  uint8_t netmask[4];
  uint8_t gateway[4];
  uint8_t dns[4]; // kept for the layout; nothing uses DNS any more
  uint16_t udpPort;
};

struct DeviceConfig
{
  uint8_t mac[6];
  uint8_t ip[4];
  NetConfig net;
};

// Loads the saved settings. A box that was never configured gets a MAC made from the Pico's unique ID
// and the IP 192.168.0.250 (in RAM only, until a SET saves real values).
void configLoad(DeviceConfig &cfg);
void configSave(const DeviceConfig &cfg);

// Settings written together with the firmware by flash_usb.py / flash_usb.cmd: they fill in a page that
// is part of the firmware image, and the box takes them over once (per flashing) at its next start.
// Returns true if it did (they are then saved, so a later SET is not undone at the next restart).
bool configApplyUsbSettings(DeviceConfig &cfg);

bool parseMac(const char *s, uint8_t *mac);
bool parseIp(const char *s, uint8_t *ip);
void printMac(Print &out, const uint8_t *mac);
void printIp(Print &out, const uint8_t *ip);
