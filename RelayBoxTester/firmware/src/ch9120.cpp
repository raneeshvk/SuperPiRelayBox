#include "ch9120.h"
#include "pins.h"

// CH9120 serial command set: frame = 0x57 0xAB <code> [params], reply 0xAA on success.
// Config mode: CFG0 low, fixed 9600 baud.
enum : uint8_t
{
  CMD_SAVE = 0x0D,       // save parameters to EEPROM
  CMD_EXECUTE = 0x0E,    // apply configuration and reset
  CMD_MODE = 0x10,       // 0 TCP server, 1 TCP client, 2 UDP server, 3 UDP client
  CMD_LOCAL_IP = 0x11,
  CMD_MASK = 0x12,
  CMD_GATEWAY = 0x13,
  CMD_LOCAL_PORT = 0x14, // little-endian
  CMD_TARGET_IP = 0x15,
  CMD_TARGET_PORT = 0x16,
  CMD_RANDOM_PORT = 0x17,
  CMD_BAUD = 0x21,       // 4 bytes little-endian
  CMD_SERIAL_FMT = 0x22, // stop bits, parity, data bits
  CMD_TIMEOUT = 0x23,    // serial packing timeout, units of 5 ms, 4 bytes
  CMD_DHCP = 0x33,
};
static const uint8_t MODE_UDP_CLIENT = 3;

#define CH Serial2

void CH9120::begin()
{
  pinMode(PIN_CH9120_CFG, OUTPUT);
  digitalWrite(PIN_CH9120_CFG, HIGH);
  pinMode(PIN_CH9120_RST, OUTPUT);
  digitalWrite(PIN_CH9120_RST, HIGH);
  pinMode(PIN_CH9120_TCPCS, INPUT_PULLUP);
  CH.setTX(PIN_CH9120_TX);
  CH.setRX(PIN_CH9120_RX);
  CH.begin(baud_);
}

void CH9120::hardReset()
{
  digitalWrite(PIN_CH9120_RST, LOW);
  delay(20);
  digitalWrite(PIN_CH9120_RST, HIGH);
  delay(1500);
}

bool CH9120::linkUp() { return digitalRead(PIN_CH9120_TCPCS) == LOW; }

bool CH9120::cmd(uint8_t code, const uint8_t *param, size_t len)
{
  while (CH.available())
    CH.read();
  CH.write(0x57);
  CH.write(0xAB);
  CH.write(code);
  if (len)
    CH.write(param, len);
  CH.flush();
  uint32_t t0 = millis();
  while (millis() - t0 < 300)
  {
    if (CH.available())
      return CH.read() == 0xAA;
  }
  return false;
}

bool CH9120::configure(const uint8_t localIp[4], const uint8_t mask[4], const uint8_t gateway[4],
                       uint16_t localPort, const uint8_t targetIp[4], uint16_t targetPort, uint32_t baud)
{
  bool ok = true;
  digitalWrite(PIN_CH9120_CFG, LOW);
  delay(100);
  CH.end();
  CH.begin(9600);
  delay(100);

  uint8_t b;
  b = MODE_UDP_CLIENT;            ok &= cmd(CMD_MODE, &b, 1);
  ok &= cmd(CMD_LOCAL_IP, localIp, 4);
  ok &= cmd(CMD_MASK, mask, 4);
  ok &= cmd(CMD_GATEWAY, gateway, 4);
  uint8_t lp[2] = {uint8_t(localPort & 0xFF), uint8_t(localPort >> 8)};
  ok &= cmd(CMD_LOCAL_PORT, lp, 2);
  b = 0;                          ok &= cmd(CMD_RANDOM_PORT, &b, 1);
  ok &= cmd(CMD_TARGET_IP, targetIp, 4);
  uint8_t tp[2] = {uint8_t(targetPort & 0xFF), uint8_t(targetPort >> 8)};
  ok &= cmd(CMD_TARGET_PORT, tp, 2);
  uint8_t br[4] = {uint8_t(baud), uint8_t(baud >> 8), uint8_t(baud >> 16), uint8_t(baud >> 24)};
  ok &= cmd(CMD_BAUD, br, 4);
  uint8_t fmt[3] = {0x01, 0x04, 0x08}; // 1 stop, no parity, 8 data
  ok &= cmd(CMD_SERIAL_FMT, fmt, 3);
  uint8_t to[4] = {0x02, 0, 0, 0};     // pack serial data after 10 ms of silence
  ok &= cmd(CMD_TIMEOUT, to, 4);
  b = 0;                          ok &= cmd(CMD_DHCP, &b, 1);
  ok &= cmd(CMD_SAVE, nullptr, 0);
  ok &= cmd(CMD_EXECUTE, nullptr, 0);

  digitalWrite(PIN_CH9120_CFG, HIGH);
  delay(200);
  baud_ = baud;
  CH.end();
  CH.begin(baud_);
  delay(1500); // chip restarts after CMD_EXECUTE
  return ok;
}

size_t CH9120::transact(const char *tx, size_t txLen, char *rx, size_t rxMax, uint32_t timeoutMs, uint32_t gapMs)
{
  while (CH.available())
    CH.read();
  CH.write(reinterpret_cast<const uint8_t *>(tx), txLen);
  CH.flush();
  size_t n = 0;
  uint32_t t0 = millis(), last = 0;
  while (millis() - t0 < timeoutMs)
  {
    if (CH.available())
    {
      int c = CH.read();
      if (n + 1 < rxMax)
        rx[n++] = char(c);
      last = millis();
    }
    else if (n && millis() - last >= gapMs)
      break;
  }
  if (rxMax)
    rx[n] = '\0';
  return n;
}
