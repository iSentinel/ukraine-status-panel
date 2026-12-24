"""Private Spotify authorization endpoint with HMAC-sealed refresh-session worker."""

import esphome.codegen as cg
import esphome.config_validation as cv
import esphome.final_validate as fv
from esphome.const import CONF_ID

DEPENDENCIES = ["web_server", "lvgl"]
auth_ns = cg.esphome_ns.namespace("usp_spotify_auth")
SpotifyAuthApi = auth_ns.class_("SpotifyAuthApi", cg.Component)

# Shared Spotify return page, published from this project on GitHub Pages.
# Every owner registers this same address in their own Spotify app.
SHARED_REDIRECT_URI = (
    "https://isentinel.github.io/ukraine-status-panel/spotify-callback/"
)


def validate_application_client_id(value):
    """Accept an empty value or a Spotify public application identifier.

    An empty value means the owner enters the Client ID later in the Web UI.
    """
    value = cv.string_strict(value)
    if not value:
        return value
    valid = 1 <= len(value) <= 128 and value.isascii() and value.isalnum()
    if not valid:
        raise cv.Invalid(
            "Spotify Client ID must be 1..128 ASCII alphanumeric characters"
        )
    return value


def validate_application_redirect(value):
    """Keep the registered return address HTTPS-only and JSON-safe."""
    value = cv.string_strict(value)
    unsafe = any(ch.isspace() or ch in '\\?#"' for ch in value)
    valid = 9 <= len(value) <= 256 and value.startswith("https://")
    if not valid or unsafe:
        raise cv.Invalid("Spotify redirect URI must be a safe HTTPS URL")
    return value


CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(SpotifyAuthApi),
        # Optional: when empty, the owner enters the Client ID in the Web UI.
        cv.Optional(
            "application_client_id", default=""
        ): validate_application_client_id,
        cv.Optional(
            "application_redirect_uri", default=SHARED_REDIRECT_URI
        ): validate_application_redirect,
        cv.Required("session_key_id"): cv.int_range(min=0, max=5),
        cv.Optional("language"): cv.returning_lambda,
        cv.Optional("artwork_presentation"): cv.returning_lambda,
        # The owner may ship the panel with no Web UI password and set one
        # later at runtime. Then the Spotify pages are as open as the rest
        # of the Web UI until a password is set. Off by default.
        cv.Optional("allow_runtime_web_password", default=False): cv.boolean,
    }
).extend(cv.COMPONENT_SCHEMA)


def validate_authenticated(config):
    """Fail closed unless the Web server has a password or the owner opted in.

    A build may skip the compiled-in password only when it explicitly sets
    allow_runtime_web_password; the password is then set from the Web UI.
    """
    if config.get("allow_runtime_web_password"):
        return config
    server = fv.full_config.get().get("web_server", {})
    auth = server.get("auth", {})
    if not auth.get("username") or not auth.get("password"):
        raise cv.Invalid(
            "Spotify authorization requires private web authentication"
        )
    return config


FINAL_VALIDATE_SCHEMA = validate_authenticated


async def to_code(config):
    """Register a handler behind the existing Digest and Origin middleware."""
    variable = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(variable, config)
    if config["application_client_id"]:
        cg.add(
            variable.set_application_client_id(config["application_client_id"])
        )
    cg.add(
        variable.set_application_redirect_uri(
            config["application_redirect_uri"]
        )
    )
    cg.add(variable.set_session_key_id(config["session_key_id"]))
    if "language" in config:
        callback = await cg.process_lambda(
            config["language"], [], return_type=cg.uint8
        )
        cg.add(variable.set_language(callback))

    if "artwork_presentation" in config:
        presenter = await cg.process_lambda(
            config["artwork_presentation"], [], return_type=cg.void
        )
        cg.add(variable.set_artwork_presenter(presenter))
