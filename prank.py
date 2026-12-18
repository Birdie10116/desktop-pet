"""Local prank data for Desktop Pet.

Everything in this module is local: quotes, feature switches, sound files and
the .petpack (zip) format. No network or AI service is used.

The UI layer lives in main.py / prank_ui.py. This module deliberately does not
import PyQt5 so its validation and pack handling can be unit-tested quickly.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path, PurePosixPath

from PIL import Image, UnidentifiedImageError

import runtime_paths

PROJECT_ROOT = runtime_paths.SOURCE_ROOT
QUOTES_PATH = runtime_paths.quotes_path()
PRANK_CONFIG_PATH = runtime_paths.prank_config_path()
SOUNDS_DIR = runtime_paths.sounds_dir()

PACK_FORMAT = "desktop-pet.petpack"
PACK_VERSION = 1
PACK_EXTENSION = ".petpack"
PACK_MANIFEST_NAME = "manifest.json"
PACK_PET_NAME = "pet.png"
PACK_QUOTES_NAME = "quotes.json"
PACK_SOUND_CONFIG_NAME = "sound_config.json"
PACK_SOUND_PREFIX = "sounds/"

MAX_QUOTES = 300
MAX_QUOTE_LENGTH = 200
SOUND_EXTENSIONS = (".mp3", ".wav")
MAX_SOUND_COUNT = 100
MAX_SOUND_BYTES = 20 * 1024 * 1024
MAX_PACK_BYTES = 80 * 1024 * 1024
MAX_PACK_UNCOMPRESSED_BYTES = 120 * 1024 * 1024
MAX_PACK_ENTRIES = 200
MAX_PACK_PET_BYTES = 20 * 1024 * 1024
MAX_PACK_QUOTES_BYTES = 2 * 1024 * 1024
MAX_PACK_SOUND_CONFIG_BYTES = 1 * 1024 * 1024
MAX_PACK_MANIFEST_BYTES = 1 * 1024 * 1024
MAX_PET_PIXELS = 16_000_000
MAX_PET_SIDE = 4096

DEFAULT_QUOTES: list[str] = [
    "我不是在发呆，我是在加载聪明。",
    "别催，程序员的头发也在加载。",
    "今天的我，依然是限量版。",
    "摸鱼不是偷懒，是给灵感充电。",
    "你可以质疑我的智商，但不能质疑我的饭量。",
    "上班的意义，就是等下班。",
    "我不是懒，我只是在节能模式。",
    "气氛都到这儿了，不如再摸会儿鱼。",
    "老板画的饼，我已经吃饱了。",
    "别碰我，我正在进行光合作用。",
    "我这个人没什么优点，就是优点特别多。",
    "听说熬夜会变丑，吓得我赶紧晚点睡。",
    "失败是成功之母，那成功他爸是谁？",
    "世上无难事，只要肯放弃。",
    "别跟我谈理想，我的理想是不上班。",
    "我最大的缺点，就是没有缺点。",
    "正在努力变强，目前只会干饭。",
    "请不要在我的世界里走来走去。",
    "一山不容二虎，除非一公一母。",
    "今天的风儿甚是喧嚣，我的肚子也是。",
    "别看我小，我的胃口可不小。",
    "我这不是普通，是限定版可爱。",
]

class PrankError(Exception):
    """可以直接展示给用户的搞怪模块错误。"""


@dataclass(frozen=True)
class SoundSettings:
    muted: bool = True
    volume: int = 60


@dataclass(frozen=True)
class PrankSettings:
    bubble_enabled: bool = True
    sound_muted: bool = True
    sound_volume: int = 60
    inertia_enabled: bool = True


DEFAULT_PRANK_SETTINGS = PrankSettings()


@dataclass(frozen=True)
class PetpackContents:
    pet_png: bytes
    quotes: list[str]
    sound_muted: bool
    sound_volume: int
    sounds: dict[str, bytes]


# ---------------------------------------------------------------------------
# Basic helpers
# ---------------------------------------------------------------------------


def _json_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def _atomic_write_text(path: Path, text: str) -> None:
    path = Path(path)
    temp = path.with_name(path.name + ".part")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp.write_text(text, encoding="utf-8")
        os.replace(temp, path)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise PrankError(f"无法保存 {path.name}：{exc}") from exc


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path = Path(path)
    temp = path.with_name(path.name + ".part")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp.write_bytes(data)
        os.replace(temp, path)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise PrankError(f"无法保存 {path.name}：{exc}") from exc


def _read_json(path: Path, description: str) -> object:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise PrankError(f"找不到 {description}。") from None
    except UnicodeDecodeError as exc:
        raise PrankError(f"{description} 不是有效的 UTF-8 文本。") from exc
    except OSError as exc:
        raise PrankError(f"无法读取 {description}：{exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise PrankError(
            f"{description} JSON 格式错误：{exc.msg}（第 {exc.lineno} 行）"
        ) from exc


def _read_bool(
    raw: dict, key: str, default: bool, issues: list[str], path: str
) -> bool:
    value = raw.get(key, default)
    if isinstance(value, bool):
        return value
    issues.append(f"{path} 必须是 true/false，已使用默认值 {str(default).lower()}")
    return default


def _read_volume(
    raw: dict, key: str, default: int, issues: list[str], path: str
) -> int:
    value = raw.get(key, default)
    if isinstance(value, bool):
        issues.append(f"{path} 必须是 0～100 的整数，已使用默认值 {default}")
        return default
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        issues.append(f"{path} 必须是 0～100 的整数，已使用默认值 {default}")
        return default
    if not math.isfinite(numeric):
        issues.append(f"{path} 必须是有限数字，已使用默认值 {default}")
        return default
    number = int(round(numeric))
    if number < 0:
        issues.append(f"{path}={number} 小于 0，已调整为 0")
        return 0
    if number > 100:
        issues.append(f"{path}={number} 大于 100，已调整为 100")
        return 100
    return number


# ---------------------------------------------------------------------------
# Prank settings
# ---------------------------------------------------------------------------


def load_prank_settings(
    path: Path = PRANK_CONFIG_PATH,
) -> tuple[PrankSettings, list[str]]:
    """Load prank_config.json; raises PrankError only for missing/broken files."""
    raw = _read_json(Path(path), "prank_config.json")
    if not isinstance(raw, dict):
        raise PrankError("prank_config.json 顶层必须是 JSON 对象。")
    issues: list[str] = []
    volume = _read_volume(
        raw, "sound_volume", 60, issues, "sound_volume"
    )
    settings = PrankSettings(
        bubble_enabled=_read_bool(
            raw, "bubble_enabled", True, issues, "bubble_enabled"
        ),
        sound_muted=_read_bool(
            raw, "sound_muted", True, issues, "sound_muted"
        ),
        sound_volume=volume,
        inertia_enabled=_read_bool(
            raw, "inertia_enabled", True, issues, "inertia_enabled"
        ),
    )
    return settings, issues


def save_prank_settings(
    settings: PrankSettings, path: Path = PRANK_CONFIG_PATH
) -> None:
    data = {
        "bubble_enabled": bool(settings.bubble_enabled),
        "sound_muted": bool(settings.sound_muted),
        "sound_volume": max(0, min(100, int(settings.sound_volume))),
        "inertia_enabled": bool(settings.inertia_enabled),
    }
    _atomic_write_text(Path(path), _json_text(data))


# ---------------------------------------------------------------------------
# Quotes
# ---------------------------------------------------------------------------


def clean_quote_text(text: object) -> str:
    if not isinstance(text, str):
        raise PrankError("语录必须是文本。")
    cleaned = text.strip()
    if not cleaned:
        raise PrankError("语录不能为空。")
    if len(cleaned) > MAX_QUOTE_LENGTH:
        raise PrankError(f"单条语录最多 {MAX_QUOTE_LENGTH} 个字符。")
    return cleaned


def _normalize_quotes_payload(payload: object) -> list[str]:
    if isinstance(payload, dict):
        if "quotes" not in payload:
            raise PrankError("语录 JSON 对象缺少 quotes 字段。")
        payload = payload["quotes"]
    if not isinstance(payload, list):
        raise PrankError("语录文件必须包含一个文本列表。")
    quotes: list[str] = []
    for index, item in enumerate(payload, start=1):
        if not isinstance(item, str):
            raise PrankError(f"第 {index} 条语录不是文本。")
        cleaned = item.strip()
        if not cleaned:
            continue
        if len(cleaned) > MAX_QUOTE_LENGTH:
            raise PrankError(
                f"第 {index} 条语录超过 {MAX_QUOTE_LENGTH} 个字符。"
            )
        quotes.append(cleaned)
        if len(quotes) > MAX_QUOTES:
            raise PrankError(f"语录最多 {MAX_QUOTES} 条。")
    return quotes


def load_quotes(path: Path = QUOTES_PATH) -> list[str]:
    raw = _read_json(Path(path), "quotes.json")
    return _normalize_quotes_payload(raw)


def save_quotes(quotes: list[str], path: Path = QUOTES_PATH) -> None:
    normalized = _normalize_quotes_payload(list(quotes))
    _atomic_write_text(Path(path), _json_text(normalized))


# ---------------------------------------------------------------------------
# Sound files
# ---------------------------------------------------------------------------


def ensure_sounds_directory(sounds_dir: Path = SOUNDS_DIR) -> None:
    try:
        Path(sounds_dir).mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PrankError(f"无法创建音效目录：{exc}") from exc


def list_sound_files(sounds_dir: Path = SOUNDS_DIR) -> list[Path]:
    directory = Path(sounds_dir)
    if not directory.is_dir():
        return []
    try:
        files = [
            entry
            for entry in directory.iterdir()
            if entry.is_file()
            and entry.suffix.lower() in SOUND_EXTENSIONS
        ]
    except OSError as exc:
        raise PrankError(f"无法读取音效目录：{exc}") from exc
    return sorted(files, key=lambda item: item.name.lower())


def _sanitize_sound_stem(stem: str) -> str:
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem)
    stem = stem.strip(" .")
    if not stem:
        stem = "sound"
    if stem.upper() in {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        stem = "sound_" + stem
    return stem[:80]


def _unique_sound_destination(filename: str, sounds_dir: Path) -> Path:
    source_name = Path(filename).name
    suffix = Path(source_name).suffix.lower()
    stem = _sanitize_sound_stem(Path(source_name).stem)
    directory = Path(sounds_dir)
    destination = directory / f"{stem}{suffix}"
    counter = 2
    while destination.exists():
        destination = directory / f"{stem}_{counter}{suffix}"
        counter += 1
    return destination


def import_sound_file(source: Path, sounds_dir: Path = SOUNDS_DIR) -> Path:
    source = Path(source)
    suffix = source.suffix.lower()
    if suffix not in SOUND_EXTENSIONS:
        raise PrankError("只支持导入 WAV 或 MP3 音效文件。")
    if not source.is_file():
        raise PrankError("找不到所选音效文件。")
    try:
        size = source.stat().st_size
    except OSError as exc:
        raise PrankError(f"无法读取音效文件：{exc}") from exc
    if size <= 0:
        raise PrankError("所选音效文件是空的。")
    if size > MAX_SOUND_BYTES:
        raise PrankError("音效文件过大（最大 20 MB）。")

    directory = Path(sounds_dir)
    ensure_sounds_directory(directory)
    try:
        existing = list_sound_files(directory)
    except PrankError:
        raise
    if len(existing) >= MAX_SOUND_COUNT:
        raise PrankError(f"音效数量最多 {MAX_SOUND_COUNT} 个。")

    destination = _unique_sound_destination(source.name, directory)
    temp = destination.with_name(destination.name + ".part")
    try:
        shutil.copyfile(source, temp)
        os.replace(temp, destination)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise PrankError(f"无法导入音效：{exc}") from exc
    return destination


def _safe_sound_path(name: str, sounds_dir: Path) -> Path:
    if (
        not isinstance(name, str)
        or not name
        or name in {".", ".."}
        or any(ch in '<>:"/\\|?*' or ord(ch) < 32 for ch in name)
        or PurePosixPath(name).name != name
        or "\\" in name
        or PurePosixPath(name).suffix.lower() not in SOUND_EXTENSIONS
    ):
        raise PrankError("非法的音效文件名。")
    directory = Path(sounds_dir).resolve()
    path = (directory / name).resolve()
    if path.parent != directory:
        raise PrankError("非法的音效文件路径。")
    return path


def delete_sound_file(name: str, sounds_dir: Path = SOUNDS_DIR) -> None:
    path = _safe_sound_path(name, sounds_dir)
    try:
        path.unlink()
    except FileNotFoundError:
        raise PrankError("音效文件不存在。") from None
    except OSError as exc:
        raise PrankError(f"无法删除音效文件：{exc}") from exc


# ---------------------------------------------------------------------------
# .petpack export / import
# ---------------------------------------------------------------------------


def _pet_png_bytes(png_bytes: bytes) -> bytes:
    if not isinstance(png_bytes, (bytes, bytearray)) or not png_bytes:
        raise PrankError("当前没有可导出的桌宠图片。")
    try:
        with Image.open(BytesIO(png_bytes)) as image:
            width, height = image.size
            if width <= 0 or height <= 0:
                raise PrankError("桌宠图片尺寸无效。")
            if width * height > MAX_PET_PIXELS or max(width, height) > MAX_PET_SIDE:
                raise PrankError("桌宠图片尺寸过大，无法使用。")
            image.load()
            rgba = image.convert("RGBA")
            output = BytesIO()
            rgba.save(output, format="PNG")
            return output.getvalue()
    except PrankError:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OverflowError,
        OSError,
        ValueError,
    ) as exc:
        raise PrankError("桌宠图片无法读取或格式无效。") from exc


def export_petpack(
    destination: Path,
    pet_png: bytes,
    quotes: list[str],
    sound_settings: SoundSettings,
    sounds_dir: Path = SOUNDS_DIR,
) -> None:
    destination = Path(destination)
    pet_data = _pet_png_bytes(pet_png)
    quote_list = _normalize_quotes_payload(list(quotes))
    volume = max(0, min(100, int(sound_settings.volume)))

    sound_entries: list[tuple[str, bytes]] = []
    try:
        files = list_sound_files(sounds_dir)
    except PrankError:
        raise
    if len(files) > MAX_SOUND_COUNT:
        raise PrankError(f"音效数量超过 {MAX_SOUND_COUNT} 个，无法导出。")
    for path in files:
        try:
            size = path.stat().st_size
            if size <= 0 or size > MAX_SOUND_BYTES:
                raise PrankError(f"音效 {path.name} 的大小不合适，无法导出。")
            name = path.name
            _safe_sound_path(name, sounds_dir)
            sound_entries.append((name, path.read_bytes()))
        except PrankError:
            raise
        except OSError as exc:
            raise PrankError(f"无法读取音效 {path.name}：{exc}") from exc
    total_sound_bytes = sum(len(data) for _name, data in sound_entries)
    if (
        total_sound_bytes
        + len(pet_data)
        + len(_json_text(quote_list).encode("utf-8"))
        > MAX_PACK_UNCOMPRESSED_BYTES
    ):
        raise PrankError("搞怪包内容过大，无法导出。")

    manifest = {
        "format": PACK_FORMAT,
        "version": PACK_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pet": PACK_PET_NAME,
        "quotes": PACK_QUOTES_NAME,
        "sound_config": PACK_SOUND_CONFIG_NAME,
        "sounds": [name for name, _data in sound_entries],
    }
    sound_config = {
        "muted": bool(sound_settings.muted),
        "volume": volume,
    }

    temp = destination.with_name(destination.name + ".part")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(
            temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            archive.writestr(PACK_MANIFEST_NAME, _json_text(manifest))
            archive.writestr(PACK_PET_NAME, pet_data)
            archive.writestr(PACK_QUOTES_NAME, _json_text(quote_list))
            archive.writestr(
                PACK_SOUND_CONFIG_NAME, _json_text(sound_config)
            )
            for name, data in sound_entries:
                archive.writestr(PACK_SOUND_PREFIX + name, data)
        os.replace(temp, destination)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise PrankError(f"无法写入搞怪包：{exc}") from exc


def _safe_zip_member(name: str) -> None:
    if not isinstance(name, str) or not name:
        raise PrankError("搞怪包包含非法文件名。")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name:
        raise PrankError("搞怪包包含非法文件路径。")


def _read_member(
    archive: zipfile.ZipFile, name: str, limit: int
) -> bytes:
    try:
        info = archive.getinfo(name)
    except KeyError:
        raise PrankError(f"搞怪包缺少 {name}。") from None
    if info.is_dir():
        raise PrankError(f"搞怪包中的 {name} 不是文件。")
    if info.file_size > limit:
        raise PrankError(f"搞怪包中的 {name} 过大。")
    try:
        with archive.open(info) as handle:
            data = handle.read(limit + 1)
    except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
        raise PrankError(f"无法读取搞怪包中的 {name}：{exc}") from exc
    if len(data) > limit:
        raise PrankError(f"搞怪包中的 {name} 过大。")
    return data


def _pack_sound_name(name: str) -> str:
    if (
        not isinstance(name, str)
        or not name
        or name in {".", ".."}
        or any(ch in '<>:"/\\|?*' or ord(ch) < 32 for ch in name)
        or PurePosixPath(name).name != name
        or "\\" in name
        or PurePosixPath(name).suffix.lower() not in SOUND_EXTENSIONS
    ):
        raise PrankError("搞怪包包含非法音效文件名。")
    return name


def _sound_config_from_payload(payload: object) -> tuple[bool, int]:
    if not isinstance(payload, dict):
        raise PrankError("搞怪包中的音效配置格式无效。")
    muted = payload.get("muted")
    volume = payload.get("volume")
    if not isinstance(muted, bool):
        raise PrankError("搞怪包中的音效配置缺少 muted 开关。")
    if isinstance(volume, bool) or not isinstance(volume, (int, float)):
        raise PrankError("搞怪包中的音效配置缺少 volume 数值。")
    if not math.isfinite(float(volume)):
        raise PrankError("搞怪包中的音效音量无效。")
    volume_int = int(round(float(volume)))
    if volume_int < 0 or volume_int > 100:
        raise PrankError("搞怪包中的音效音量超出 0～100。")
    return muted, volume_int


def read_petpack(path: Path) -> PetpackContents:
    path = Path(path)
    try:
        size = path.stat().st_size
        if size > MAX_PACK_BYTES:
            raise PrankError("搞怪包过大，无法导入。")
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_PACK_ENTRIES:
                raise PrankError("搞怪包中的文件数量过多。")
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise PrankError("搞怪包包含重复的文件名。")
            for name in names:
                _safe_zip_member(name)
            total_size = sum(info.file_size for info in infos)
            if total_size > MAX_PACK_UNCOMPRESSED_BYTES:
                raise PrankError("搞怪包解压后过大，无法导入。")

            manifest_raw = _read_member(
                archive, PACK_MANIFEST_NAME, MAX_PACK_MANIFEST_BYTES
            )
            try:
                manifest = json.loads(manifest_raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise PrankError("搞怪包 manifest.json 格式错误。") from exc
            if not isinstance(manifest, dict):
                raise PrankError("搞怪包 manifest.json 顶层必须是对象。")
            if manifest.get("format") != PACK_FORMAT:
                raise PrankError("这不是受支持的桌面宠物搞怪包。")
            if manifest.get("version") != PACK_VERSION:
                raise PrankError("搞怪包版本不受支持。")
            if manifest.get("pet") != PACK_PET_NAME:
                raise PrankError("搞怪包缺少有效的桌宠图片声明。")
            if manifest.get("quotes") != PACK_QUOTES_NAME:
                raise PrankError("搞怪包缺少有效的语录声明。")
            if manifest.get("sound_config") != PACK_SOUND_CONFIG_NAME:
                raise PrankError("搞怪包缺少有效的音效配置声明。")

            quotes_raw = _read_member(
                archive, PACK_QUOTES_NAME, MAX_PACK_QUOTES_BYTES
            )
            try:
                quotes_payload = json.loads(quotes_raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise PrankError("搞怪包 quotes.json 格式错误。") from exc
            quotes = _normalize_quotes_payload(quotes_payload)

            config_raw = _read_member(
                archive,
                PACK_SOUND_CONFIG_NAME,
                MAX_PACK_SOUND_CONFIG_BYTES,
            )
            try:
                config_payload = json.loads(config_raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise PrankError("搞怪包 sound_config.json 格式错误。") from exc
            muted, volume = _sound_config_from_payload(config_payload)

            pet_raw = _read_member(
                archive, PACK_PET_NAME, MAX_PACK_PET_BYTES
            )
            pet_data = _pet_png_bytes(pet_raw)

            sound_list = manifest.get("sounds")
            if not isinstance(sound_list, list):
                raise PrankError("搞怪包 manifest.json 缺少 sounds 列表。")
            if len(sound_list) > MAX_SOUND_COUNT:
                raise PrankError("搞怪包中的音效数量过多。")
            sounds: dict[str, bytes] = {}
            for raw_name in sound_list:
                name = _pack_sound_name(raw_name)
                if name in sounds:
                    raise PrankError("搞怪包 manifest.json 中存在重复音效名。")
                sounds[name] = _read_member(
                    archive,
                    PACK_SOUND_PREFIX + name,
                    MAX_SOUND_BYTES,
                )
                if not sounds[name]:
                    raise PrankError(f"搞怪包中的音效 {name} 是空文件。")

            return PetpackContents(
                pet_png=pet_data,
                quotes=quotes,
                sound_muted=muted,
                sound_volume=volume,
                sounds=sounds,
            )
    except PrankError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError) as exc:
        raise PrankError(f"无法读取搞怪包：{exc}") from exc


def apply_petpack(
    contents: PetpackContents,
    sounds_dir: Path = SOUNDS_DIR,
    outputs_dir: Path | None = None,
) -> Path:
    """Replace the sound library and save the imported pet image.

    Returns the saved pet PNG path. The caller is responsible for updating the
    window and for saving the imported quotes/sound settings.
    """
    if outputs_dir is None:
        raise PrankError("缺少桌宠输出目录。")
    sounds_dir = Path(sounds_dir)
    outputs_dir = Path(outputs_dir)
    ensure_sounds_directory(sounds_dir)

    # Stage the new sound library first so a write failure leaves old files.
    staged: list[tuple[Path, Path]] = []
    try:
        try:
            for name, data in contents.sounds.items():
                final_path = _safe_sound_path(name, sounds_dir)
                temp_path = final_path.with_name(final_path.name + ".part")
                temp_path.write_bytes(data)
                staged.append((temp_path, final_path))
        except OSError as exc:
            raise PrankError(f"无法写入音效：{exc}") from exc

        # Replace the library: remove old audio not in the new pack, then swap.
        keep_names = set(contents.sounds)
        try:
            existing = list_sound_files(sounds_dir)
        except PrankError:
            existing = []
        for old_path in existing:
            if old_path.name not in keep_names:
                try:
                    old_path.unlink()
                except OSError as exc:
                    raise PrankError(
                        f"无法替换旧音效 {old_path.name}：{exc}"
                    ) from exc
        for temp_path, final_path in staged:
            try:
                os.replace(temp_path, final_path)
            except OSError as exc:
                raise PrankError(
                    f"无法写入音效 {final_path.name}：{exc}"
                ) from exc
        staged.clear()
    finally:
        for temp_path, _final_path in staged:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    pet_name = (
        "pack_"
        + hashlib.sha256(contents.pet_png).hexdigest()[:8]
        + "_cutout.png"
    )
    pet_path = outputs_dir / pet_name
    _atomic_write_bytes(pet_path, contents.pet_png)
    return pet_path
