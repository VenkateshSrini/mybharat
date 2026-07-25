"""Shared HOCON config loader — one function per config file, loaded once."""
from pathlib import Path
from pyhocon import ConfigFactory, ConfigTree

_CONFIG_DIR = Path(__file__).parent.parent / "config"


def load_sources() -> ConfigTree:
    return ConfigFactory.parse_file(str(_CONFIG_DIR / "sources.hocon"))


def load_indicators() -> ConfigTree:
    return ConfigFactory.parse_file(str(_CONFIG_DIR / "indicators.hocon"))
