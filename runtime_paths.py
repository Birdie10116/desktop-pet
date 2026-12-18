"""Resolve resource and writable-data paths for source and PyInstaller runs.

Source mode keeps the editable files next to main.py. PyInstaller one-file
builds keep read-only defaults in ``sys._MEIPASS`` and copy them to the
per-user APPDATA folder on first launch, so quotes, settings and imported
sounds survive between runs.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

APP_NAME = "DesktopPet"
SOURCE_ROOT = Path(__file__).resolve().parent


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Directory containing bundled read-only resources."""
    if is_frozen():
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle:
            return Path(bundle)
        return Path(sys.executable).resolve().parent
    return SOURCE_ROOT


def appdata_root() -> Path:
    base = os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
    return Path(base) / APP_NAME


def user_data_root() -> Path:
    """Writable root for config, quotes, sounds, models and outputs.

    In source mode these files live beside main.py for convenient development.
    In frozen mode they are in %APPDATA%\\DesktopPet so a one-file executable
    never tries to persist user edits inside its temporary extraction folder.
    """
    if is_frozen():
        return appdata_root()
    return SOURCE_ROOT


def config_path() -> Path:
    return user_data_root() / "config.json"


def quotes_path() -> Path:
    return user_data_root() / "quotes.json"


def prank_config_path() -> Path:
    return user_data_root() / "prank_config.json"


def sounds_dir() -> Path:
    return user_data_root() / "assets" / "sounds"


def instance_lock_path() -> Path:
    base = (
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("APPDATA")
        or str(Path.home())
    )
    return Path(base) / APP_NAME / "instance.lock"


def instance_server_name() -> str:
    token = hashlib.sha1(
        str(instance_lock_path()).encode("utf-8")
    ).hexdigest()[:12]
    return f"DesktopPet-SingleInstance-{token}"


def _copy_if_missing(source: Path, destination: Path) -> None:
    if destination.exists():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".part")
    try:
        temp.write_bytes(source.read_bytes())
        os.replace(temp, destination)
    except OSError:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def prepare_user_data() -> None:
    """Seed writable files from bundled defaults in a PyInstaller build.

    Existing user files are never overwritten. In source mode this is a no-op.
    Missing or unreadable paths are left to the normal loader fallbacks.
    """
    if not is_frozen():
        return
    root = user_data_root()
    resources = resource_root()
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

    for name in ("config.json", "quotes.json", "prank_config.json"):
        source = resources / name
        if source.is_file():
            _copy_if_missing(source, root / name)

    bundled_sounds = resources / "assets" / "sounds"
    if bundled_sounds.is_dir():
        destination_dir = sounds_dir()
        try:
            destination_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        for source in bundled_sounds.iterdir():
            if (
                source.is_file()
                and source.suffix.lower() in (".wav", ".mp3")
            ):
                _copy_if_missing(source, destination_dir / source.name)
