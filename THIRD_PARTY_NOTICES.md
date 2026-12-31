# Third-party notices

Ukraine Status Panel is built on ESPHome. Some files under `components/` are modified integration components derived from ESPHome 2026.9.1. The installed ESPHome package declares the MIT license. Copyright in upstream ESPHome code remains with its respective contributors.

The firmware also builds against dependencies selected by ESPHome/ESP-IDF, including LVGL and ESP-IDF. Their licenses and notices remain governed by their respective upstream projects and build distributions.

When updating copied integration components, compare them with the corresponding ESPHome release and preserve upstream licensing/attribution requirements.

## NEPTUN public API

The project uses its own read-only API client; it does not incorporate the
NEPTUN application, SDK, branding assets or map artwork. API access is governed
by [NEPTUN API terms](https://neptun.in.ua/api-terms), checked 2026-10-20,
rather than the MIT license of this project. Keep visible NEPTUN attribution
and https://neptun.in.ua/ near the data. The full map and Web diagnostics show
the provider. This panel is informational; follow official warning signals.
The REST interval is 20 seconds, above the documented 5-second minimum.

JAAM runtime code and its WebSocket dependency were removed in .244.
This does not relicense third-party data, fonts, map artwork or other
materials. Historical audit archives are retained as evidence.

## siren.pp.ua and Kyiv Digital

The list of alerts comes from https://siren.pp.ua/ first and from NEPTUN when
it does not answer. Alerts of the city of Kyiv also come from Kyiv Digital
(https://kyiv.digital/). The project uses its own read-only clients. Keep the
name of siren.pp.ua next to the data; the Web page shows which service answers.

## USP Mini and AIDA64

The table of places in `components/usp_neptun/siren_places.h`, the reader of
AIDA64 answers in `components/usp_aida64/` and the profile in `assets/aida64/`
come from USP Mini (https://github.com/iSentinel/ukraine-status-panel-mini),
under the license of that project (WTFPL). AIDA64 is a program of FinalWire; the panel only
reads its RemoteSensor page and contains none of its code.

## ESPHome 2026.10 ESP32 component pin

`components/esp32/` is pinned from ESPHome 2026.10.0 under its upstream MIT
license. The project modifies only `preferences.cpp`: startup NVS init/open
failures are reported without automatically erasing stored preferences. Explicit
factory/preference reset keeps the upstream erase behavior. `UPSTREAM.json`
records the before/after source hashes and `ESPHOME_LICENSE` retains the license.

## Legacy administrative map data (ODbL)

The legacy map under `assets/alert-map-0.115.0/` derives from
[Ukraine Administrative GeoJSON Database](https://github.com/darmat1/ukraine-geo-data/tree/1eca9d6972b9eba4cec9f308f53da87c232abfc3),
source commit `1eca9d6972b9eba4cec9f308f53da87c232abfc3`. Its README at
that commit identifies OpenStreetMap as the data source and states ODbL.
The source GeoJSON SHA256 is
`4e6ba345be21ef353c238f3226bd8ab48ae70a8b265941c7e804e08a57c47e22`.
The geometry manifest for `assets/dashboard-map-0.115.44/` refers to the
same source commit. Local transformations include rasterization, projection,
mask generation and rendering geometry.

**Map data © OpenStreetMap contributors.** Data license: [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
See [OpenStreetMap copyright and license](https://www.openstreetmap.org/copyright)
and [OSMF attribution guidelines](https://osmfoundation.org/wiki/Attribution_Guidelines).
The project's MIT code license does not relicense the OSM-derived database.
Rendered map images and derived databases must be assessed separately under
ODbL; see [OSMF Produced Work guidance](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Produced_Work_-_Guideline).

This notice records source attribution; it is not a complete compliance
assessment. Before a subsequent release, review visible map attribution,
access to the applicable database and any derivative-database obligations,
and retain the exact source and transformation provenance. This documentation
change does not introduce new map assets or change the runtime display.
