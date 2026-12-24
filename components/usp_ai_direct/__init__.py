"""Reads the remaining limits of AI services that publish an official API."""

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import automation
from esphome.components import esp32
from esphome.const import CONF_ID

CONF_INITIAL_DELAY = "initial_delay"
CONF_ON_UPDATE = "on_update"
CONF_REFRESH_INTERVAL = "refresh_interval"

DEPENDENCIES = ["esp32"]
AUTO_LOAD = ["json", "network"]

ai_ns = cg.esphome_ns.namespace("usp_ai_direct")
AiDirectClient = ai_ns.class_("AiDirectClient", cg.Component)

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(AiDirectClient),
        cv.Optional(CONF_REFRESH_INTERVAL, default="30min"):
            cv.positive_time_period_milliseconds,
        cv.Optional(CONF_INITIAL_DELAY, default="2min"):
            cv.positive_time_period_milliseconds,
        cv.Optional(CONF_ON_UPDATE): automation.validate_automation(single=True),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config) -> None:
    """Register the background client and its update trigger."""
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    cg.add(var.set_refresh_interval(config[CONF_REFRESH_INTERVAL]))
    cg.add(var.set_initial_delay(config[CONF_INITIAL_DELAY]))
    if CONF_ON_UPDATE in config:
        await automation.build_automation(
            var.get_update_trigger(), [], config[CONF_ON_UPDATE])
    esp32.require_certificate_bundle()
    esp32.include_builtin_idf_component("esp_http_client")
    esp32.include_builtin_idf_component("esp-tls")
