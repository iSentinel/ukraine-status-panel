
## Spotify cover lifetime

Run /root/config/.qa-venv/bin/python3 tests/spotify-artwork-retention-native.py
from the project root; use --help for options.
The runner compiles the actual publication methods, cache and playback parser
with host sanitizers. It verifies stable covers across pause, retry, rate limit,
missing player data and token refresh, plus track changes and session clearing.
Use --output-dir NEW_DIRECTORY to preserve individual case logs.
This test does not access Spotify or the physical panel.

## Running owner recovery checks

Run /root/config/.qa-venv/bin/python3 tests/progress-owner-status-native.py
from the project root. Use --help for usage. The test runs the actual audit and
copied checkpoint writer in temporary directories. ACTIVE*, IN_PROGRESS and
RUNNING ownership must reject stale stage/task/directory pointers and update
them through --from-state, while historical owner details are preserved.
The test does not contact or change the physical panel.
