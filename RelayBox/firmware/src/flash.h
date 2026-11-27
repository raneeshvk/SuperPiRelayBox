#pragma once

#include <Arduino.h>
#include <Client.h>

#ifndef FW_VERSION
#define FW_VERSION "0.0.0"
#endif

// Every RelayBox image carries this text followed by its version. An upload without it is refused, so a
// different firmware (the tester's RP2350 image, say) can never be flashed onto a box by mistake.
#define FW_MARKER "#RelayBoxFirmware!"

// Receives a firmware image on an accepted TCP connection:
//   client sends  "FLASH <size> <md5>\n" followed by <size> bytes of firmware.bin
//   box replies   "OK" when the image is staged (the caller then reboots to apply it), else "ERR <why>"
// Returns true if the image is staged.
bool receiveFirmware(Client &client);
