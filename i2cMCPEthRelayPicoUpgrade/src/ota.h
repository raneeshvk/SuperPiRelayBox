#pragma once

#include <Arduino.h>
#include "config.h"

#ifndef FW_VERSION
#define FW_VERSION "0.0.0"
#endif

enum OtaResult
{
  OTA_NO_UPDATE, // server has nothing newer
  OTA_STAGED,    // new image written; reboot to apply
  OTA_FAILED
};

// Fetches the manifest from the configured server and, if it announces a
// newer version (or force is set), downloads and stages the firmware image.
// The OTA bootloader copies the staged image into place on the next reboot.
OtaResult otaCheckAndUpdate(const NetConfig &net, const uint8_t *mac, bool force, Print &log);
