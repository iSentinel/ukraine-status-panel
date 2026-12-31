<p align="center">
  <a href="README_EN.md"><img src="https://img.shields.io/badge/🇬🇧_English-0A84FF?style=for-the-badge" alt="English"></a>
  <a href="README_RU.md"><img src="https://img.shields.io/badge/🇷🇺_Русский-3B82F6?style=for-the-badge" alt="Русский"></a>
  <a href="README_UA.md"><img src="https://img.shields.io/badge/🇺🇦_Українська-FFD700?style=for-the-badge" alt="Українська"></a>
</p>

<h1 align="center">🇺🇦 Ukraine Status Panel</h1>
<p align="center"><strong>A local-first 7-inch ESP32-S3 dashboard for Ukraine alerts, weather, power and home status.</strong></p>
<p align="center">Waveshare ESP32-S3-Touch-LCD-7B · ESPHome · LVGL · Touch UI · Shelly Pro 3EM · Optional SHT4x · Spotify</p>

<p align="center">
  <img src="https://img.shields.io/badge/ESPHome-2026.12.2-000000?style=for-the-badge&logo=esphome" alt="ESPHome 2026.12.2">
  <img src="https://img.shields.io/badge/Display-1024×600-0A84FF?style=for-the-badge" alt="1024x600 display">
  <img src="https://img.shields.io/badge/ESP32--S3-16MB%20Flash%20%7C%208MB%20PSRAM-E7352C?style=for-the-badge&logo=espressif" alt="ESP32-S3">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/iSentinel/ukraine-status-panel?style=for-the-badge&color=22C55E" alt="License"></a>
</p>

---

## Overview

**Ukraine Status Panel** turns the Waveshare ESP32-S3-Touch-LCD-7B into an always-on local information display. It combines Ukraine alert data, weather, household power information, room/environment data and media controls in one touch-first interface.

The firmware is designed to keep useful local UI available when external services are slow or temporarily unavailable. Hardware-facing integrations are intentionally conservative: Shelly Pro 3EM is read-only, optional sensors are non-blocking, and physical LCD claims require validation on the real panel.

<table>
<tr><td>🚨 <b>Ukraine alert map</b></td><td>🌦️ Weather and forecast</td></tr>
<tr><td>⚡ <b>Shelly Pro 3EM</b>, outage schedule and statistics</td><td>🔋 Battery voltage and status UI</td></tr>
<tr><td>🌡️ <b>Optional SHT4x</b></td><td>📈 Room and outage history</td></tr>
<tr><td>🎵 <b>Spotify controls</b> (<a href="docs/SPOTIFY_SETUP_EN.md">setup</a>)</td><td>🖥️ Native LVGL touch interface</td></tr>
<tr><td>🌐 <b>Authenticated Web UI</b></td><td>🔄 Guarded OTA and rollback policy</td></tr>
</table>

## Hardware

Reference target:

- **Waveshare ESP32-S3-Touch-LCD-7B**
- 7-inch capacitive touch display, **1024×600**
- ESP32-S3, **16 MB Flash**, **8 MB PSRAM**
- Optional **1S 3.7 V Li-Po** through the board battery connector
- Optional **SHT41/SHT45** over the shared I²C expansion path
- Optional passive buzzer module
- Optional **Shelly Pro 3EM** on the LAN for read-only voltage/power monitoring

## Main screens

`Overview` · `Map` · `Weather` · `Power` · `History` · `Spotify` · `Clock` · `Settings` · `PC` ([AIDA64](docs/AIDA64_RU.md), guide in Russian)

The interface is designed for direct touch use on the 1024×600 panel. Full-screen map/weather modes, localized labels and persistent top-level status indicators are part of the firmware rather than a remote browser dashboard.

## Architecture

```mermaid
flowchart LR
    N[Ukraine alert provider] --> P[ESP32-S3 panel]
    W[Weather provider] --> P
    S[Shelly Pro 3EM] -->|read-only HTTP/RPC| P
    T[SHT4x optional] -->|I2C| P
    B[1S Li-Po optional] -->|board battery input| P
    P --> L[LVGL 1024x600 touch UI]
    P --> H[Authenticated Web UI]
    P --> O[Guarded OTA / rollback]
    P --> R[Local history + cached state]
```

## Development status

This repository is in **active hardware development**. The public tree is prepared from a cleaned project snapshot: local deployment addresses, secrets, private checkpoints, UART logs and build artifacts are intentionally excluded.

Release policy is fail-closed:

1. static/native tests;
2. real LVGL host rendering where applicable;
3. ESPHome configuration and generated-code validation;
4. Xtensa syntax validation;
5. full software/browser regression;
6. release-integrity checks;
7. one guarded production build and OTA attempt;
8. machine qualification on the physical panel;
9. human confirmation for visible LCD changes.

## Quick start

The project currently targets developers and hardware testers. Start with the public first-flash profile and create your local secrets file from the example:

```bash
git clone https://github.com/iSentinel/ukraine-status-panel.git
cd ukraine-status-panel
cp secrets.example.yaml secrets.yaml
```

Validate with ESPHome 2026.10.2:

```bash
esphome config firmware/ukraine-status-panel-public-first-flash.yaml
```

Profile 0.115.483 in `firmware/` needs ESPHome 2026.12.2; its first-install variant has not been tested on a panel yet.

For ordinary development, see the scripts and CI checks in the repository before building a production image.

## Privacy and safety

- Secrets are never committed.
- Local deployment IP addresses are not part of the public defaults.
- Shelly integration is **read-only**; the panel does not switch electrical loads.
- Browser OTA is intentionally restricted by the firmware policy.
- Optional hardware must not prevent the main dashboard from booting.

## Documentation

- 🇬🇧 [English](README_EN.md)
- 🇷🇺 [Русский](README_RU.md)
- 🇺🇦 [Українська](README_UA.md)
- 📖 [User guide (Russian)](docs/USER_GUIDE_RU.md)
- 🧭 [Roadmap](ROADMAP.md)
- 📝 [Changelog](CHANGELOG.md)
- 🤝 [Contributing](CONTRIBUTING.md)

---

<p align="center"><strong>Alerts. Weather. Power. Home status. One local panel.</strong></p>
