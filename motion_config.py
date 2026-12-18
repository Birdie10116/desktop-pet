"""Motion settings for the desktop pet, loaded from config.json.

The module only contains Python standard-library code so it can be imported
before PyQt5 and before onnxruntime in main.py.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import runtime_paths

CONFIG_PATH = runtime_paths.config_path()


class MotionConfigError(Exception):
    """config.json 缺失、不可读或不是合法 JSON 时抛出。"""


@dataclass(frozen=True)
class BreathingSettings:
    enabled: bool = True
    period_seconds: float = 2.6
    amplitude_px: float = 3.0


@dataclass(frozen=True)
class SwaySettings:
    enabled: bool = True
    min_interval_seconds: float = 8.0
    max_interval_seconds: float = 15.0
    duration_seconds: float = 0.5
    amplitude_px: float = 4.0


@dataclass(frozen=True)
class ElasticReturnSettings:
    enabled: bool = True
    duration_ms: int = 480
    amplitude_px: float = 7.0


@dataclass(frozen=True)
class ClickBounceSettings:
    enabled: bool = True
    height_px: float = 11.0
    duration_ms: int = 280


@dataclass(frozen=True)
class MotionSettings:
    frame_interval_ms: int = 30
    breathing: BreathingSettings = field(default_factory=BreathingSettings)
    sway: SwaySettings = field(default_factory=SwaySettings)
    elastic_return: ElasticReturnSettings = field(
        default_factory=ElasticReturnSettings
    )
    click_bounce: ClickBounceSettings = field(
        default_factory=ClickBounceSettings
    )


DEFAULT_MOTION_SETTINGS = MotionSettings()


def _read_bool(
    section: dict, key: str, default: bool, issues: list[str], path: str
) -> bool:
    value = section.get(key, default)
    if isinstance(value, bool):
        return value
    issues.append(f"{path} 必须是 true/false，已使用默认值 {str(default).lower()}")
    return default


def _read_number(
    section: dict,
    key: str,
    default: float,
    minimum: float,
    maximum: float,
    issues: list[str],
    path: str,
) -> float:
    value = section.get(key, default)
    if isinstance(value, bool):
        issues.append(f"{path} 必须是数字，已使用默认值 {default}")
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        issues.append(f"{path} 必须是数字，已使用默认值 {default}")
        return default
    if not math.isfinite(number):
        issues.append(f"{path} 必须是有限数字，已使用默认值 {default}")
        return default
    if number < minimum:
        issues.append(f"{path}={number} 小于最小值 {minimum}，已调整为 {minimum}")
        return minimum
    if number > maximum:
        issues.append(f"{path}={number} 大于最大值 {maximum}，已调整为 {maximum}")
        return maximum
    return number


def _read_int(
    section: dict,
    key: str,
    default: int,
    minimum: int,
    maximum: int,
    issues: list[str],
    path: str,
) -> int:
    raw = section.get(key, default)
    if isinstance(raw, bool):
        issues.append(f"{path} 必须是整数，已使用默认值 {default}")
        return default
    try:
        number = int(round(float(raw)))
    except (TypeError, ValueError):
        issues.append(f"{path} 必须是整数，已使用默认值 {default}")
        return default
    if number < minimum:
        issues.append(f"{path}={number} 小于最小值 {minimum}，已调整为 {minimum}")
        return minimum
    if number > maximum:
        issues.append(f"{path}={number} 大于最大值 {maximum}，已调整为 {maximum}")
        return maximum
    return number


def _section(raw: dict, name: str, issues: list[str]) -> dict:
    value = raw.get(name)
    if value is None:
        return {}
    if not isinstance(value, dict):
        issues.append(f"{name} 必须是 JSON 对象，已使用默认值")
        return {}
    return value


def load_motion_settings(
    path: Path = CONFIG_PATH,
) -> tuple[MotionSettings, list[str]]:
    """读取并校验 config.json。

    文件缺失或 JSON 语法错误会抛出 MotionConfigError；字段缺失使用默认值，
    类型错误使用该字段默认值，数值超界会被钳制到安全范围并返回提示列表。
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise MotionConfigError(f"找不到 {path.name}") from None
    except OSError as exc:
        raise MotionConfigError(f"无法读取 {path.name}：{exc}") from exc

    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise MotionConfigError(
            f"{path.name} JSON 格式错误：{exc.msg}（第 {exc.lineno} 行）"
        ) from exc
    if not isinstance(raw, dict):
        raise MotionConfigError(f"{path.name} 顶层必须是 JSON 对象")

    issues: list[str] = []

    frame_interval_ms = _read_int(
        raw, "frame_interval_ms", 30, 10, 100, issues, "frame_interval_ms"
    )

    breathing_raw = _section(raw, "breathing", issues)
    breathing = BreathingSettings(
        enabled=_read_bool(
            breathing_raw, "enabled", True, issues, "breathing.enabled"
        ),
        period_seconds=_read_number(
            breathing_raw,
            "period_seconds",
            2.6,
            0.5,
            10.0,
            issues,
            "breathing.period_seconds",
        ),
        amplitude_px=_read_number(
            breathing_raw,
            "amplitude_px",
            3.0,
            0.0,
            20.0,
            issues,
            "breathing.amplitude_px",
        ),
    )

    sway_raw = _section(raw, "sway", issues)
    min_interval = _read_number(
        sway_raw,
        "min_interval_seconds",
        8.0,
        0.2,
        3600.0,
        issues,
        "sway.min_interval_seconds",
    )
    max_interval = _read_number(
        sway_raw,
        "max_interval_seconds",
        15.0,
        0.2,
        3600.0,
        issues,
        "sway.max_interval_seconds",
    )
    if max_interval < min_interval:
        issues.append(
            "sway.max_interval_seconds 小于 min_interval_seconds，"
            "已提高到 min_interval_seconds"
        )
        max_interval = min_interval
    sway = SwaySettings(
        enabled=_read_bool(sway_raw, "enabled", True, issues, "sway.enabled"),
        min_interval_seconds=min_interval,
        max_interval_seconds=max_interval,
        duration_seconds=_read_number(
            sway_raw,
            "duration_seconds",
            0.5,
            0.05,
            5.0,
            issues,
            "sway.duration_seconds",
        ),
        amplitude_px=_read_number(
            sway_raw,
            "amplitude_px",
            4.0,
            0.0,
            30.0,
            issues,
            "sway.amplitude_px",
        ),
    )

    return_raw = _section(raw, "elastic_return", issues)
    elastic_return = ElasticReturnSettings(
        enabled=_read_bool(
            return_raw,
            "enabled",
            True,
            issues,
            "elastic_return.enabled",
        ),
        duration_ms=_read_int(
            return_raw,
            "duration_ms",
            480,
            50,
            5000,
            issues,
            "elastic_return.duration_ms",
        ),
        amplitude_px=_read_number(
            return_raw,
            "amplitude_px",
            7.0,
            0.0,
            40.0,
            issues,
            "elastic_return.amplitude_px",
        ),
    )

    bounce_raw = _section(raw, "click_bounce", issues)
    click_bounce = ClickBounceSettings(
        enabled=_read_bool(
            bounce_raw, "enabled", True, issues, "click_bounce.enabled"
        ),
        height_px=_read_number(
            bounce_raw,
            "height_px",
            11.0,
            0.0,
            30.0,
            issues,
            "click_bounce.height_px",
        ),
        duration_ms=_read_int(
            bounce_raw,
            "duration_ms",
            280,
            50,
            3000,
            issues,
            "click_bounce.duration_ms",
        ),
    )

    settings = MotionSettings(
        frame_interval_ms=frame_interval_ms,
        breathing=breathing,
        sway=sway,
        elastic_return=elastic_return,
        click_bounce=click_bounce,
    )
    return settings, issues
