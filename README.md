# AirDisplay32 v2.0

[![Version](https://img.shields.io/badge/version-2.0.0-388bfd.svg)](https://github.com/abhirupbora/AirDisplay32/releases)
[![Platform](https://img.shields.io/badge/platform-ESP32%20%7C%20macOS%20%7C%20Windows%20%7C%20Linux-blue.svg)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Ultra-Low-Latency Wireless Mini LCD Monitor for macOS, Windows & Linux**  
Created by **Abhirup Bora** at **OlintoStudios**.

Turn an ESP32 and a 2-inch 240x320 ST7789 SPI Mini LCD into a crisp, zero-lag wireless display over Wi-Fi. The host computer handles screen capture, delta detection, and adaptive JPEG compression, while the ESP32 decodes and pushes pixels directly to the LCD using dual-core FreeRTOS pipelines and hardware SPI DMA.

---

## What's New in v2.0.0

v2.0.0 is a ground-up architectural upgrade from v1.0.0:

- **Dual-Core ESP32 FreeRTOS Pipeline:** Core 0 handles Wi-Fi TCP reception (`netTask`), while Core 1 exclusively runs `TJpg_Decoder` and hardware SPI DMA (`loop()`), eliminating network/render contention.
- **Zero-Lag 1-Byte ACK Flow Control:** The ESP32 sends a `0x06` ACK byte only when a decode slot is free. The host waits for this ACK before grabbing the latest frame, completely eliminating the 5–7 second TCP bufferbloat lag during YouTube playback and gaming.
- **Ping-Pong Hardware SPI DMA:** Dual 32 KB JPEG frame buffers + dual 16x16 MCU DMA buffers (`pushImageDMA`) overlap SPI transfers with JPEG decoding—zero screen tearing and zero black transition artifacts.
- **16px MCU-Aligned Delta-JPEG + Adaptive Quality:** Changed screen regions snap to 16x16 JPEG MCU boundaries for faster decoding, with automatic quality scaling (`Q=78` for small UI updates, `Q=48` for full-motion video) and mDNS auto-discovery (`airdisplay32.local`).
- **Universal Cross-Platform Python Host + Optional GUI:** One unified, zero-prompt CLI streamer (`host/airdisplay.py`) for macOS, Windows, and Linux, plus an optional dark-themed Tkinter desktop launcher (`host/airdisplay_gui.py`).

---

## System Architecture

```text
┌─────────────────────────────┐        TCP (Port 8080, NoDelay)        ┌──────────────────────────────────┐
│     Host (macOS/Win/Lin)    │ ─────────────────────────────────────► │         ESP32 Core 0             │
│  • 60 FPS LatestFrameGrabber│                                        │  • netTask() TCP + ReadExact     │
│  • 16px MCU Delta Detection │ ◄───────────────────────────────────── │  • 1-Byte 0x06 ACK Flow Control  │
│  • Adaptive JPEG + 8B Header│        1-Byte ACK (0x06)               └───────────────┬──────────────────┘
└─────────────────────────────┘                                                        │
                                                                         FreeRTOS Queues + Ping-Pong RAM
                                                                               (2x 32 KB JPEG Slots)
                                                                                       │
┌─────────────────────────────┐        80 MHz SPI (pushImageDMA)       ┌───────────────▼──────────────────┐
│   2" 240x320 ST7789V LCD    │ ◄───────────────────────────────────── │         ESP32 Core 1             │
│   320x240 Landscape Output  │       Ping-Pong 16x16 MCU Buffers      │  • loop() + TJpg_Decoder         │
└─────────────────────────────┘                                        └──────────────────────────────────┘
```

---

## Repository Structure

```text
AirDisplay32/
├── firmware/
│   ├── AirDisplay_ESP32/
│   │   └── AirDisplay_ESP32.ino        # v2.0.0 Dual-Core DMA + ACK firmware
│   └── User_Setup_Reference.h          # TFT_eSPI ST7789 80MHz SPI + BGR config
├── host/
│   ├── airdisplay.py                   # Zero-prompt CLI streamer (macOS/Win/Linux)
│   ├── airdisplay_gui.py               # Optional Tkinter desktop GUI launcher
│   └── requirements.txt                # mss, opencv-python, numpy
├── scripts/
│   ├── setup_mac_linux.sh              # One-command .venv setup (macOS/Linux)
│   └── setup_windows.bat               # One-command .venv setup (Windows)
├── CHANGELOG.md                        # v1.0.0 -> v2.0.0 release notes
├── LICENSE                             # MIT License
└── README.md
```

---

## Hardware & Wiring

- **Microcontroller:** ESP32 Development Board (e.g., ESP32-WROOM-32 / NodeMCU ESP-32S)
- **Display:** 2-inch 240x320 ST7789V SPI Mini LCD Module
- **Wiring:** Female-to-female jumper wires (keep wires short for 80 MHz SPI)

| ST7789 LCD Pin | ESP32 GPIO | Function |
| :--- | :--- | :--- |
| **VCC** | `3.3V` | Power (Do **not** connect to 5V) |
| **GND** | `GND` | Ground |
| **DIN (MOSI)** | `GPIO 23` | SPI Data In |
| **CLK (SCLK)** | `GPIO 18` | SPI Clock |
| **CS** | `GPIO 15` | Chip Select |
| **DC** | `GPIO 2` | Data / Command |
| **RST** | `GPIO 4` | Hardware Reset |
| **BL** | `GPIO 32` | Backlight Control |

---

## Quick Start Guide

### 1. Configure & Flash the ESP32

1. Install the **ESP32 Board Package** in Arduino IDE.
2. Open **Library Manager** and install **`TFT_eSPI`** (by Bodmer) and **`TJpg_Decoder`** (by Bodmer).
3. Configure `TFT_eSPI`:
   - Locate `Documents/Arduino/libraries/TFT_eSPI/User_Setup.h`.
   - Replace its contents with [`firmware/User_Setup_Reference.h`](firmware/User_Setup_Reference.h).
4. Open [`firmware/AirDisplay_ESP32/AirDisplay_ESP32.ino`](firmware/AirDisplay_ESP32/AirDisplay_ESP32.ino).
5. Set your Wi-Fi credentials in the `USER CONFIG` block:
   ```cpp
   const char* SSID      = "YOUR_WIFI_SSID";
   const char* PASSWORD  = "YOUR_WIFI_PASSWORD";
   ```
6. Upload the sketch to your ESP32. Once connected, the LCD displays its IP address and `airdisplay32.local`.

### 2. Install Host Dependencies (One Command)

**macOS / Linux:**
```bash
./scripts/setup_mac_linux.sh
```

**Windows:**
```bat
scripts\setup_windows.bat
```

### 3. Start Streaming

Activate the `.venv` created by the setup script, then choose either mode:

**Option A — Instant CLI Streamer (Zero Prompts):**
```bash
# Auto-discovers via mDNS (airdisplay32.local)
python host/airdisplay.py

# Or specify IP / monitor / quality offset explicitly
python host/airdisplay.py --ip 192.168.1.45 --monitor 1 --quality-offset 0
```

**Option B — Optional Desktop GUI Launcher:**
```bash
python host/airdisplay_gui.py
```
Select your IP/hostname, monitor, and quality preset (`Speed (-10)`, `Balanced (0)`, or `Sharp (+10)`), then click **Start Streaming**.

---

## Troubleshooting

| Issue | Cause | Fix |
| :--- | :--- | :--- |
| **Colors look inverted (red/blue swapped)** | Missing BGR color order in `TFT_eSPI` | Ensure `#define TFT_RGB_ORDER TFT_BGR` is set in `User_Setup.h` (see [`firmware/User_Setup_Reference.h`](firmware/User_Setup_Reference.h)) and re-flash. |
| **`airdisplay32.local` fails to connect** | Router or OS blocks mDNS | Pass the IP shown on the LCD directly: `python host/airdisplay.py --ip <ESP32_IP>` (or enter it in the GUI). |
| **Black / blank capture on macOS** | Missing macOS Screen Recording permission | Open **System Settings -> Privacy & Security -> Screen & System Audio Recording** and enable your Terminal / IDE / Python app, then restart it. |
| **Visual glitches / artifacts on LCD** | Long or noisy jumper wires at 80 MHz SPI | Lower `SPI_FREQUENCY` from `80000000` to `40000000` in `User_Setup.h` and re-flash. |
| **Display is upside down** | Physical mounting orientation | Change `tft.setRotation(1);` to `tft.setRotation(3);` in `AirDisplay_ESP32.ino`. |

---

## License

This project is licensed under the MIT License — see [`LICENSE`](LICENSE) for details.
