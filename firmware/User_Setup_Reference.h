// =========================================================================
// AirDisplay32 v2.0.0 — TFT_eSPI User_Setup.h Reference Configuration
// Target Hardware: ESP32 + 2-inch 240x320 ST7789V SPI Mini LCD
//
// Copy these settings into your Arduino TFT_eSPI library's `User_Setup.h`
// (typically located at Documents/Arduino/libraries/TFT_eSPI/User_Setup.h).
// =========================================================================

#define USER_SETUP_INFO "AirDisplay32_ST7789_DMA"

#define ST7789_DRIVER

// Display resolution (portrait native; AirDisplay_ESP32.ino sets rotation(1) for 320x240)
#define TFT_WIDTH  240
#define TFT_HEIGHT 320

// Fix inverted Red/Blue channels on ST7789 IPS panels
#define TFT_RGB_ORDER TFT_BGR

// ESP32 VSPI Pinout
#define TFT_MOSI 23
#define TFT_SCLK 18
#define TFT_CS   15
#define TFT_DC    2
#define TFT_RST   4
#define TFT_BL   32
#define TFT_BACKLIGHT_ON HIGH

// Fonts used by AirDisplay32 boot & IP ready screens
#define LOAD_GLCD
#define LOAD_FONT2
#define LOAD_FONT4
#define LOAD_GFXFF
#define SMOOTH_FONT

// 80 MHz SPI for maximum DMA throughput.
// If using long or noisy jumper wires and experiencing glitches, drop to 40000000.
#define SPI_FREQUENCY       80000000
#define SPI_READ_FREQUENCY  20000000
#define SPI_TOUCH_FREQUENCY  2500000
