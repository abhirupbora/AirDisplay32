# Changelog

All notable changes to **AirDisplay32** are documented in this file.

## [2.0.0] - 2026-12-16

### Added
- **Dual-Core FreeRTOS Firmware (`firmware/AirDisplay_ESP32/AirDisplay_ESP32.ino`):**
  - Pinned Wi-Fi TCP reception (`netTask`) to Core 0 and JPEG decoding + SPI DMA (`loop()`) to Core 1.
  - Added 1-byte `0x06` ACK flow control to cap latency to 1 frame max and eliminate TCP bufferbloat.
  - Added ping-pong 32 KB JPEG frame buffers and ping-pong 16x16 MCU SPI DMA buffers (`pushImageDMA`).
  - Added mDNS responder (`airdisplay32.local`) and redesigned boot/ready UI screens.
- **Unified Cross-Platform Host Streamer (`host/airdisplay.py`):**
  - Replaced separate macOS and Windows v1 scripts with one universal streamer supporting macOS, Windows, and Linux.
  - Added `LatestFrameGrabber` single-slot capture thread, 16x16 MCU-aligned delta bounding boxes, adaptive JPEG quality (`Q=48..78`), and CLI flags (`--ip`, `--port`, `--monitor`, `--quality-offset`).
- **Optional Desktop GUI Launcher (`host/airdisplay_gui.py`):**
  - Built a dark-themed Tkinter launcher with monitor auto-detection, quality presets, persistent `host/config.json`, and live FPS/KB/Quality/Region telemetry.
- **Setup & Reference Tooling:**
  - Added `firmware/User_Setup_Reference.h` for `TFT_eSPI` ST7789 80 MHz SPI + BGR configuration.
  - Added `scripts/setup_mac_linux.sh` and `scripts/setup_windows.bat` one-command `.venv` setup scripts.
  - Added `host/requirements.txt` and `.gitignore`.

### Removed
- Removed legacy v1 root files (`AirDisplay32_ESP_CODE.ino`, `AirDisplay32_ESP_CODE.txt`, `ScreenCapture.py`, `ScreenCapture.txt`) from `main` (preserved permanently under the `v1.0.0` and `esp32` git tags).

---

## [1.0.0] - Initial Release

- Single-core ESP32 receiver (`AirDisplay32_ESP_CODE.ino`) with basic TCP Delta-JPEG streaming.
- Separate macOS and Windows Python capture scripts (`ScreenCapture.py`) without ACK flow control or mDNS discovery.
