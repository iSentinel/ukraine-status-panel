"""Fuel prices of the selected region from Minfin (index.minfin.com.ua).

Example (the region is set later from the panel, see
``FuelClient::set_region``)::

    usp_fuel:
      id: fuel_client
      refresh_interval: 4h
      initial_delay: 90s
      on_update:
        then:
          - script.execute: refresh_fuel_ui
"""

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import automation
from esphome.components import esp32
from esphome.const import CONF_ID

CONF_INITIAL_DELAY = "initial_delay"
CONF_ON_UPDATE = "on_update"
CONF_REFRESH_INTERVAL = "refresh_interval"

DEPENDENCIES = ["esp32"]
AUTO_LOAD = ["network"]

fuel_ns = cg.esphome_ns.namespace("usp_fuel")
FuelClient = fuel_ns.class_("FuelClient", cg.Component)

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(FuelClient),
        # Minfin updates the prices about once a day.
        cv.Optional(CONF_REFRESH_INTERVAL, default="4h"): cv.All(
            cv.positive_time_period_milliseconds,
            cv.Range(min=cv.TimePeriod(minutes=30)),
        ),
        cv.Optional(CONF_INITIAL_DELAY, default="90s"):
            cv.positive_time_period_milliseconds,
        cv.Optional(CONF_ON_UPDATE):
            automation.validate_automation(single=True),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config) -> None:
    """Create the fuel price client and its update trigger."""
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    cg.add(var.set_refresh_interval(config[CONF_REFRESH_INTERVAL]))
    cg.add(var.set_initial_delay(config[CONF_INITIAL_DELAY]))
    if CONF_ON_UPDATE in config:
        await automation.build_automation(
            var.get_update_trigger(), [], config[CONF_ON_UPDATE]
        )
    esp32.require_certificate_bundle()
    esp32.include_builtin_idf_component("esp_http_client")
    esp32.include_builtin_idf_component("esp-tls")
