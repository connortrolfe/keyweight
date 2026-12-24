"""The settings file, and the names of keys in it."""

import json

import pytest

from keyweight import config
from keyweight.keys import KEYS, get_key_code, get_key_name, key_label


def test_every_key_has_a_name_and_two_codes():
    """Names are shown everywhere, so none may be empty or shared by two keys."""
    labels = [key_label(name) for name in KEYS]
    assert all(labels) and len(set(labels)) == len(labels)
    for column in zip(*KEYS.values()):
        assert len(set(column)) == len(KEYS)
    assert all(get_key_name(get_key_code(name)) == name for name in KEYS)


@pytest.mark.parametrize("saved, name", [
    ("`", "`"), ("f6", "f6"), ("prior", "page up"),
    ("shift_l", "shift"), ("caps_lock", "caps lock"), ("~", "`"),
    ("return", "enter"), ("\x7f", "delete"), ("_", "-"),
    ("", "`"), (None, "`"), ("nonsense", "`"),
])
def test_config_trigger_names(tmp_path, monkeypatch, saved, name):
    """Names saved by older versions are repaired; bad ones become the default."""
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"trigger_key": saved, "overlay_offset_x": "x"}))
    monkeypatch.setattr(config, "CONFIG_FILE", str(path))
    loaded = config.load_config()
    assert loaded["trigger_key"] == name
    assert loaded["overlay_offset_x"] == config.DEFAULT_CONFIG["overlay_offset_x"]


@pytest.mark.parametrize("content", ["", "[]", "{", "null"])
def test_broken_config_file(tmp_path, monkeypatch, content):
    """A damaged file gives the defaults."""
    path = tmp_path / "config.json"
    path.write_text(content)
    monkeypatch.setattr(config, "CONFIG_FILE", str(path))
    assert config.load_config() == config.DEFAULT_CONFIG


def test_save_and_load(tmp_path, monkeypatch):
    """What is saved comes back, and the folder is made on the way."""
    monkeypatch.setattr(config, "CONFIG_FILE", str(tmp_path / "new" / "config.json"))
    saved = {"trigger_key": "f6", "overlay_offset_x": 12, "overlay_offset_y": -10}
    config.save_config(saved)
    assert config.load_config() == saved
