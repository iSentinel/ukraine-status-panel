# Future-only alert provider contract (not firmware)

The independent Tryvoha snapshot prototype lives in
tryvoha_bounded_contract.h. It is an isolated fixed-size host C++ domain
contract, NOT an ESPHome component, HTTP client, JSON parser, runtime
source selector, OTA payload, or official public-warning channel.

Build and test with the project QA environment:

    ../.qa-venv/bin/python3 tests/tryvoha-bounded-contract-native.py
    ../.qa-venv/bin/python3 tests/tryvoha-reference-contract-native.py

No network, device authentication, user settings or credentials are used.
The Python runner invokes a small host compiler with ASan/UBSan. No
production firmware binaries are generated.

Important boundaries:

* The frontend must independently validate provider TLS, response size,
  timestamp parsing, JSON shape, region slugs, and any count semantics.
  The Python fixture currently recognizes only Kyiv city, Kyiv oblast,
  and the documented Brovarskyi district; it is NOT the national slug
  catalogue, and all unknown/non-Kyiv records are rejected until
  independently verified against the official region directory.
* This contract only receives validated numeric region IDs, threat
  levels, coverage and source timestamps from that future frontend.
* It refuses unknown region IDs (and sentinel 9999), invalid severity,
  bad coverage and incomplete batches; previous accepted data survives.
* City Kyiv is ID 31 and has its own slot distinct from oblast ID 14.
  LCD map shading may aggregate them but the city detail card must not.
* An empty batch is NEVER all-clear by itself. The C++ Builder cannot
  assert verified nationwide region coverage. Only a separate future
  trusted parser with verified complete source schema could assert it.
  Failed, partial, unknown, stale or unverified-empty data are not calm.
* Quality is separate from region severity: NO_DATA, FRESH, GRACE
  (transport failure while last-good snapshot is still fresh), STALE.
  Diagnostics preserve source identity and age without secret URLs.
* RegionView carries explicit supported/has_snapshot and quality
  flags; a zero alert level is all-clear only if a full snapshot is
  present and fresh, and unknown region 9999 is never a valid card.
* confirmed_clear() additionally requires FRESH quality, positive
  full_coverage_verified and a zero alert mask. The builder always
  defaults coverage to false. The positive coverage case in native
  fixtures is synthetic, never evidence of a live trusted provider.
* No AlarmMini code, graphics, profiles, credentials or UI were reused.
* Never connect this to production API/NEPTUN or change source priorities
  without feature flag, independent parser tests, firmware regression,
  verified power, explicit owner approval and physical UX acceptance.

## Independent JSON envelope QA

The standalone tests/tryvoha-json-envelope-native.py validates only the
JSON envelope and documented field shapes, entirely offline. It imposes
a 96 KiB body cap, strict UTF-8 decoding, duplicate-key rejection,
finite bounded numbers, ISO UTC times, bounded row count and expected
field types. It explicitly does **not** prove that the JSON is a
complete provider snapshot or that any region is calm. The documented
abbreviated example may show active=43 with just one sample row;
do not assume active equals len(alerts) without verified live data.
The source-only reference model now treats missing Kyiv/oblast rows
as unknown (never verified calm) and accepts non-equal positive
active metadata, including the intentionally abbreviated 43/1
documentation example. It still rejects obvious contradictions.
No transport, TLS, C++ JSON parser or firmware wiring is implemented.

## Future-only HTTPS transport guard

tests/tryvoha-https-transport-native.py is an entirely offline
simulation of the Python transport boundary: exact pinned HTTPS
URL, standard system CA verification, redirect refusal, 5-second
request timeout, JSON UTF-8 media type, identity encoding,
96 KiB complete byte cap, advertised length consistency and
reject non-200 status. Test uses only fake HTTP responses, no
real API, no token, no firmware HTTP client and no ESP32 writes.
The ESP-IDF C++ TLS parser must be separately designed, compiled
and tested before any runtime integration or deployment.

## Cross-layer future-only offline pipeline

tests/tryvoha-offline-pipeline-native.py loads the strictly
bounded HTTP, JSON and Kyiv-only reference contracts under
fake HTTP replies. It intentionally preserves last-known
severity when the response is missing a region or rejected.
The pipeline cannot infer provider snapshot completeness,
cannot certify fresh all-clear and does not issue network
requests. It is not production ESP32 firmware or a validated
national region provider adapter.

## Source time replay policy

A later accepted provider timestamp may replace prior states.
An older timestamp is rejected atomically. Equal timestamps
are accepted only for identical sorted/aggregated states AND
observed row count: repeating an unchanged 30-60s API cache
refreshes local last-good receive time without changing alerts.
Same timestamp with changed alert bits or different row count
is rejected. This is native domain QA, not evidence of live
provider time or an accepted ESP32 transport integration.

## Per-region observation flag

The original future-only Snapshot stores a separate fixed-size
seen array for accepted alert rows, and RegionView exposes
region_observed. No entry in the provider list is an unknown
region state unless the complete trusted national feed is
independently verified; a zero alert level is never proof of
calm by itself. Native anti-replay compares the seen mask too.
No production firmware, map or API selector uses these fields.

## Offline transport exception safety

Synthetic network errors (HTTPError, URLError, TLS validation,
timeout, short HTTP stream and connection reset) are normalized
to provider unavailable before parsing; the cross-layer model
retains its last-known alert. The simulation opens no socket.
This does not implement the ESP32 client or waive source
completeness, actual power or physical acceptance gates.

## Partial-source threat accumulation

The independent fake HTTP/JSON/region pipeline conservatively
merges partial red/yellow values into mixed. An incomplete or
unverified list can add warning evidence, but cannot lower,
clear or discard previously accepted threat evidence.
Only a future fully validated source could replace that
accumulated state. This is an offline model, not live data.

## C++ partial-source monotonic warnings

The future-only native builder now retains previously accepted
severity/whole-alert bits when any newer unverified partial
provider response omits a region or reports a weaker state.
region_observed still describes only rows in the latest poll.
Repeated identical cache responses refresh local receipt time,
but a same-timestamp contradiction still fails closed. A future
trusted full provider verifier would be required to clear these
accumulated warnings; this does not touch physical firmware.

## Cached response replay after 32-bit clock rollover

A native host fixture simulates accumulated Kyiv and oblast
alerts, repeated identical cached source timestamps across the
ESP32 millisecond counter rollover, a contradictory same-time
response, a rollback source timestamp, and a newer empty list.
It verifies that partial data cannot clear earlier warnings and
that a verified source-completeness proof is still absent.
This is not a device-level rollover test.
