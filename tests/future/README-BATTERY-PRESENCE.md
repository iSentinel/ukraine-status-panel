# Battery presence and ADC voltage

The installed Waveshare ESP32-S3 panel firmware has a separate
Battery Installed configuration switch. It defaults OFF and never
infers a physical cell merely because Panel Battery Voltage is
nonzero. A non-attached charger/ADC rail may report around 4.1V.

Reproducible read-only probe after a safely powered real device:

    ../.qa-venv/bin/python3 tests/panel-battery-presence-readonly.py --help
    ../.qa-venv/bin/python3 tests/panel-battery-presence-readonly.py --address PANEL_IP --expected-version 0.115.415-dev --output /path/to/new-report.json

No Native API custom service or switch change is performed.
The output includes only the two allowlisted entity states and
is marked voltage_confirms_physical_battery=false unconditionally.
Synthetic normal/invalid-input tests:

    ../.qa-venv/bin/python3 tests/panel-battery-presence-native.py

2026-11-08 physical read-only result: setting=false, ADC=4.4032V.
The battery's physical presence is UNKNOWN, not inferred absent
from the switch alone. The SHT4x external sensor also reports
NOT DETECTED until its cable/module is verified.

Never adjust battery settings, current draw or charging modes merely
to make read-only QA pass. The physical cell and polarity must be
confirmed by the owner.
