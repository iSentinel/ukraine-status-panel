# Roadmap

## Public release status

Published source on `main`: `0.115.407-dev`, first-flash `validation-required`. There is no public firmware release yet. Current development is on the branch `firmware/0.115.483-next` (`0.115.483-dev`, ESPHome 2026.12.2); see `docs/FEATURES_483.md` there.

Ukraine Status Panel is under active development for the Waveshare ESP32-S3-Touch-LCD-7B.

## Done in 0.115.483-dev

- Home header: Weather, Wi-Fi, mains, grid and language no longer overlap.
- Alert window with separate melodies for a yellow alert, a red alert and the all-clear, a sound switch and quiet hours.
- Old alert data is shown as unknown (grey regions, `--`), never as "no alert".
- Shelly Pro 3EM: per-phase readings, actual power under the outage plan, and power cuts marked once the meter is back.
- Seven days of outage statistics: plan and actual, hours without power, how well the schedule came true.
- A silent meter shows "Power likely off", since when, and whether the schedule expected it.
- The panel finds the meter again by its name when the router gives it another address.
- Alerts come from siren.pp.ua, with NEPTUN as the backup; for Kyiv the panel also asks Kyiv Digital.
- A warning 30 and 10 minutes before a planned power cut.
- A PC page with the readings of a computer from AIDA64.
- A short "What is new" window, shown once after an update.

## Open: needs hardware

- Battery UI with a 1S 3.7 V Li-Po connected to the board battery input.
- Optional SHT4x support on a physical SHT41/SHT45 sensor.
- Ambient-light based display brightness.
- Additional indoor-air sensors through the shared I²C expansion path.
- More hardware profiles while keeping Waveshare ESP32-S3-Touch-LCD-7B as the reference target.

## Open: needs a person at the panel

- Rare flicker: the screen loses one frame while flash is being erased (91 ms instead of 46). The panel now writes less often. Running from PSRAM (`execute_from_psram`) removes it completely, but leaves too little free PSRAM; about 1 MB has to be freed first. Confirm whether the flicker is still noticeable.
- Try the Wi-Fi trial, a static address and an alarm missed while the panel was off.
- See the newest functions work for real: a Kyiv alert through the new services, the warning before a planned power cut, and AIDA64 data from a real computer.

## Open: needs a release

- First USB installation on a clean panel, with documentation for new users. The test kit is ready, the installation has not been done yet.
- The first-install profile of 0.115.483 on the development branch does not compile yet: two Spotify headers have to be left out of it. The fix is ready but not published.
- Move the GitHub release build from the 0.115.407 profile to 0.115.483 and ESPHome 2026.12.2, then test the exact file that GitHub builds.
- Decide whether the city is chosen on the screen. Without the web interface the weather city stays Kyiv.
- Tagged releases with immutable firmware hashes and release notes.

## Postponed

- Longer event history: it needs a new storage format.
- A default Spotify device: for now it is chosen on the screen.

## Release policy

Source changes pass static, native, LVGL, browser and ESP32/Xtensa validation before a production image is built. A production candidate is built and transmitted at most once. Physical UI claims require confirmation on real hardware; host rendering is evidence, not a substitute for the LCD.
