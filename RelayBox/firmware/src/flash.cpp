#include "flash.h"
#include <Updater.h>

#define IO_TIMEOUT_MS 10000

// Kept in the image (and found by the uploader) so a RelayBox image can be recognised; see FW_MARKER.
extern "C" const char relaybox_fw_id[] __attribute__((used)) = FW_MARKER FW_VERSION;

static bool fail(Client &c, const char *why)
{
  c.print("ERR ");
  c.println(why);
  return false;
}

// An RP2040 image starts with the 256-byte boot2 stage, then the vector table: initial stack pointer
// in SRAM and a Thumb reset vector in flash. RP2350 images (the tester) are laid out differently.
static bool looksLikeRp2040(const uint8_t *b)
{
  uint32_t sp = b[256] | b[257] << 8 | b[258] << 16 | (uint32_t)b[259] << 24;
  uint32_t pc = b[260] | b[261] << 8 | b[262] << 16 | (uint32_t)b[263] << 24;
  return sp >= 0x20000000 && sp <= 0x20042000 && (pc & 1) && pc >= 0x10000100 && pc < 0x11000000;
}

bool receiveFirmware(Client &c)
{
  // header: FLASH <size> <md5>
  char line[80];
  unsigned long t0 = millis();
  size_t n = 0;
  while (n < sizeof(line) - 1 && millis() - t0 < IO_TIMEOUT_MS)
  {
    int ch = c.read();
    if (ch < 0)
      continue;
    if (ch == '\n')
      break;
    if (ch != '\r')
      line[n++] = ch;
  }
  line[n] = '\0';
  char md5[33] = "";
  unsigned long size = 0;
  if (sscanf(line, "FLASH %lu %32s", &size, md5) < 1)
    return fail(c, "expected: FLASH <size> <md5>");
  if (size < 8192)
    return fail(c, "image too small");
  if (!Update.begin(size))
    return fail(c, "image too large for this box");
  if (md5[0] && !Update.setMD5(md5))
  {
    Update.end();
    return fail(c, "bad md5");
  }

  const char *marker = relaybox_fw_id; // reading it here also keeps it in this image
  size_t matched = 0, markerLen = sizeof(FW_MARKER) - 1;
  uint8_t buf[1024];
  unsigned long got = 0;
  unsigned long lastData = millis();
  while (got < size)
  {
    int avail = c.available();
    if (avail < (got == 0 ? 264 : 1)) // the first read must hold boot2 + the vector table
    {
      if (!c.connected() || millis() - lastData > IO_TIMEOUT_MS)
      {
        Update.end(); // unfinished: discarded, nothing is applied
        return fail(c, "upload interrupted");
      }
      continue;
    }
    int r = c.read(buf, min((unsigned long)sizeof(buf), min((unsigned long)avail, size - got)));
    if (r <= 0)
      continue;
    lastData = millis();
    if (got == 0 && !looksLikeRp2040(buf))
    {
      Update.end();
      return fail(c, "not an RP2040 firmware image");
    }
    for (int i = 0; i < r && matched < markerLen; i++) // the marker's first char never recurs in it
      matched = (buf[i] == marker[matched]) ? matched + 1 : (buf[i] == marker[0]);
    if (got + r == size && matched < markerLen)
    {
      Update.end(); // the last block is held back, so the image is never complete and never applied
      return fail(c, "not RelayBox firmware");
    }
    if (Update.write(buf, r) != (size_t)r)
    {
      Update.end();
      return fail(c, "flash write failed");
    }
    got += r;
  }
  if (!Update.end())
    return fail(c, md5[0] ? "md5 mismatch" : "verify failed");
  c.println("OK");
  return true;
}
