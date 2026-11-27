#pragma once
// RelayBox Tester - Waveshare RP2350-ETH pin assignment (see hardware schematic)

// 1.9" LCD, ST7789V2 170x320, SPI0
#define PIN_LCD_DC 0
#define PIN_LCD_CS 1    // SPI0 CSn
#define PIN_LCD_SCK 2   // SPI0 SCK
#define PIN_LCD_MOSI 3  // SPI0 TX
#define PIN_LCD_RST 6
#define PIN_LCD_BL 22   // backlight, PWM

// 2x Waveshare MCP23017 boards (I2C0), pads open = 1 / shorted = 0 (base 0x20):
//   U2 @0x27 (A2 A1 A0 all open)   reads the NO pins of R1-R16  (GPA0-7 = R1-R8,  GPB0-7 = R9-R16)
//   U3 @0x26 (A0 shorted)          reads the NO pins of R17-R32 (GPA0-7 = R17-R24, GPB0-7 = R25-R32)
#define PIN_I2C_SDA 4
#define PIN_I2C_SCL 5
#define MCP_ADDR_A 0x27
#define MCP_ADDR_B 0x26

// push buttons to GND (internal pull-ups). GP7-GP9 and the LCD pins are all on the module row that faces
// into the carrier PCB, which is what lets the single-sided board route without crossings.
#define PIN_BTN_UP 7
#define PIN_BTN_NEXT 8
#define PIN_BTN_START 9

#define PIN_BAT_ADC 26  // ADC0: battery voltage through 100k/100k divider
#define PIN_BUZZER 27   // active buzzer via NPN, HIGH = on
#define PIN_VREF_ADC 28 // ADC2: LM4040 2.048 V reference (carrier PCB Rev C)

// 1 = carrier PCB Rev C: the 3.3 V ADC reference is measured against the 2.048 V reference on GP28,
//     because it sags with the battery (LiPo -> diode -> the module's LDO).
// 0 = hand-wired build (5 V boost, steady 3.3 V, GP28 unconnected): assume 3.3 V.
#define HAS_VREF 1
#define VREF_VOLTS 2.048f

// on-board CH9120 UART-to-Ethernet (UART1)
#define PIN_CH9120_TX 20    // RP2350 TX -> CH9120 RXD
#define PIN_CH9120_RX 21    // CH9120 TXD -> RP2350 RX
#define PIN_CH9120_TCPCS 17
#define PIN_CH9120_CFG 18   // LOW = configuration mode (9600 baud)
#define PIN_CH9120_RST 19   // LOW = reset
