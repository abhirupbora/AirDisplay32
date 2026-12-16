#include <WiFi.h>
#include <ESPmDNS.h>
#include <TFT_eSPI.h>
#include <TJpg_Decoder.h>

// ====== USER CONFIG ======
const char* SSID      = "YOUR_WIFI_SSID";
const char* PASSWORD  = "YOUR_WIFI_PASSWORD";
const char* HOSTNAME  = "airdisplay32";
const uint16_t PORT   = 8080;

#define MAX_JPEG_SIZE 32768 // 32KB per ping-pong buffer
#define BRAND_BLUE    0x3C1F // Vibrant readable blue on IPS black

TFT_eSPI tft = TFT_eSPI();
WiFiServer server(PORT);

// 8-byte header matching Python struct.pack('<HHI', x, y, size)
struct __attribute__((packed)) FrameHeader {
  uint16_t x;
  uint16_t y;
  uint32_t size;
};

struct FrameJob {
  uint8_t  slot;
  uint16_t x;
  uint16_t y;
  uint32_t size;
};

// Ping-pong JPEG frame buffers (Core 0 receives into one while Core 1 decodes the other)
uint8_t* jpegBuffers[2];
QueueHandle_t freeQueue;
QueueHandle_t readyQueue;

// Ping-pong 16x16 MCU buffers for tear-free overlapped SPI DMA
uint16_t dmaBuf[2][16 * 16];
bool dmaBufSel = false;

// Thread-safe flag so Core 1 restores the IP screen if a host disconnects
volatile bool needsReadyScreen = false;

// ====== UI HELPERS (Run on Core 1 only) ======
void drawBrandTitle(int centerY) {
  tft.setTextDatum(MC_DATUM);
  tft.setTextColor(BRAND_BLUE, TFT_BLACK);
#ifdef LOAD_GFXFF
  tft.setFreeFont(&FreeSansBold18pt7b);
  tft.drawString("AirDisplay32", tft.width() / 2, centerY);
#else
  tft.setTextFont(4);
  tft.setTextSize(1);
  tft.drawString("AirDisplay32", tft.width() / 2, centerY);
  tft.drawString("AirDisplay32", tft.width() / 2 + 1, centerY);
#endif
}

void drawCreditLine(int baselineY, bool includeStudio) {
  const char* p1 = "created by ";
  const char* p2 = "Abhirup Bora";
  const char* p3 = " at OlintoStudios";

  tft.setTextDatum(BL_DATUM);

#ifdef LOAD_GFXFF
  tft.setFreeFont(&FreeSans9pt7b);
  int w1 = tft.textWidth(p1);
  int w3 = includeStudio ? tft.textWidth(p3) : 0;
  tft.setFreeFont(&FreeSansBold9pt7b);
  int w2 = tft.textWidth(p2);

  int totalW = w1 + w2 + w3;
  if (includeStudio && totalW > tft.width() - 8) {
    int line1W = w1 + w2;
    int x = (tft.width() - line1W) / 2;
    tft.setFreeFont(&FreeSans9pt7b);
    tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
    tft.drawString(p1, x, baselineY);

    tft.setFreeFont(&FreeSansBold9pt7b);
    tft.setTextColor(TFT_WHITE, TFT_BLACK);
    tft.drawString(p2, x + w1, baselineY);

    tft.setTextDatum(MC_DATUM);
    tft.setFreeFont(&FreeSans9pt7b);
    tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
    tft.drawString("at OlintoStudios", tft.width() / 2, baselineY + 18);
  } else {
    int x = (tft.width() - totalW) / 2;
    tft.setFreeFont(&FreeSans9pt7b);
    tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
    tft.drawString(p1, x, baselineY);

    tft.setFreeFont(&FreeSansBold9pt7b);
    tft.setTextColor(TFT_WHITE, TFT_BLACK);
    tft.drawString(p2, x + w1, baselineY);

    if (includeStudio) {
      tft.setFreeFont(&FreeSans9pt7b);
      tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
      tft.drawString(p3, x + w1 + w2, baselineY);
    }
  }
#else
  tft.setTextFont(2);
  tft.setTextSize(1);
  int w1 = tft.textWidth(p1);
  int w2 = tft.textWidth(p2);
  int w3 = includeStudio ? tft.textWidth(p3) : 0;
  int x = (tft.width() - (w1 + w2 + w3)) / 2;

  tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
  tft.drawString(p1, x, baselineY);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.drawString(p2, x + w1, baselineY);
  tft.drawString(p2, x + w1 + 1, baselineY);
  if (includeStudio) {
    tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
    tft.drawString(p3, x + w1 + w2, baselineY);
  }
#endif
}

void drawConnectingStatus(uint8_t dotCount) {
  char buf[32] = "connecting";
  for (uint8_t i = 0; i < dotCount && i < 11; i++) {
    strcat(buf, ".");
  }
  tft.fillRect(0, 154, tft.width(), 30, TFT_BLACK);
  tft.setTextDatum(MC_DATUM);
  tft.setTextColor(TFT_SILVER, TFT_BLACK);
#ifdef LOAD_GFXFF
  tft.setFreeFont(&FreeSans9pt7b);
#else
  tft.setTextFont(2);
  tft.setTextSize(1);
#endif
  tft.drawString(buf, tft.width() / 2, 168);
}

void showBootScreen() {
  tft.fillScreen(TFT_BLACK);
  drawBrandTitle(74);
  drawCreditLine(122, true);
  drawConnectingStatus(11);
}

void showReadyScreen() {
  tft.fillScreen(TFT_BLACK);
  drawBrandTitle(38);

  tft.setTextDatum(MC_DATUM);
  tft.setTextFont(2);
  tft.setTextSize(1);
  tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
  tft.drawString("CONNECTED - READY TO STREAM", tft.width() / 2, 70);

  // High-visibility IP address card
  tft.drawRoundRect(16, 86, tft.width() - 32, 80, 10, BRAND_BLUE);

  tft.setTextDatum(MC_DATUM);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
#ifdef LOAD_GFXFF
  tft.setFreeFont(&FreeSansBold12pt7b);
  tft.drawString(WiFi.localIP().toString(), tft.width() / 2, 118);
#else
  tft.setTextFont(4);
  tft.setTextSize(1);
  tft.drawString(WiFi.localIP().toString(), tft.width() / 2, 118);
#endif

  tft.setTextFont(2);
  tft.setTextSize(1);
  tft.setTextColor(TFT_CYAN, TFT_BLACK);
  char infoBuf[48];
  snprintf(infoBuf, sizeof(infoBuf), "Port %u  |  %s.local", PORT, HOSTNAME);
  tft.drawString(infoBuf, tft.width() / 2, 148);

  // Creator credit at bottom
  drawCreditLine(220, false);
}

// ====== HARDWARE DMA JPEG CALLBACK ======
bool tft_output(int16_t x, int16_t y, uint16_t w, uint16_t h, uint16_t* bitmap) {
  if (y >= tft.height()) return 0;

  if (w * h <= 256) {
    uint16_t* activeBuf = dmaBuf[dmaBufSel ? 1 : 0];
    dmaBufSel = !dmaBufSel;
    memcpy(activeBuf, bitmap, w * h * sizeof(uint16_t));
    tft.dmaWait();
    tft.pushImageDMA(x, y, w, h, activeBuf);
  } else {
    tft.dmaWait();
    tft.pushImage(x, y, w, h, bitmap);
  }
  return 1;
}

// Fast exact TCP reader: sub-ms polling during bursts, watchdog-safe when idle
bool readExact(WiFiClient& client, uint8_t* buf, size_t len) {
  size_t received = 0;
  unsigned long lastData = millis();

  while (received < len) {
    if (!client.connected()) return false;
    int avail = client.available();
    if (avail > 0) {
      int toRead = min((int)(len - received), avail);
      int n = client.read(buf + received, toRead);
      if (n > 0) {
        received += n;
        lastData = millis();
      }
    } else {
      if (millis() - lastData > 2) {
        vTaskDelay(1);
      } else {
        taskYIELD();
      }
    }
  }
  return true;
}

// ====== CORE 0: Wi-Fi + ACK Flow Control Task ======
void netTask(void* param) {
  const uint8_t ACK_BYTE = 0x06;

  for (;;) {
    WiFiClient client = server.available();
    if (!client) {
      vTaskDelay(5);
      continue;
    }

    client.setNoDelay(true); // Disable Nagle's algorithm
    Serial.println("AirDisplay32 host connected!");

    // Ensure both buffer slots are clean before starting a fresh session
    while (uxQueueMessagesWaiting(freeQueue) < 2) {
      vTaskDelay(1);
    }

    while (client.connected()) {
      uint8_t slot;
      // Block until Core 1 frees a buffer slot (caps latency to 1 frame max!)
      xQueueReceive(freeQueue, &slot, portMAX_DELAY);

      // Signal host that ESP32 is ready for the freshest frame
      if (client.write(&ACK_BYTE, 1) != 1) {
        xQueueSend(freeQueue, &slot, portMAX_DELAY);
        break;
      }

      FrameHeader hdr;
      if (!readExact(client, (uint8_t*)&hdr, sizeof(FrameHeader))) {
        xQueueSend(freeQueue, &slot, portMAX_DELAY);
        break;
      }

      if (hdr.size == 0 || hdr.size > MAX_JPEG_SIZE) {
        Serial.printf("Invalid JPEG size: %u\n", hdr.size);
        xQueueSend(freeQueue, &slot, portMAX_DELAY);
        break;
      }

      if (!readExact(client, jpegBuffers[slot], hdr.size)) {
        xQueueSend(freeQueue, &slot, portMAX_DELAY);
        break;
      }

      FrameJob job = { slot, hdr.x, hdr.y, hdr.size };
      xQueueSend(readyQueue, &job, portMAX_DELAY);
    }

    client.stop();
    Serial.println("AirDisplay32 host disconnected.");
    needsReadyScreen = true;
  }
}

void setup() {
  Serial.begin(115200);

  // Allocate ping-pong JPEG buffers in heap
  jpegBuffers[0] = (uint8_t*)malloc(MAX_JPEG_SIZE);
  jpegBuffers[1] = (uint8_t*)malloc(MAX_JPEG_SIZE);

  // Initialize ST7789V with Hardware DMA
  tft.init();
  tft.setRotation(1); // Change to 3 if display is upside down
  tft.initDMA();
  showBootScreen();

  // Configure TJpg_Decoder for DMA byte-swapped RGB565
  TJpgDec.setJpgScale(1);
  TJpgDec.setSwapBytes(true);
  TJpgDec.setCallback(tft_output);

  // Connect Wi-Fi with modem sleep DISABLED for ultra-low latency
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(SSID, PASSWORD);

  uint8_t dots = 1;
  while (WiFi.status() != WL_CONNECTED) {
    drawConnectingStatus(dots);
    dots = (dots % 11) + 1;
    delay(250);
  }

  MDNS.begin(HOSTNAME);
  server.begin();
  server.setNoDelay(true);

  showReadyScreen();

  // Setup FreeRTOS queues
  freeQueue  = xQueueCreate(2, sizeof(uint8_t));
  readyQueue = xQueueCreate(2, sizeof(FrameJob));
  uint8_t s0 = 0, s1 = 1;
  xQueueSend(freeQueue, &s0, 0);
  xQueueSend(freeQueue, &s1, 0);

  // Pin networking task to Core 0 (loop() runs on Core 1)
  xTaskCreatePinnedToCore(netTask, "NetTask", 8192, NULL, 2, NULL, 0);
}

// ====== CORE 1: Hardware DMA JPEG Decode Loop ======
void loop() {
  FrameJob job;
  if (xQueueReceive(readyQueue, &job, pdMS_TO_TICKS(50)) == pdTRUE) {
    tft.startWrite();
    TJpgDec.drawJpg(job.x, job.y, jpegBuffers[job.slot], job.size);
    tft.dmaWait();
    tft.endWrite();

    // Return buffer slot to Core 0 immediately
    xQueueSend(freeQueue, &job.slot, portMAX_DELAY);
  } else if (needsReadyScreen && uxQueueMessagesWaiting(readyQueue) == 0) {
    needsReadyScreen = false;
    showReadyScreen();
  }
}
