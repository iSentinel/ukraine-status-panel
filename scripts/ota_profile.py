"""Validate OTA source fields without resolving or exposing ESPHome secrets."""

from pathlib import Path

import yaml


def mapping(node, label):
    """Require an unambiguous YAML mapping at one checked path."""
    if not isinstance(node, yaml.MappingNode):
        raise RuntimeError(f"Expected mapping: {label}")
    result = {}
    for key, value in node.value:
        if key.tag != "tag:yaml.org,2002:str" or key.value in result:
            raise RuntimeError(f"Ambiguous mapping: {label}")
        result[key.value] = value
    return result


def field(root, *path):
    """Read one explicit path; missing values fail validation."""
    node = root
    for name in path:
        node = mapping(node, "/".join(path)).get(name)
    if node is None:
        raise RuntimeError(f"Missing field: {'/'.join(path)}")
    return node


def boolean(node, expected):
    """Match a YAML boolean, excluding strings and comments."""
    values = ("true", "yes", "on") if expected else ("false", "no", "off")
    return (
        isinstance(node, yaml.ScalarNode)
        and node.tag == "tag:yaml.org,2002:bool"
        and node.value.lower() in values
    )


def credential(node):
    """Accept a nonempty literal or secret reference without reading its value."""
    return (
        isinstance(node, yaml.ScalarNode)
        and node.tag in ("tag:yaml.org,2002:str", "!secret")
        and bool(node.value.strip())
        and "${" not in node.value
    )


def read_source(text):
    """Parse source structure without constructing custom YAML tags."""
    try:
        node = yaml.compose(text)
    except yaml.YAMLError:
        raise RuntimeError("Invalid OTA source YAML") from None
    root = mapping(node, "root")
    if any(key in root for key in ("packages", "<<", "substitution")):
        raise RuntimeError("OTA source must be a standalone resolved profile")
    return node, root


def encrypted_ota(node):
    """Require exactly one encrypted ESPHome OTA transport entry."""
    if not isinstance(node, yaml.SequenceNode) or len(node.value) != 1:
        return False
    entry = mapping(node.value[0], "ota[0]")
    if set(entry) != {"platform", "encryption"}:
        return False
    platform = entry["platform"]
    if not (isinstance(platform, yaml.ScalarNode)
            and platform.tag == "tag:yaml.org,2002:str"
            and platform.value == "esphome"):
        return False
    encryption = entry["encryption"]
    # In ESPHome 2026.10.2, the empty map inherits the secured API key.
    return isinstance(encryption, yaml.MappingNode) and not encryption.value


def validate_private_profile(config: Path, text: str) -> None:
    """Require ordinary private firmware with explicit recovery settings."""
    if "public-first-flash" in config.name:
        raise RuntimeError("public first-flash cannot be an update image")
    node, root = read_source(text)
    esp = mapping(field(node, "esphome"), "esphome")
    suffix = esp.get("name_add_mac_suffix")
    if suffix is not None and not boolean(suffix, False):
        raise RuntimeError("public first-flash device naming is forbidden")
    api = mapping(field(node, "api"), "api")
    if any(key in api for key in ("actions", "services")):
        raise RuntimeError(
            "Production OTA cannot contain API actions/services"
        )
    checks = [
        encrypted_ota(field(node, "ota")),
        boolean(
            field(
                node, "esp32", "framework", "advanced", "enable_ota_rollback"
            ),
            True,
        ),
        boolean(field(node, "web_server", "ota"), False),
        credential(field(node, "web_server", "auth", "username")),
        credential(field(node, "web_server", "auth", "password")),
        credential(field(node, "api", "encryption", "key")),
    ]
    safe = root.get("safe_mode")
    if isinstance(safe, yaml.MappingNode):
        disabled = mapping(safe, "safe_mode").get("disabled")
        checks.append(disabled is None or boolean(disabled, False))
    else:
        checks.append(
            isinstance(safe, yaml.ScalarNode)
            and safe.tag == "tag:yaml.org,2002:null"
        )
    if not all(checks):
        raise RuntimeError("Private OTA recovery/authentication policy failed")
