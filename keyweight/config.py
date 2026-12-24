"""The settings kept between runs, in one small JSON file."""

import json
import logging
import os

from .backend import desktop
from .keys import normalize_key_name

CONFIG_FILE = os.path.join(desktop.config_dir(), "config.json")
DEFAULT_CONFIG = {
    "trigger_key": "`",
    "overlay_offset_x": desktop.OVERLAY_OFFSET[0],
    "overlay_offset_y": desktop.OVERLAY_OFFSET[1],
}


def load_config() -> dict:
    """
    Read the config file, using the default for anything missing or unusable.

    A bad value (hand-edited, or a trigger key saved by an older version under
    a name that never worked) must not keep the program from starting.
    """
    config = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            config.update(saved)
    except FileNotFoundError:
        pass  # first run
    except (OSError, ValueError) as e:
        logging.getLogger(__name__).warning(f"Can't read {CONFIG_FILE}: {e}")

    config["trigger_key"] = (
        normalize_key_name(config["trigger_key"]) or DEFAULT_CONFIG["trigger_key"]
    )
    for name in ("overlay_offset_x", "overlay_offset_y"):
        if type(config[name]) is not int:
            config[name] = DEFAULT_CONFIG[name]
    return config


def save_config(config: dict) -> None:
    """Write the config file, replacing it whole so a crash can't truncate it."""
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        temp_file = CONFIG_FILE + ".tmp"
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        os.replace(temp_file, CONFIG_FILE)
    except OSError as e:
        logging.getLogger(__name__).warning(f"Can't save {CONFIG_FILE}: {e}")
