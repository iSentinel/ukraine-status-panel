"""Register the ESP-IDF Xtensa literal-pool flag for large panel firmware."""

import esphome.codegen as cg
import esphome.config_validation as cv

CODEOWNERS = ["@ukraine-status-panel"]
DEPENDENCIES = ["esp32"]
CONFIG_SCHEMA = cv.Schema({})


async def to_code(config) -> None:
    """Avoid l32r relocation overflow in generated ESP32-S3 setup()."""
    cg.add_cxx_build_flag("-mauto-litpools")
