# LCD flush outcome diagnostics (future-only)

Two new tests operate solely on host source code and synthetic LCD events:

    ../.qa-venv/bin/python3 tests/lcd-flush-outcome-native.py
    ../.qa-venv/bin/python3 tests/lcd-flush-path-evidence-static.py

The host C++ contract in lcd_flush_outcome_model.h models a single LVGL
owner and separates the LVGL release event from proof that the RGB panel
completed a frame. Tests exercise paused/non-last flush, submit failure,
normal completion, late completion, RGB restart success/failure,
duplicate/out-of-order events and high-volume frame sequences.

A successful RGB-controller restart is *not* confirmation that a specific
image reached the LCD. The existing production wait callback can release
LVGL after unsuccessful frame waits, including an unsuccessful restart.
This is an important diagnostic gap, not established proof of visible
flicker. The static source contract verifies the existing retry ordering
and semaphore cleanup; it does not execute the real driver.

To close physical flicker acceptance safely when power returns:

1. Collect a new verified voltage preflight and confirm device supply.
2. Gather user-observed flicker event timestamps/video and read-only
   per-frame submit/completion, late-recovery, hard-restart counters.
3. Match frame hardware confirmations to those event times, distinguishing
   LVGL completion from actual panel display; validate no stale counters.
4. Use source fingerprints and a separate fresh QA build only after
   explicit approval and safe power; preserve the .414 rollback.
5. Obtain physical acceptance before claiming the flicker defect fixed.

No component under tests/future is included in production firmware. The
host test is not a production build, physical probe, or OTA operation.

## Evidence-quality gate for flicker acceptance

The read-only script scripts/lcd-flicker-evidence-readiness.py checks
the saved historical .415 telemetry, UART and visual-evidence flags:

    ../.qa-venv/bin/python3 scripts/lcd-flicker-evidence-readiness.py
    ../.qa-venv/bin/python3 tests/lcd-flicker-evidence-readiness-native.py

The default conservative QA policy requests >=120 read-only samples
over >=600 seconds with <=8 seconds between samples, actual
per-frame hardware-completion counters, timestamp-aligned
frame-event evidence and explicit human review. This is only an
evidence collection threshold, NOT proof that rare flicker is absent.
The current recorded baseline produces NO_GO. Synthetic fixture
evidence can reach EVIDENCE_READY_MANUAL_REVIEW but never releases,
flashes or marks a physical bug fixed. The checker does not contact
the panel and never creates a human approval record.

## Offline frame-level event timeline (schema 1)

A future read-only device capture may supply a bounded JSONL file.
First line meta: kind=meta, schema=1, read_only=true,
source=device_readonly. Subsequent lines are event objects with
frame_id (positive integer), event (submit, hw_complete,
lvgl_ready or rgb_restart), and explicit offset-aware
timestamp_utc. Example invocation once real trace exists:

    ../.qa-venv/bin/python3 scripts/lcd-frame-event-correlate.py --trace /path/to/real-trace.jsonl --human-marker /path/to/manual-marker.json --output /path/to/new-analysis.json

The tool does not query hardware. It identifies unconfirmed LVGL
release, orphan/double or overlapping frames and restart ordering,
and shows temporal proximity to a user-observed flicker marker.
A meta string claiming device_readonly is NOT proof of device
origin, authenticated time alignment, or physical defect closure.
All outcomes keep physical_flicker_fixed=false and
may_accept_firmware=false; this parser does not create any release
evidence by itself. Existing on-device .415 does NOT emit this
new schema. A separate approved firmware/source stage would be
needed to collect real per-frame events after power restoration.

## Terminal event count, no truncated capture acceptance

The JSONL schema-1 capture now REQUIRES a terminal footer after
at least one event. The footer must be a JSON object:

    {"kind":"summary","status":"CAPTURED_NOT_VISUAL_ACCEPTANCE","read_only":true,"events":3,"dropped_events":0,"capture_complete":true}

The count is the number of frame EVENT rows, excluding metadata
and summary. Missing or mismatched footer, wrong release status,
nonstandard JSON constants, duplicate keys and ambiguous times
fail closed. A correct footer is only local file completeness,
not evidence of full hardware tracing or clock synchronization.
No firmware version currently emits this format. The analyzer
reports may_accept_firmware=false in every scenario.

## Fixed-memory future-only event ring

tests/future/lcd_frame_event_ring.h defines an original fixed
64-event ring buffer (under 1200 bytes of object storage) for
future diagnostic prototyping. Tests run only under native host
ASan/UBSan, never in installed ESP32 runtime:

    ../.qa-venv/bin/python3 tests/lcd-frame-event-ring-native.py

It stores frame ID, 32-bit monotonic tick, event kind and ordinal
without dynamic allocations. Oldest events are overwritten and
lost_events becomes positive, so this MUST be reported as an
INCOMPLETE trace. 64 events do not cover ten minutes of active
LCD work. Caller and reader must share one owner thread; this
prototype is NOT ISR-safe, inter-core safe or a hardware tracer.
Before future integration, provide an independently reviewed
interrupt-to-LVGL event transfer, a bounded export, a true
hardware-completion signal and capture correlation provenance.

## Host-only SPSC handoff and event-loss evidence

tests/future/lcd_frame_spsc_handoff.h uses a fixed 64-entry
single-producer/single-consumer bounded queue with release/acquire
atomics. Unlike the single-owner history ring, the producer
and consumer may run in separate host threads. On overflow,
the queue drops NEW events, records a sticky incomplete-capture
flag and a count. It never overwrites unconsumed events.
No heap, no unbounded blocking, and no device operations.

    ../.qa-venv/bin/python3 tests/lcd-frame-spsc-handoff-native.py

This native ASan/UBSan model is NOT an ESP32 implementation.
Before use in an IRAM_ATTR RGB ISR, independently verify actual
Xtensa atomic lock-freedom and code placement, ISR stack and
cross-core ordering, frame ID mapping and real hardware callbacks.
Never wire this host queue into current .415, flash or claim
visible flicker fixed based on these tests. A future capture
must include dropped_event_count explicitly and refuse to
treat a loss-affected trace as complete.

## Required drop accounting in the terminal JSONL footer

The SPSC host model can discard producer events when its bounded
queue is full. Counting exported rows alone therefore cannot
establish a complete trace. The source-only JSONL parser now
REQUIRES an unsigned 32-bit dropped_events count and a
capture_complete boolean equal to (dropped_events == 0).

When lost events are declared, the input remains available for
forensic analysis but the result is INCOMPLETE_CAPTURE with the
capture_event_loss anomaly. A missing/contradictory count or
flag fails parsing rather than silently claiming completeness.
A zero count means DECLARED_NO_LOSS_UNVERIFIED: it is still only
a producer claim, not authenticated physical evidence. Actual
event provenance, hardware timestamps, ISR safety, and physical
visual acceptance are all independent gates. The installed
0.115.415-dev firmware does not emit this future-only schema.

    ../.qa-venv/bin/python3 tests/lcd-frame-event-correlate-native.py

This regression exercises 10 functional cases, 17 invalid or
negative cases, and 2 actual CLI invocations, without device I/O.

## Synthetic SPSC-to-JSONL end-to-end host-only fixture

tests/lcd-frame-spsc-jsonl-export-host.cpp enqueues either a
three-event complete frame or 80 submit events into the fixed
64-slot SPSC test model. A host-only exporter writes bounded
strict JSONL metadata/events/footer using the real queue's
dropped_events and capture_complete properties.

    ../.qa-venv/bin/python3 tests/lcd-frame-spsc-jsonl-end-to-end.py

The Python test invokes the real LCD frame JSONL parser and
asserts COMPLETE-like reporting remains a claimed, unverified
host observation, while 16 dropped events become
INCOMPLETE_CAPTURE and capture_event_loss. A missing footer
is rejected. Three scenarios PASS with ASan/UBSan enabled.
The literal source=device_readonly is intentionally simulated:
the parser still marks actual_device_trace_authenticated=false.
Do not treat this as verified on-device ISR instrumentation,
physical LCD image evidence, or release permission.

## Xtensa ESP32-S3 target ISR adoption gate (NO_GO)

The original host SPSC model initially used fetch_add for
dropped-event accounting. The real Xtensa ESP32-S3 compiler
produced an unresolved __atomic_fetch_add_4 helper call.
We changed the single-producer loss counter to a local
increment followed by an atomic release store; the target
object now contains zero external __atomic_* helpers.
This does NOT establish that std::atomic itself is safe in
the ESP32 RGB ISR: for this project/toolchain, the compiler
rejects is_always_lock_free for both std::atomic<uint32_t>
and std::atomic<bool>. This is a target-specific NO_GO.

    ../.qa-venv/bin/python3 tests/lcd-frame-spsc-xtensa-syntax.py --help
    ../.qa-venv/bin/python3 tests/lcd-frame-spsc-xtensa-syntax.py

The script PASS means the safety gate detected and reported
the limitation, NOT that ISR adoption passed. It compiles
only temporary Xtensa objects using the existing ESP-IDF
compile_commands.json, then runs target nm -u and independent
lock-free compile-time assertions. No firmware image is made.
A future production design must use a reviewed, target-safe
FreeRTOS ISR-to-task mechanism (e.g. statically allocated
queue with xQueueSendFromISR) and verify IRAM placement,
producer identity, frame correspondence and load budget
before any runtime integration, image build or OTA.

## Future-only FreeRTOS static queue target probe

The actual ESP32-S3 Xtensa compiler accepts
tests/future/lcd_frame_freertos_queue_probe.cpp, which
uses xQueueCreateStatic in a task and xQueueSendFromISR
in a diagnostic callback. Queue storage is static,
capacity64, and there are no dynamic allocations in
the fixture. Compiler output and undefined FreeRTOS API
references are checked by:

    ../.qa-venv/bin/python3 tests/lcd-frame-freertos-xtensa-syntax.py

PASS means source syntax/API compilation only. It does
NOT prove linked xQueueGenericSendFromISR is in IRAM,
real interrupt latency is bounded, lost events are
reported (this prototype has NO overflow counter),
or physical frames correlate to visible LCD output.
Therefore runtime ISR integration is still NO_GO.
