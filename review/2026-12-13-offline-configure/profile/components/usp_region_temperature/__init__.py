"""Open-Meteo selected-region temperature for Ukraine Status Panel."""

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import automation
from esphome.components import esp32, time
from esphome.const import CONF_ID, CONF_TIME_ID

CONF_INITIAL_DELAY = "initial_delay"
CONF_ON_UPDATE = "on_update"
CONF_REFRESH_INTERVAL = "refresh_interval"
CONF_STALE_AFTER = "stale_after"

DEPENDENCIES = ["esp32", "time", "usp_weather"]
AUTO_LOAD = ["json", "network"]

region_temp_ns = cg.esphome_ns.namespace("usp_region_temperature")
RegionTemperatureClient = region_temp_ns.class_(
    "RegionTemperatureClient", cg.Component
)


def bounded_interval(value):
    """Reject intervals that break signed 32-bit wrap comparisons."""
    interval = cv.positive_time_period_milliseconds(value)
    if interval.total_milliseconds >= 0x80000000:
        raise cv.Invalid("Regional temperature interval is too long")
    return interval


CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(RegionTemperatureClient),
        cv.Required(CONF_TIME_ID): cv.use_id(time.RealTimeClock),
        cv.Optional(
            CONF_REFRESH_INTERVAL, default="15min"
        ): bounded_interval,
        cv.Optional(
            CONF_STALE_AFTER, default="45min"
        ): bounded_interval,
        cv.Optional(
            CONF_INITIAL_DELAY, default="28s"
        ): bounded_interval,
        cv.Optional(CONF_ON_UPDATE): automation.validate_automation(
            single=True
        ),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config) -> None:
    """Register the regional temperature worker and update trigger."""
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    clock = await cg.get_variable(config[CONF_TIME_ID])
    cg.add(var.set_time_source(clock))
    cg.add(var.set_refresh_interval(config[CONF_REFRESH_INTERVAL]))
    cg.add(var.set_stale_after(config[CONF_STALE_AFTER]))
    cg.add(var.set_initial_delay(config[CONF_INITIAL_DELAY]))
    if CONF_ON_UPDATE in config:
        await automation.build_automation(
            var.get_update_trigger(), [], config[CONF_ON_UPDATE]
        )
    esp32.require_certificate_bundle()
    esp32.include_builtin_idf_component("esp_http_client")
    esp32.include_builtin_idf_component("esp-tls")
