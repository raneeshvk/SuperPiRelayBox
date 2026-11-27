#pragma once
#include <Arduino.h>

// Minimal driver for the WCH CH9120 UART-to-Ethernet bridge on the RP2350-ETH.
// The chip is set to UDP client mode: bytes written to the UART go to targetIp:targetPort
// as UDP datagrams, and datagrams from the target come back on the UART.
class CH9120
{
public:
  void begin();

  // Writes the network settings (UDP client) to the chip, saves them and restarts it.
  // Returns false if the chip did not acknowledge every command.
  bool configure(const uint8_t localIp[4], const uint8_t mask[4], const uint8_t gateway[4],
                 uint16_t localPort, const uint8_t targetIp[4], uint16_t targetPort, uint32_t baud);

  // Sends one datagram and collects the reply (ends after `gapMs` of silence or `timeoutMs`).
  size_t transact(const char *tx, size_t txLen, char *rx, size_t rxMax,
                  uint32_t timeoutMs = 300, uint32_t gapMs = 20);

  void hardReset();
  bool linkUp();  // TCPCS is only meaningful in TCP mode; kept for diagnostics

private:
  bool cmd(uint8_t code, const uint8_t *param, size_t len);
  uint32_t baud_ = 115200;
};
