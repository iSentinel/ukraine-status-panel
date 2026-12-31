"""Reads the sensors of a computer from the program AIDA64."""

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import socket
from esphome.const import CONF_ID

DEPENDENCIES = ["esp32"]
AUTO_LOAD = ["network", "socket"]

aida64_ns = cg.esphome_ns.namespace("usp_aida64")
Aida64Client = aida64_ns.class_("Aida64Client", cg.Component)

CONFIG_SCHEMA = cv.All(
    cv.Schema({cv.GenerateID(): cv.declare_id(Aida64Client)}).extend(
        cv.COMPONENT_SCHEMA
    ),
    # One connection to the computer.
    socket.consume_sockets(1, "usp_aida64"),
)


async def to_code(config) -> None:
    """Register the client. Its address comes from the panel's settings."""
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
