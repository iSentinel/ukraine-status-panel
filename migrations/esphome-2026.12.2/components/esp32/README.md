# Project-owned ESP32 component

Pinned from ESPHome 2026.12.2. Only `preferences.cpp` differs from upstream:
`ESP32Preferences::open()` never erases stored data on its own. When NVS cannot
be opened, or the stored preferences are in a format this build does not know,
the panel runs that boot without preferences and logs the error. Explicit
preference reset remains destructive by design. See `UPSTREAM.json` and
`ESPHOME_LICENSE`.
