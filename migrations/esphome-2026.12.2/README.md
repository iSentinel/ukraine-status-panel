# Project copies of ESPHome components for ESPHome 2026.12.2

These folders replace the ESPHome built-in components of the same name for
the `.482` profile. Each one is the upstream ESPHome 2026.12.2 component plus
the project's own changes listed below. Everything not listed is identical to
upstream 2026.12.2.

They were produced from the older copies (`migrations/esphome-2026.11.0`,
`migrations/review477-b0`, `migrations/r43310-web459`, `components/gt911`,
`components/mipi_rgb`): for every file the nearest upstream release was found,
the difference to it was taken as the project's change and re-applied on top
of the 2026.12.2 file.

| Component | Project change kept |
|---|---|
| `esp32` | `preferences.cpp`: stored NVS data is never erased automatically at start-up. |
| `logger` | `logger.cpp`: 12 ms time budget per loop for draining task log messages (on top of the upstream 8-message cap). |
| `json` | `json_util.h/.cpp`: PSRAM-first buffers; on allocation failure or oversize the result is `{}` instead of a truncated document. |
| `captive_portal` | No Web firmware upload: `AUTO_LOAD` without `ota.web_server`, `portal.html`/`captive_index.h` without the upload form. |
| `web_server_base` | ESP32 credentials are owned copies behind a mutex (`owned_credentials.h`), so the Web password can change at run time. |
| `web_server_idf` | Digest auth with replay protection (`digest_auth_state.h`), a rejected request is answered once, HTTP 202 and 405 status lines. |
| `web_server` | `gzip.compress(..., mtime=0)` for repeatable builds; the `ota/` platform folder is left out. |
| `lvgl` | DIRECT rendering into the native RGB frame buffers, frame-completion wait and recovery, diagnostics headers, watchdog feeding while widgets are created, centred button text. |
| `gt911` | 250 ms settle delay at start, optional `on_cancel` action, a touch frame is published only when read completely. |
| `mipi_rgb` | Three native frame buffers, 20-line bounce buffer, frame-complete semaphore, no continuous panel restart, little-endian pin order. |

Project changes that were dropped because upstream 2026.12.2 now does the same:

* `esp32/__init__.py`, `esp32/const.py`, `web_server_base/__init__.py`,
  `logger/__init__.py`, LVGL `debug_outline`, `json::linked`: hand-made
  back-ports of upstream API, now taken from upstream.
* `logger/task_log_buffer_esp32.cpp`: one message is counted per release
  upstream as well.
* `web_server_base/origin_policy.h` (Origin check for `/usp/` routes):
  upstream now rejects every cross-origin browser request for all handlers
  added with `add_handler()` (`GuardMiddlewareHandler`).
* `web_server/__init__.py` stable sorting-group ids: upstream now emits
  group indexes, which do not depend on Python's `hash()`.
* `web_server_idf` fixed 8 KiB event-stream buffer: the event stream moved to
  `web_server/event_source.*` with a new transport; the old patch has no
  counterpart there.

Not done here: the host tests under `tests/` still build against the older
copies; they were not adapted to these folders.
