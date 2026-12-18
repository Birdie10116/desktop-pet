"""桌面宠物项目（阶段 5）。

一个透明、无边框、始终置顶的桌面宠物：左键拖动、单击弹跳反馈、右键换图/整活/退出。
支持 PNG/JPG/JPEG/WebP 图片，使用 rembg 在本机完成抠图，耗时操作在后台线程执行。
待机动效由 QTimer 驱动，参数集中在 config.json 中；语录气泡、形态整活、本地音效、
甩飞碰壁、影分身和 .petpack 搞怪包全部在本机完成，不调用任何 AI API。
"""

from __future__ import annotations

import hashlib
import io
import math
import os
import random
import sys
import threading
import time
import traceback
import urllib.request
from collections import deque
from dataclasses import dataclass, replace
from pathlib import Path

# 本地音效用 QtMultimedia 播放。Windows 上默认的 DirectShow 后端可能缺少
# MP3 解码链；优先使用系统自带的 Windows Media Foundation，可同时播放 WAV
# 和 MP3。可用环境变量覆盖用户自己指定的后端。
if os.name == "nt":
    os.environ.setdefault(
        "QT_MULTIMEDIA_PREFERRED_PLUGINS", "windowsmediafoundation"
    )

from motion_config import (
    CONFIG_PATH,
    DEFAULT_MOTION_SETTINGS,
    MotionConfigError,
    MotionSettings,
    load_motion_settings,
)
import runtime_paths

# ---------------------------------------------------------------------------
# 路径与模型配置
# ---------------------------------------------------------------------------

APP_NAME = runtime_paths.APP_NAME
APPDATA_DIR = runtime_paths.appdata_root()
MODEL_ROOT = APPDATA_DIR / "models"
OUTPUT_DIR = APPDATA_DIR / "outputs"
MODEL_NAME = "u2netp"
MODEL_FILENAME = f"{MODEL_NAME}.onnx"
MODEL_DIR = MODEL_ROOT / MODEL_NAME
MODEL_FILE = MODEL_DIR / MODEL_FILENAME
MODEL_MD5 = "8e83ca70e441ab06c318d82300c84806"

# 模型文件优先从 Hugging Face 镜像下载，失败后逐个回退，最后使用 rembg 官方
# GitHub 发布源。所有来源都必须通过上面的 MD5 校验，确保与 rembg 使用的
# u2netp 模型一致；镜像之间只是可用性/速度的备用关系。
MODEL_SOURCES = (
    (
        "Hugging Face 镜像（Heliosoph）",
        "https://hf-mirror.com/Heliosoph/u2net-onnx/resolve/main/u2netp.onnx",
    ),
    (
        "Hugging Face 镜像（xingren23）",
        "https://hf-mirror.com/xingren23/comfyflow-models/resolve/main/rembg/u2netp.onnx",
    ),
    (
        "Hugging Face 镜像（tomjackson2023）",
        "https://hf-mirror.com/tomjackson2023/rembg/resolve/main/u2netp.onnx",
    ),
    (
        "Hugging Face 镜像（nfa04）",
        "https://hf-mirror.com/nfa04/u2netp-onnx/resolve/main/u2netp.onnx",
    ),
    (
        "GitHub 官方源",
        "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx",
    ),
)

SCREEN_MARGIN = 24
DRAG_THRESHOLD = 6
CONFIG_WATCH_INTERVAL_MS = 1000
PET_DISPLAY_MAX = 280
MIN_WINDOW_WIDTH = 220
MIN_WINDOW_HEIGHT = 140
PET_SIDE_PADDING = 4
PET_BOTTOM_PADDING = 4
EMPTY_WINDOW_WIDTH = 260
EMPTY_WINDOW_HEIGHT = 170
CARD_CORNER_RADIUS = 22.0
MAX_OUTPUT_SIZE = 512
MAX_SOURCE_PIXELS = 64_000_000
SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
IMAGE_DIALOG_FILTER = (
    "图片文件 (*.png *.jpg *.jpeg *.webp);;"
    "PNG 图片 (*.png);;"
    "JPEG 图片 (*.jpg *.jpeg);;"
    "WebP 图片 (*.webp)"
)
FIRST_RUN_HINT = "首次抠图需要下载模型，请稍候"
PLACEHOLDER_TITLE = "等待上传图片"
CHANGE_IMAGE_HINT = "右键菜单 → 换图"
MATTING_UNAVAILABLE_MESSAGE = (
    "本地抠图组件不可用，请先安装 requirements.txt 中的依赖，"
    "或勾选“跳过抠图”。"
)
FONT_FAMILY = '"Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"'

# 阶段 5 搞怪整活参数（均为本地行为，不依赖网络或 AI）。
BUBBLE_INTERVAL_MIN_SECONDS = 15.0
BUBBLE_INTERVAL_MAX_SECONDS = 30.0
BUBBLE_VISIBLE_MS = 4500
CLONE_MAX = 5
CLONE_GAP = 14
CLONE_JITTER_X_PX = 1.5
CLONE_JITTER_Y_PX = 1.0
CLONE_JITTER_HZ = 4.2
MAD_SHAKE_X_PX = 2.9
MAD_SHAKE_Y_PX = 2.2
MAD_SHAKE_HZ_X = 12.5
MAD_SHAKE_HZ_Y = 10.0
INERTIA_RELEASE_SPEED = 350.0
INERTIA_MAX_SPEED = 2200.0
INERTIA_FRICTION = 1.35
INERTIA_RESTITUTION = 0.58
INERTIA_STOP_SPEED = 60.0
DRAG_VELOCITY_WINDOW_S = 0.12
DIZZY_DURATION_S = 0.9
DIZZY_AMPLITUDE_X_PX = 5.0
DIZZY_AMPLITUDE_Y_PX = 4.0
SHAPE_SCALES: dict[str | None, tuple[float, float]] = {
    None: (1.0, 1.0),
    "invert": (1.0, -1.0),
    "squash": (1.18, 0.64),
    "stretch": (0.88, 1.30),
}

# rembg 2.0.x 使用 REMBG_HOME 作为数据根目录，模型放在
# <REMBG_HOME>/models/<模型名>/。因此把根目录设为 %APPDATA%\DesktopPet，
# 模型根目录即 %APPDATA%\DesktopPet\models。
os.environ["REMBG_HOME"] = str(APPDATA_DIR)
os.environ.pop("U2NET_HOME", None)
if getattr(sys, "frozen", False):
    # PyMatting registers a disk-cached Numba function while rembg is imported.
    # A one-file build has no real source path for that locator, so disable JIT
    # caching in the packaged app. The default U2Net path uses onnxruntime for
    # inference and does not need the optional PyMatting JIT kernels.
    os.environ.setdefault("NUMBA_DISABLE_JIT", "1")

# 在 Windows 上，如果先导入 PyQt5 再导入 onnxruntime，DLL 加载顺序可能导致
# 访问冲突崩溃。先加载 onnxruntime，再导入 PyQt5；rembg 本身在后台线程中懒加载。
try:
    import onnxruntime  # noqa: F401

    ONNXRUNTIME_AVAILABLE = True
except Exception:
    ONNXRUNTIME_AVAILABLE = False

from PIL import Image, ImageOps, UnidentifiedImageError  # noqa: E402
from PyQt5.QtCore import (  # noqa: E402
    QLockFile,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt5.QtGui import (  # noqa: E402
    QColor,
    QCloseEvent,
    QContextMenuEvent,
    QCursor,
    QFont,
    QFontMetricsF,
    QHideEvent,
    QIcon,
    QImage,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QShowEvent,
)
from PyQt5.QtWidgets import (  # noqa: E402
    QApplication,
    QFileDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QWidget,
)
from PyQt5.QtMultimedia import QMediaContent, QMediaPlayer  # noqa: E402
from PyQt5.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402

import prank  # noqa: E402
from prank import SoundSettings  # noqa: E402
from prank_ui import (  # noqa: E402
    CloneWindow,
    FunSettingsDialog,
    SpeechBubbleWindow,
)


# ---------------------------------------------------------------------------
# 本地抠图与模型下载
# ---------------------------------------------------------------------------


class ProcessingError(Exception):
    """可以直接展示给用户的处理错误。"""


@dataclass(frozen=True)
class ProcessingResult:
    original_path: Path
    display_path: Path | None
    preview_png: bytes
    skipped: bool
    width: int
    height: int


class TaskSignals(QObject):
    """从后台线程向界面线程传递处理结果。"""

    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str, str)


_REMBG_LOCK = threading.RLock()
_REMBG_FUNCTIONS: tuple | None = None
_REMBG_SESSION = None


def _ensure_app_directories() -> None:
    """提前创建模型根目录与输出目录；失败时留给具体操作再报告。"""
    for directory in (MODEL_ROOT, OUTPUT_DIR):
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass


def _file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(64 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download_model_file(url: str, target: Path) -> None:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "DesktopPet/2.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        with target.open("wb") as file:
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                file.write(chunk)


def _ensure_model_file() -> Path:
    """准备 rembg 的 u2netp 模型文件，首次使用时联网下载并校验。"""
    if MODEL_FILE.is_file():
        try:
            if (
                MODEL_FILE.stat().st_size > 0
                and _file_md5(MODEL_FILE) == MODEL_MD5
            ):
                return MODEL_FILE
        except OSError:
            pass

    try:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ProcessingError("无法创建模型目录，请检查磁盘权限。") from exc

    part_file = MODEL_FILE.with_name(MODEL_FILE.name + ".part")
    failures: list[str] = []
    for label, url in MODEL_SOURCES:
        try:
            _download_model_file(url, part_file)
            if _file_md5(part_file) != MODEL_MD5:
                raise ValueError("模型文件校验失败")
            os.replace(part_file, MODEL_FILE)
            return MODEL_FILE
        except Exception as exc:
            failures.append(f"{label}: {exc}")
            try:
                part_file.unlink(missing_ok=True)
            except OSError:
                pass

    raise ProcessingError(
        "模型下载失败，请检查网络后重试，或勾选“跳过抠图”。"
    ) from RuntimeError("；".join(failures))


def _get_rembg_functions() -> tuple:
    """懒加载 rembg，避免没有图片时就加载整套推理依赖。"""
    global _REMBG_FUNCTIONS
    with _REMBG_LOCK:
        if _REMBG_FUNCTIONS is None:
            try:
                from rembg import new_session, remove
            except Exception as exc:
                raise ProcessingError(MATTING_UNAVAILABLE_MESSAGE) from exc
            _REMBG_FUNCTIONS = (new_session, remove)
        return _REMBG_FUNCTIONS


def _get_rembg_session():
    """创建并缓存本地 CPU 推理会话；模型只下载一次。"""
    global _REMBG_SESSION
    if not ONNXRUNTIME_AVAILABLE:
        raise ProcessingError(MATTING_UNAVAILABLE_MESSAGE)

    with _REMBG_LOCK:
        if _REMBG_SESSION is None:
            new_session, _remove = _get_rembg_functions()
            _ensure_model_file()
            try:
                _REMBG_SESSION = new_session(
                    MODEL_NAME, providers=["CPUExecutionProvider"]
                )
            except Exception as exc:
                raise ProcessingError(
                    "抠图模型加载失败，请重试，或勾选“跳过抠图”。"
                ) from exc
        return _REMBG_SESSION


def _load_image(path: Path) -> Image.Image:
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ProcessingError("仅支持 PNG、JPG、JPEG、WebP 图片。")
    if not path.is_file():
        raise ProcessingError("找不到所选图片文件。")

    try:
        with Image.open(path) as opened:
            if opened.width * opened.height > MAX_SOURCE_PIXELS:
                raise ProcessingError("图片尺寸过大，无法处理。")
            opened.load()
            image = ImageOps.exif_transpose(opened)
            return image.convert("RGBA")
    except ProcessingError:
        raise
    except Image.DecompressionBombError as exc:
        raise ProcessingError("图片尺寸过大，无法处理。") from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ProcessingError("无法读取图片，请换一张 PNG/JPG/WebP 图片。") from exc
    except Exception as exc:
        raise ProcessingError("图片读取失败，请换一张图片重试。") from exc


def _fit_inside(image: Image.Image, limit: int) -> Image.Image:
    """只缩小不放大，保持宽高比，使最长边不超过 limit。"""
    longest = max(image.size)
    if longest <= limit:
        return image.copy()
    ratio = limit / longest
    new_size = (
        max(1, round(image.width * ratio)),
        max(1, round(image.height * ratio)),
    )
    return image.resize(new_size, Image.Resampling.LANCZOS)


def _png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _save_cutout(png_data: bytes, original_path: Path) -> Path:
    try:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ProcessingError("无法创建输出目录，请检查磁盘权限。") from exc

    stem = (original_path.stem.strip() or "image")[:80]
    path_hash = hashlib.sha256(str(original_path).encode("utf-8")).hexdigest()[:8]
    target = OUTPUT_DIR / f"{stem}_{path_hash}_cutout.png"
    part_file = target.with_name(target.name + ".part")
    try:
        part_file.write_bytes(png_data)
        os.replace(part_file, target)
    except OSError as exc:
        try:
            part_file.unlink(missing_ok=True)
        except OSError:
            pass
        raise ProcessingError(
            "透明 PNG 保存失败，请检查磁盘空间或写入权限。"
        ) from exc
    return target


def process_uploaded_image(
    original_path: Path, skip_matting: bool
) -> ProcessingResult:
    """处理一张已选图片。

    跳过抠图：只读取原图并生成用于显示的预览，不写入抠图文件。
    正常模式：rembg 本地抠图 -> 按 alpha 外接框裁剪 -> 最长边缩至 512 内
    -> 保存透明 PNG -> 返回用于替换窗口内容的同一张图。
    """
    image = _load_image(original_path)

    if skip_matting:
        preview = _fit_inside(image, MAX_OUTPUT_SIZE)
        return ProcessingResult(
            original_path=original_path,
            display_path=None,
            preview_png=_png_bytes(preview),
            skipped=True,
            width=preview.width,
            height=preview.height,
        )

    if not ONNXRUNTIME_AVAILABLE:
        raise ProcessingError(MATTING_UNAVAILABLE_MESSAGE)

    _new_session, remove = _get_rembg_functions()
    session = _get_rembg_session()
    try:
        result = remove(image, session=session, post_process_mask=True)
    except Exception as exc:
        raise ProcessingError(
            "抠图处理失败，请换一张图片重试，或勾选“跳过抠图”。"
        ) from exc

    if not isinstance(result, Image.Image):
        raise ProcessingError("抠图结果格式异常，请重试。")
    cutout = result.convert("RGBA")

    alpha = cutout.getchannel("A")
    bbox = alpha.getbbox()
    if bbox is None:
        raise ProcessingError(
            "未识别到主体，请换一张背景更简单的图片，或勾选“跳过抠图”。"
        )
    cutout = cutout.crop(bbox)
    cutout = _fit_inside(cutout, MAX_OUTPUT_SIZE)
    png_data = _png_bytes(cutout)
    output_path = _save_cutout(png_data, original_path)

    return ProcessingResult(
        original_path=original_path,
        display_path=output_path,
        preview_png=png_data,
        skipped=False,
        width=cutout.width,
        height=cutout.height,
    )


def _run_processing_task(
    signals: TaskSignals, original_path: Path, skip_matting: bool
) -> None:
    """后台线程入口：绝不触碰任何 Qt 控件。"""
    try:
        result = process_uploaded_image(original_path, skip_matting)
    except ProcessingError as exc:
        detail = repr(exc.__cause__) if exc.__cause__ else str(exc)
        signals.failed.emit(str(exc), detail)
    except Exception:
        signals.failed.emit("处理失败，请换一张图片重试。", traceback.format_exc())
    else:
        signals.succeeded.emit(result)


# ---------------------------------------------------------------------------
# 界面
# ---------------------------------------------------------------------------


class _SingleInstanceGuard(QObject):
    """Hold the per-user lock and receive activation requests."""

    def __init__(
        self,
        lock_path: Path,
        server_name: str,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._lock_path = Path(lock_path)
        self._server_name = server_name
        self._lock = QLockFile(str(self._lock_path))
        self._lock.setStaleLockTime(30000)
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._handle_connections)
        self._activation_callback = None
        self._pending_activation = False

    def acquire(self) -> bool:
        try:
            self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        if not self._lock.tryLock(0):
            return False

        # We own the lock, so any local server with this name is stale.
        QLocalServer.removeServer(self._server_name)
        if not self._server.listen(self._server_name):
            QLocalServer.removeServer(self._server_name)
            self._server.listen(self._server_name)
        return True

    def set_activation_callback(self, callback) -> None:
        self._activation_callback = callback
        if self._pending_activation:
            self._pending_activation = False
            self._activate()

    def _handle_connections(self) -> None:
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is None:
                continue
            try:
                socket.waitForReadyRead(300)
                payload = bytes(socket.readAll())
            except Exception:
                payload = b""
            finally:
                try:
                    socket.disconnectFromServer()
                except Exception:
                    pass
            if b"activate" in payload:
                self._request_activation()

    def _request_activation(self) -> None:
        if self._activation_callback is None:
            self._pending_activation = True
            return
        self._activate()

    def _activate(self) -> None:
        if self._activation_callback is not None:
            self._activation_callback()

    def close(self) -> None:
        self._server.close()
        self._lock.unlock()


def _notify_existing_instance(
    server_name: str, timeout_seconds: float = 8.0
) -> bool:
    """Ask the running instance to activate its pet; retry during startup."""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        socket = QLocalSocket()
        socket.connectToServer(server_name)
        if socket.waitForConnected(250):
            try:
                socket.write(b"activate\n")
                socket.flush()
                socket.waitForBytesWritten(500)
                socket.disconnectFromServer()
            except Exception:
                pass
            return True
        socket.abort()
        time.sleep(0.08)
    return False


class DesktopPetWindow(QWidget):
    """透明、无边框、始终置顶的桌面宠物窗口。

    没有图片时显示等待换图的小卡片；加载图片后窗口只显示透明角色本身。
    左键按住拖拽；不拖动的左键单击触发弹跳、语录和音效；右键菜单提供换图、
    跳过抠图、形态整活、影分身、搞怪包和退出。待机呼吸、随机微晃、拖拽回位、
    单击弹跳、甩飞碰壁、分身同步抖动均由 QTimer 推进，不修改源图片文件。
    """

    def __init__(
        self,
        config_path: Path | None = None,
        quotes_path: Path | None = None,
        prank_config_path: Path | None = None,
        sounds_dir: Path | None = None,
    ) -> None:
        super().__init__()
        self.original_path: Path | None = None
        self.displayed_path: Path | None = None
        self._skip_matting = False
        self._task_running = False
        self._worker_thread: threading.Thread | None = None
        self._last_dir = self._default_start_directory()

        self._pet_image_png: bytes | None = None
        self._pet_pixmap: QPixmap | None = None
        self._pressed = False
        self._dragging = False
        self._press_global = QPoint()
        self._last_move_global = QPoint()
        self._last_drag_delta = QPoint()
        self._drag_velocity_samples: deque[tuple[float, QPoint]] = deque(
            maxlen=20
        )
        self._drag_offset = QPoint()
        self._base_pos = QPoint(0, 0)

        self._config_path = (
            Path(config_path) if config_path is not None else CONFIG_PATH
        )
        self._config_signature: tuple[int, int] | None = None
        self._motion_config = DEFAULT_MOTION_SETTINGS
        self._initial_config_notice: str | None = None
        self._load_initial_config()

        self._quotes_path = (
            Path(quotes_path) if quotes_path is not None else prank.QUOTES_PATH
        )
        self._prank_config_path = (
            Path(prank_config_path)
            if prank_config_path is not None
            else prank.PRANK_CONFIG_PATH
        )
        self._sounds_dir = (
            Path(sounds_dir) if sounds_dir is not None else prank.SOUNDS_DIR
        )
        self._prank_settings = prank.DEFAULT_PRANK_SETTINGS
        self._quotes: list[str] = list(prank.DEFAULT_QUOTES)
        self._sound_files: list[Path] = []
        self._initial_prank_notice: str | None = None
        self._load_prank_data()

        # 形态、滤镜与搞怪运动状态。
        self._shape_mode: str | None = None
        self._color_mode: str | None = None
        self._mad_mode = False
        self._mad_offset_x = 0.0
        self._mad_offset_y = 0.0
        self._dizzy_until = 0.0
        self._dizzy_offset_x = 0.0
        self._dizzy_offset_y = 0.0
        self._inertia_active = False
        self._inertia_velocity = QPointF(0.0, 0.0)
        self._filtered_pixmap_cache: dict[str, QPixmap] = {}
        self._clone_windows: list[tuple[CloneWindow, QPoint]] = []
        self._bubble: SpeechBubbleWindow | None = None
        self._settings_dialog: FunSettingsDialog | None = None
        self._last_quote_text = ""

        # QTimer 驱动的动效状态。
        self._breath_phase = 0.0
        self._breath_offset_y = 0.0
        self._sway_active = False
        self._sway_elapsed = 0.0
        self._sway_duration_s = 0.0
        self._sway_amplitude_px = 0.0
        self._sway_direction = 1
        self._sway_offset_x = 0.0
        self._next_sway_at = 0.0
        self._bounce_elapsed: float | None = None
        self._bounce_duration_s = 0.0
        self._bounce_height_px = 0.0
        self._bounce_offset_y = 0.0
        self._spring_active = False
        self._spring_elapsed = 0.0
        self._spring_duration_s = 0.0
        self._spring_start_x = 0.0
        self._spring_start_y = 0.0
        self._spring_offset_x = 0.0
        self._spring_offset_y = 0.0
        self._last_tick_time = time.monotonic()

        _ensure_app_directories()

        # 信号对象不设置父对象，避免后台线程完成时它已被 Qt 销毁。
        self._signals = TaskSignals()
        self._signals.succeeded.connect(
            self._on_task_succeeded, Qt.QueuedConnection
        )
        self._signals.failed.connect(self._on_task_failed, Qt.QueuedConnection)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)

        self._setup_window()
        self._setup_toast()
        self._move_to_top_right()
        self._update_tooltip()
        self.setCursor(Qt.OpenHandCursor)

        self._media_player = QMediaPlayer(self)
        self._media_player.setVolume(self._prank_settings.sound_volume)

        self._motion_timer = QTimer(self)
        self._motion_timer.setInterval(self._motion_config.frame_interval_ms)
        self._motion_timer.timeout.connect(self._on_motion_tick)
        self._config_watch_timer = QTimer(self)
        self._config_watch_timer.setInterval(CONFIG_WATCH_INTERVAL_MS)
        self._config_watch_timer.timeout.connect(self._reload_config_if_changed)
        self._bubble_schedule_timer = QTimer(self)
        self._bubble_schedule_timer.setSingleShot(True)
        self._bubble_schedule_timer.timeout.connect(self._on_bubble_timeout)
        self._bubble_hide_timer = QTimer(self)
        self._bubble_hide_timer.setSingleShot(True)
        self._bubble_hide_timer.timeout.connect(self._hide_bubble)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._close_fun_windows)

    @staticmethod
    def _default_start_directory() -> str:
        pictures = Path.home() / "Pictures"
        return str(pictures if pictures.is_dir() else Path.home())

    # -- 配置加载与热更新 -------------------------------------------------

    def _read_config_signature(self) -> tuple[int, int] | None:
        try:
            info = self._config_path.stat()
        except OSError:
            return None
        return (info.st_mtime_ns, info.st_size)

    def _load_initial_config(self) -> None:
        try:
            settings, issues = load_motion_settings(self._config_path)
        except MotionConfigError:
            self._motion_config = DEFAULT_MOTION_SETTINGS
            self._initial_config_notice = (
                "config.json 无法读取，已使用默认动效参数。"
            )
        else:
            self._motion_config = settings
            if issues:
                self._initial_config_notice = (
                    "config.json 部分参数无效，已自动调整。"
                )
        self._config_signature = self._read_config_signature()

    def _load_prank_data(self) -> None:
        notices: list[str] = []
        try:
            settings, issues = prank.load_prank_settings(
                self._prank_config_path
            )
        except prank.PrankError:
            settings = prank.DEFAULT_PRANK_SETTINGS
            notices.append("prank_config.json 无法读取，已使用默认搞怪设置。")
        else:
            if issues:
                notices.append("prank_config.json 部分字段无效，已自动调整。")
        self._prank_settings = settings

        try:
            self._quotes = prank.load_quotes(self._quotes_path)
        except prank.PrankError:
            self._quotes = list(prank.DEFAULT_QUOTES)
            notices.append("quotes.json 无法读取，已使用内置语录。")

        try:
            self._sound_files = prank.list_sound_files(self._sounds_dir)
        except prank.PrankError:
            self._sound_files = []
            notices.append("音效目录读取失败。")

        self._initial_prank_notice = " ".join(notices) if notices else None

    def _notify_config_problem(self, message: str) -> None:
        # 不覆盖正在进行的“处理中…”提示。
        if not self._task_running:
            self._show_toast(message, 4000)

    def _reload_config_if_changed(self) -> None:
        signature = self._read_config_signature()
        if signature == self._config_signature:
            return
        self._config_signature = signature
        if signature is None:
            return

        try:
            settings, issues = load_motion_settings(self._config_path)
        except MotionConfigError:
            self._notify_config_problem(
                "config.json 更新失败，继续使用当前动效参数。"
            )
            return

        self._apply_motion_settings(settings)
        if issues:
            self._notify_config_problem(
                "config.json 部分参数无效，已自动调整。"
            )

    def _apply_motion_settings(self, settings: MotionSettings) -> None:
        old = self._motion_config
        self._motion_config = settings
        if settings.frame_interval_ms != old.frame_interval_ms:
            self._motion_timer.setInterval(settings.frame_interval_ms)

        now = time.monotonic()
        sway = settings.sway
        if not sway.enabled:
            self._sway_active = False
            self._sway_offset_x = 0.0
        elif (
            not old.sway.enabled
            or sway.min_interval_seconds != old.sway.min_interval_seconds
            or sway.max_interval_seconds != old.sway.max_interval_seconds
        ):
            self._schedule_next_sway(now)

        if not settings.breathing.enabled:
            self._breath_phase = 0.0
            self._breath_offset_y = 0.0

        if not settings.click_bounce.enabled and self._bounce_elapsed is not None:
            self._bounce_elapsed = None
            self._bounce_offset_y = 0.0
        if not settings.elastic_return.enabled and self._spring_active:
            self._spring_active = False
            self._spring_offset_x = 0.0
            self._spring_offset_y = 0.0

        self._apply_motion_position()

    # -- 窗口生命周期与初始化 ---------------------------------------------

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        now = time.monotonic()
        self._base_pos = self.pos()
        self._last_tick_time = now
        self._schedule_next_sway(now)
        self._motion_timer.start(self._motion_config.frame_interval_ms)
        self._config_watch_timer.start(CONFIG_WATCH_INTERVAL_MS)
        self._schedule_next_bubble(now)

        for clone, _offset in self._clone_windows:
            clone.show()
        self._sync_overlay_windows(now)

        notices = [
            notice
            for notice in (
                self._initial_config_notice,
                self._initial_prank_notice,
            )
            if notice
        ]
        self._initial_config_notice = None
        self._initial_prank_notice = None
        if notices:
            self._show_toast("\n".join(notices), 5000)

    def hideEvent(self, event: QHideEvent) -> None:
        self._motion_timer.stop()
        self._config_watch_timer.stop()
        self._bubble_schedule_timer.stop()
        self._bubble_hide_timer.stop()
        self._hide_bubble()
        for clone, _offset in self._clone_windows:
            clone.hide()
        if self._settings_dialog is not None:
            self._settings_dialog.hide()
        self._media_player.stop()
        if not self._pressed:
            self._reset_active_motion(time.monotonic())
        super().hideEvent(event)

    def activate_from_secondary(self) -> None:
        """Bring the existing pet forward when another launch is attempted."""
        self.show()
        self.raise_()
        self.activateWindow()
        if os.name == "nt":
            try:
                import ctypes

                user32 = ctypes.windll.user32
                hwnd = int(self.winId())
                user32.ShowWindow(hwnd, 5)  # SW_SHOW
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)
            except Exception:
                pass

    def _setup_window(self) -> None:
        self.setWindowTitle("桌面宠物")
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(EMPTY_WINDOW_WIDTH, EMPTY_WINDOW_HEIGHT)
        self.setAccessibleName("桌面宠物")

    def _setup_toast(self) -> None:
        self._toast = QLabel(self)
        self._toast.setObjectName("toastLabel")
        self._toast.setTextFormat(Qt.PlainText)
        self._toast.setAlignment(Qt.AlignCenter)
        self._toast.setWordWrap(True)
        self._toast.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._toast.setStyleSheet(
            f"""
            QLabel#toastLabel {{
                color: rgba(255, 255, 255, 245);
                background-color: rgba(15, 23, 42, 228);
                border: 1px solid rgba(255, 255, 255, 48);
                border-radius: 10px;
                padding: 6px 10px;
                font-family: {FONT_FAMILY};
                font-size: 13px;
            }}
            """
        )
        self._toast.hide()

    def _is_model_ready(self) -> bool:
        try:
            return MODEL_FILE.is_file() and MODEL_FILE.stat().st_size > 0
        except OSError:
            return False

    def _placeholder_lines(self) -> tuple[str, ...]:
        lines = [PLACEHOLDER_TITLE]
        if self._skip_matting:
            lines.append("已开启“跳过抠图”")
        elif not self._is_model_ready():
            lines.append(FIRST_RUN_HINT)
        lines.append(CHANGE_IMAGE_HINT)
        return tuple(lines)

    def _move_to_top_right(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()
        x = available.x() + available.width() - self.width() - SCREEN_MARGIN
        y = available.y() + SCREEN_MARGIN
        self.move(x, y)
        self._base_pos = QPoint(x, y)

    # -- 窗口尺寸与位置 ---------------------------------------------------

    def _move_preserving_anchor(self, new_width: int, new_height: int) -> None:
        """换图导致窗口尺寸变化时保持中心不动，并限制在当前屏幕内。"""
        if not self._pressed:
            self._reset_active_motion(time.monotonic())
        anchor = self.frameGeometry().center()
        self.setFixedSize(new_width, new_height)

        x = anchor.x() - new_width // 2
        y = anchor.y() - new_height // 2
        screen = QApplication.screenAt(anchor)
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            min_x = area.x() + SCREEN_MARGIN
            max_x = area.x() + area.width() - new_width - SCREEN_MARGIN
            if max_x < min_x:
                x = area.x() + (area.width() - new_width) // 2
            else:
                x = min(max(x, min_x), max_x)

            min_y = area.y() + SCREEN_MARGIN
            max_y = area.y() + area.height() - new_height - SCREEN_MARGIN
            if max_y < min_y:
                y = area.y() + (area.height() - new_height) // 2
            else:
                y = min(max(y, min_y), max_y)

        self.move(x, y)
        self._base_pos = QPoint(x, y)
        self._last_tick_time = time.monotonic()

        # 如果图片在用户按住拖拽期间加载完成，重新对齐拖拽偏移。
        if self._pressed:
            self._drag_offset = QCursor.pos() - self.frameGeometry().topLeft()

    @staticmethod
    def _window_size_for_pixmap(
        pixmap: QPixmap, shape_mode: str | None = None
    ) -> tuple[int, int]:
        scale_x, scale_y = SHAPE_SCALES.get(shape_mode, (1.0, 1.0))
        content_width = math.ceil(pixmap.width() * abs(scale_x))
        content_height = math.ceil(pixmap.height() * abs(scale_y))
        width = max(
            MIN_WINDOW_WIDTH, content_width + PET_SIDE_PADDING * 2
        )
        height = max(
            MIN_WINDOW_HEIGHT,
            content_height + PET_BOTTOM_PADDING,
        )
        return width, height

    def _refresh_pet_geometry(self) -> None:
        """按当前形态重新计算窗口尺寸，并同步气泡和分身。"""
        if self._pet_pixmap is not None:
            target_width, target_height = self._window_size_for_pixmap(
                self._pet_pixmap, self._shape_mode
            )
            if (target_width, target_height) != (
                self.width(),
                self.height(),
            ):
                self._move_preserving_anchor(target_width, target_height)
            if self._clone_windows:
                self._rebuild_clones()
        self._sync_overlay_windows()
        self.update()

    def _apply_pet_pixmap(self, pixmap: QPixmap) -> None:
        pet = pixmap
        if pet.width() > PET_DISPLAY_MAX or pet.height() > PET_DISPLAY_MAX:
            pet = pet.scaled(
                PET_DISPLAY_MAX,
                PET_DISPLAY_MAX,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        self._pet_pixmap = pet
        self._filtered_pixmap_cache.clear()
        self._refresh_pet_geometry()

    def _update_tooltip(self) -> None:
        lines = ["左键拖动 · 单击互动 · 右键菜单"]
        if self._skip_matting:
            lines.append("跳过抠图：已开启")
        if self.original_path is not None:
            lines.append(f"原图：{self.original_path}")
        self.setToolTip("\n".join(lines))

    # -- QTimer 动效 ------------------------------------------------------

    def _schedule_next_sway(self, now: float) -> None:
        sway = self._motion_config.sway
        low = max(0.0, sway.min_interval_seconds)
        high = max(low, sway.max_interval_seconds)
        self._next_sway_at = now + random.uniform(low, high)

    def _reset_active_motion(self, now: float) -> None:
        """停止并清零当前所有位移，回到基准位置。"""
        self._inertia_active = False
        self._inertia_velocity = QPointF(0.0, 0.0)
        self._dizzy_until = 0.0
        self._dizzy_offset_x = 0.0
        self._dizzy_offset_y = 0.0
        self._mad_offset_x = 0.0
        self._mad_offset_y = 0.0
        self._drag_velocity_samples.clear()
        self._bounce_elapsed = None
        self._bounce_offset_y = 0.0
        self._spring_active = False
        self._spring_offset_x = 0.0
        self._spring_offset_y = 0.0
        self._sway_active = False
        self._sway_elapsed = 0.0
        self._sway_offset_x = 0.0
        self._breath_phase = 0.0
        self._breath_offset_y = 0.0
        self._last_tick_time = now
        if not self._pressed and self.pos() != self._base_pos:
            self.move(self._base_pos)
        self._sync_overlay_windows(now)
        self._schedule_next_sway(now)

    def _start_sway(self, now: float) -> None:
        sway = self._motion_config.sway
        self._schedule_next_sway(now)
        if (
            not sway.enabled
            or sway.amplitude_px <= 0
            or sway.duration_seconds <= 0
        ):
            return
        self._sway_active = True
        self._sway_elapsed = 0.0
        self._sway_duration_s = sway.duration_seconds
        self._sway_amplitude_px = sway.amplitude_px
        self._sway_direction = random.choice((-1, 1))
        self._sway_offset_x = 0.0

    def _start_click_bounce(self) -> None:
        bounce = self._motion_config.click_bounce
        self._bounce_offset_y = 0.0
        if (
            not bounce.enabled
            or bounce.height_px <= 0
            or bounce.duration_ms <= 0
        ):
            self._bounce_elapsed = None
            return
        self._bounce_elapsed = 0.0
        self._bounce_height_px = bounce.height_px
        self._bounce_duration_s = bounce.duration_ms / 1000.0

    def _start_elastic_return(self, drag_vector: QPoint) -> None:
        settings = self._motion_config.elastic_return
        self._spring_active = False
        self._spring_offset_x = 0.0
        self._spring_offset_y = 0.0
        if (
            not settings.enabled
            or settings.amplitude_px <= 0
            or settings.duration_ms <= 0
        ):
            return

        dx = drag_vector.x()
        dy = drag_vector.y()
        if dx == 0 and dy == 0:
            # 如果用户拖出去又回到了起点，则沿用最后一次移动方向。
            dx = self._last_drag_delta.x()
            dy = self._last_drag_delta.y()
        magnitude = max(abs(dx), abs(dy))
        if magnitude <= 0:
            return

        # 松手瞬间先向拖动的反方向“欠身”，再以衰减振荡回到松手位置。
        unit_x = dx / magnitude
        unit_y = dy / magnitude
        self._spring_start_x = -unit_x * settings.amplitude_px
        self._spring_start_y = -unit_y * settings.amplitude_px
        self._spring_elapsed = 0.0
        self._spring_duration_s = settings.duration_ms / 1000.0
        self._spring_active = True

    # -- 甩飞、碰壁与眩晕 --------------------------------------------------

    def _release_velocity(
        self, release_pos: QPoint, now: float
    ) -> QPointF:
        cutoff = now - DRAG_VELOCITY_WINDOW_S
        recent = [
            sample
            for sample in self._drag_velocity_samples
            if sample[0] >= cutoff
        ]
        if recent:
            start_time, start_pos = recent[0]
        else:
            start_time, start_pos = now, release_pos
        elapsed = now - start_time
        if elapsed <= 0.005:
            return QPointF(0.0, 0.0)
        velocity_x = (release_pos.x() - start_pos.x()) / elapsed
        velocity_y = (release_pos.y() - start_pos.y()) / elapsed
        speed = math.hypot(velocity_x, velocity_y)
        if speed <= 0.0:
            return QPointF(0.0, 0.0)
        scale = min(1.0, INERTIA_MAX_SPEED / speed)
        return QPointF(velocity_x * scale, velocity_y * scale)

    def _start_inertia(self, velocity: QPointF, now: float) -> None:
        self._inertia_active = True
        self._inertia_velocity = QPointF(velocity)
        self._spring_active = False
        self._spring_offset_x = 0.0
        self._spring_offset_y = 0.0
        self._dizzy_until = 0.0
        self._dizzy_offset_x = 0.0
        self._dizzy_offset_y = 0.0
        self._last_tick_time = now
        self._schedule_next_sway(now)

    def _inertia_bounds(self) -> tuple[int, int, int, int] | None:
        center = self._base_pos + QPoint(
            self.width() // 2, self.height() // 2
        )
        screen = QApplication.screenAt(center)
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return None
        area = screen.availableGeometry()
        left = area.x()
        top = area.y()
        right = max(left, area.x() + area.width() - self.width())
        bottom = max(top, area.y() + area.height() - self.height())
        return left, top, right, bottom

    def _trigger_dizzy(self, now: float) -> None:
        self._dizzy_until = now + DIZZY_DURATION_S

    def _advance_inertia(self, dt: float, now: float) -> None:
        if not self._inertia_active:
            return
        velocity_x = self._inertia_velocity.x()
        velocity_y = self._inertia_velocity.y()
        x = self._base_pos.x() + round(velocity_x * dt)
        y = self._base_pos.y() + round(velocity_y * dt)
        bounds = self._inertia_bounds()
        hit = False
        if bounds is not None:
            left, top, right, bottom = bounds
            if x < left:
                x = left
                if velocity_x < 0.0:
                    velocity_x = -velocity_x * INERTIA_RESTITUTION
                hit = True
            elif x > right:
                x = right
                if velocity_x > 0.0:
                    velocity_x = -velocity_x * INERTIA_RESTITUTION
                hit = True
            if y < top:
                y = top
                if velocity_y < 0.0:
                    velocity_y = -velocity_y * INERTIA_RESTITUTION
                hit = True
            elif y > bottom:
                y = bottom
                if velocity_y > 0.0:
                    velocity_y = -velocity_y * INERTIA_RESTITUTION
                hit = True

        self._base_pos = QPoint(x, y)
        decay = max(0.0, 1.0 - INERTIA_FRICTION * dt)
        velocity_x *= decay
        velocity_y *= decay
        self._inertia_velocity = QPointF(velocity_x, velocity_y)
        if hit:
            self._trigger_dizzy(now)
        if math.hypot(velocity_x, velocity_y) < INERTIA_STOP_SPEED:
            self._inertia_active = False
            self._inertia_velocity = QPointF(0.0, 0.0)
            self._schedule_next_sway(now)

    @staticmethod
    def _bounce_curve(progress: float, height: float) -> float:
        if progress < 0.32:
            return -height * (progress / 0.32)
        if progress < 0.66:
            return -height * (1.0 - (progress - 0.32) / 0.34)
        if progress < 0.82:
            return -height * 0.28 * ((progress - 0.66) / 0.16)
        return -height * 0.28 * (1.0 - (progress - 0.82) / 0.18)

    def _on_motion_tick(self) -> None:
        now = time.monotonic()
        dt = now - self._last_tick_time
        self._last_tick_time = now
        if dt < 0.0:
            dt = 0.0
        dt = min(dt, 0.1)

        if self._pressed:
            return

        settings = self._motion_config

        if self._inertia_active:
            self._advance_inertia(dt, now)

        breathing = settings.breathing
        if breathing.enabled and breathing.period_seconds > 0:
            self._breath_phase = (
                self._breath_phase
                + 2.0 * math.pi * dt / breathing.period_seconds
            ) % (2.0 * math.pi)
            self._breath_offset_y = (
                breathing.amplitude_px * math.sin(self._breath_phase)
            )
        else:
            self._breath_phase = 0.0
            self._breath_offset_y = 0.0

        if self._sway_active:
            self._sway_elapsed += dt
            if self._sway_elapsed >= self._sway_duration_s:
                self._sway_active = False
                self._sway_offset_x = 0.0
            else:
                progress = self._sway_elapsed / self._sway_duration_s
                self._sway_offset_x = (
                    self._sway_amplitude_px
                    * self._sway_direction
                    * math.sin(math.pi * progress)
                )
        else:
            self._sway_offset_x = 0.0

        if self._bounce_elapsed is not None:
            self._bounce_elapsed += dt
            if self._bounce_elapsed >= self._bounce_duration_s:
                self._bounce_elapsed = None
                self._bounce_offset_y = 0.0
            else:
                self._bounce_offset_y = self._bounce_curve(
                    self._bounce_elapsed / self._bounce_duration_s,
                    self._bounce_height_px,
                )

        if self._spring_active:
            self._spring_elapsed += dt
            if self._spring_elapsed >= self._spring_duration_s:
                self._spring_active = False
                self._spring_offset_x = 0.0
                self._spring_offset_y = 0.0
            else:
                progress = self._spring_elapsed / self._spring_duration_s
                envelope = (1.0 - progress) * math.cos(
                    1.5 * math.pi * progress
                )
                self._spring_offset_x = self._spring_start_x * envelope
                self._spring_offset_y = self._spring_start_y * envelope

        if self._mad_mode:
            self._mad_offset_x = MAD_SHAKE_X_PX * (
                0.72 * math.sin(2.0 * math.pi * MAD_SHAKE_HZ_X * now)
                + 0.28
                * math.sin(
                    2.0 * math.pi * (MAD_SHAKE_HZ_X * 1.7) * now + 0.7
                )
            )
            self._mad_offset_y = MAD_SHAKE_Y_PX * math.sin(
                2.0 * math.pi * MAD_SHAKE_HZ_Y * now + 1.1
            )
        else:
            self._mad_offset_x = 0.0
            self._mad_offset_y = 0.0

        if now < self._dizzy_until:
            remaining = max(0.0, self._dizzy_until - now)
            fraction = min(1.0, remaining / DIZZY_DURATION_S)
            self._dizzy_offset_x = (
                DIZZY_AMPLITUDE_X_PX
                * fraction
                * math.sin(2.0 * math.pi * 10.0 * now)
            )
            self._dizzy_offset_y = (
                DIZZY_AMPLITUDE_Y_PX
                * fraction
                * math.sin(2.0 * math.pi * 12.0 * now + 0.7)
            )
        else:
            self._dizzy_offset_x = 0.0
            self._dizzy_offset_y = 0.0

        if (
            settings.sway.enabled
            and not self._sway_active
            and self._bounce_elapsed is None
            and not self._spring_active
            and not self._inertia_active
            and now >= self._dizzy_until
            and now >= self._next_sway_at
        ):
            self._start_sway(now)

        self._apply_motion_position()

    def _apply_motion_position(self) -> None:
        if self._pressed:
            return
        offset_x = (
            self._sway_offset_x
            + self._spring_offset_x
            + self._mad_offset_x
            + self._dizzy_offset_x
        )
        offset_y = (
            self._breath_offset_y
            + self._bounce_offset_y
            + self._spring_offset_y
            + self._mad_offset_y
            + self._dizzy_offset_y
        )
        target = self._base_pos + QPoint(round(offset_x), round(offset_y))
        if self.pos() != target:
            self.move(target)
        self._sync_overlay_windows()

    # -- 形态整活与一键恢复 -----------------------------------------------

    def _set_shape_mode(self, mode: str | None) -> None:
        if mode not in SHAPE_SCALES or mode == self._shape_mode:
            return
        if mode is not None and self._pet_pixmap is None:
            return
        self._shape_mode = mode
        self._reset_active_motion(time.monotonic())
        self._refresh_pet_geometry()

    def _set_color_mode(self, mode: str | None) -> None:
        if mode not in (None, "gray", "red") or mode == self._color_mode:
            return
        if mode is not None and self._pet_pixmap is None:
            return
        self._color_mode = mode
        self.update()
        for clone, _offset in self._clone_windows:
            clone.update()

    def _set_mad_mode(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled and self._pet_pixmap is None:
            return
        if enabled == self._mad_mode:
            return
        self._mad_mode = enabled
        if not enabled:
            self._mad_offset_x = 0.0
            self._mad_offset_y = 0.0
            self._apply_motion_position()

    def _restore_pet_appearance(self) -> None:
        """清除形态、滤镜、发疯、甩飞、当前气泡和分身，回到普通状态。"""
        self._shape_mode = None
        self._color_mode = None
        self._mad_mode = False
        self._mad_offset_x = 0.0
        self._mad_offset_y = 0.0
        self._recall_clones()
        self._hide_bubble()
        self._reset_active_motion(time.monotonic())
        self._refresh_pet_geometry()
        self.update()

    # -- 沙雕语录气泡 ------------------------------------------------------

    def _ensure_bubble(self) -> SpeechBubbleWindow:
        if self._bubble is None:
            self._bubble = SpeechBubbleWindow(self)
        return self._bubble

    def _choose_quote(self) -> str:
        if not self._quotes:
            return ""
        choices = (
            [quote for quote in self._quotes if quote != self._last_quote_text]
            if len(self._quotes) > 1
            else list(self._quotes)
        )
        quote = random.choice(choices or list(self._quotes))
        self._last_quote_text = quote
        return quote

    def _schedule_next_bubble(self, now: float | None = None) -> None:
        self._bubble_schedule_timer.stop()
        if not self._prank_settings.bubble_enabled or not self._quotes:
            return
        now = time.monotonic() if now is None else now
        delay_ms = int(
            round(
                random.uniform(
                    BUBBLE_INTERVAL_MIN_SECONDS,
                    BUBBLE_INTERVAL_MAX_SECONDS,
                )
                * 1000
            )
        )
        self._bubble_schedule_timer.start(max(1, delay_ms))

    def _on_bubble_timeout(self) -> None:
        if not self._prank_settings.bubble_enabled or not self._quotes:
            return
        self._show_quote_bubble()
        self._schedule_next_bubble()

    def _show_quote_bubble(self) -> None:
        if not self._prank_settings.bubble_enabled or not self._quotes:
            return
        quote = self._choose_quote()
        if not quote:
            return
        bubble = self._ensure_bubble()
        bubble.set_quote(quote)
        self._sync_overlay_windows()
        bubble.show()
        bubble.raise_()
        self._sync_overlay_windows()
        self._bubble_hide_timer.start(BUBBLE_VISIBLE_MS)

    def _show_click_bubble(self) -> None:
        self._show_quote_bubble()
        self._schedule_next_bubble()

    def _hide_bubble(self) -> None:
        self._bubble_hide_timer.stop()
        if self._bubble is not None:
            self._bubble.hide()

    def _position_bubble(self, area) -> None:
        bubble = self._bubble
        if bubble is None or not bubble.isVisible():
            return
        width = bubble.width()
        height = bubble.height()
        frame = self.frameGeometry()
        tail_at_top = False
        if area is None:
            x = frame.center().x() - width // 2
            y = frame.top() - height - 6
        else:
            margin = 8
            above_y = frame.top() - height - 6
            below_y = frame.bottom() + 6
            if above_y >= area.top() + margin:
                y = above_y
            elif below_y + height <= area.bottom() + 1 - margin:
                y = below_y
                tail_at_top = True
            else:
                y = above_y
            x = frame.center().x() - width // 2
            min_x = area.x() + margin
            max_x = max(
                min_x,
                area.x() + area.width() - width - 1 - margin,
            )
            x = min(max(x, min_x), max_x)
            min_y = area.y() + margin
            max_y = max(
                min_y,
                area.y() + area.height() - height - 1 - margin,
            )
            y = min(max(y, min_y), max_y)
        bubble.set_tail_at_top(tail_at_top)
        target = QPoint(x, y)
        if bubble.pos() != target:
            bubble.move(target)

    # -- 影分身 ------------------------------------------------------------

    def _compute_clone_offsets(self, count: int) -> list[QPoint]:
        step_x = self.width() + CLONE_GAP
        step_y = self.height() + CLONE_GAP
        cells: list[tuple[int, int]] = []
        for radius in range(1, 6):
            for dx in range(-radius, radius + 1):
                for dy in range(-radius, radius + 1):
                    if max(abs(dx), abs(dy)) != radius:
                        continue
                    cells.append((dx, dy))
        cells.sort(
            key=lambda cell: (
                max(abs(cell[0]), abs(cell[1])),
                0 if cell[0] <= 0 and cell[1] >= 0 else 1,
                abs(cell[0]) + abs(cell[1]),
                cell[0],
                cell[1],
            )
        )

        screen = QApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else None
        anchor = self.pos()
        chosen: list[QPoint] = []
        fallback: list[QPoint] = []
        for dx, dy in cells:
            offset = QPoint(dx * step_x, dy * step_y)
            fallback.append(offset)
            if area is not None:
                candidate_rect = QRect(
                    anchor + offset, QSize(self.width(), self.height())
                )
                if not area.contains(candidate_rect):
                    continue
            chosen.append(offset)
            if len(chosen) >= count:
                break
        if len(chosen) < count:
            for offset in fallback:
                if offset not in chosen:
                    chosen.append(offset)
                    if len(chosen) >= count:
                        break
        return chosen[:count]

    def _close_clone_windows(self) -> None:
        for clone, _offset in self._clone_windows:
            clone.close()
            clone.deleteLater()
        self._clone_windows.clear()

    def _create_clone_windows(self, count: int) -> None:
        self._close_clone_windows()
        if count <= 0 or self._pet_pixmap is None:
            return
        offsets = self._compute_clone_offsets(count)
        for offset in offsets:
            clone = CloneWindow(self)
            clone.setFixedSize(self.size())
            self._clone_windows.append((clone, offset))
        self._sync_overlay_windows()
        for clone, _offset in self._clone_windows:
            clone.show()
        self._sync_overlay_windows()

    def _generate_clones(self, count: int) -> None:
        count = int(count)
        if count < 1 or count > CLONE_MAX:
            return
        if self._pet_pixmap is None:
            self._show_toast("先换一张桌宠图片，再生成分身。", 3000)
            return
        self._create_clone_windows(count)

    def _recall_clones(self) -> None:
        self._close_clone_windows()

    def _rebuild_clones(self) -> None:
        count = len(self._clone_windows)
        if count:
            self._create_clone_windows(count)

    def _clone_jitter_offset(self, now: float) -> tuple[int, int]:
        x = CLONE_JITTER_X_PX * math.sin(
            2.0 * math.pi * CLONE_JITTER_HZ * now
        )
        y = CLONE_JITTER_Y_PX * math.sin(
            2.0 * math.pi * (CLONE_JITTER_HZ * 0.83) * now + 0.8
        )
        return round(x), round(y)

    def _sync_overlay_windows(self, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        bubble_visible = bool(
            self._bubble is not None and self._bubble.isVisible()
        )
        if not self._clone_windows and not bubble_visible:
            return

        screen = QApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else None

        if self._clone_windows:
            jitter_x, jitter_y = self._clone_jitter_offset(now)
            for clone, offset in self._clone_windows:
                if clone.size() != self.size():
                    clone.setFixedSize(self.size())
                target = self.pos() + offset + QPoint(jitter_x, jitter_y)
                if area is not None:
                    margin = 8
                    min_x = area.x() + margin
                    max_x = max(
                        min_x,
                        area.x() + area.width() - clone.width() - 1 - margin,
                    )
                    min_y = area.y() + margin
                    max_y = max(
                        min_y,
                        area.y() + area.height() - clone.height() - 1 - margin,
                    )
                    target.setX(min(max(target.x(), min_x), max_x))
                    target.setY(min(max(target.y(), min_y), max_y))
                if clone.pos() != target:
                    clone.move(target)
                clone.update()

        if bubble_visible:
            self._position_bubble(area)

    # -- 绘制 -------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        if self._pet_pixmap is not None and not self._pet_pixmap.isNull():
            self._paint_pet_content(painter)
        else:
            self._paint_placeholder(painter)

        painter.end()

    def _paint_pet_content(self, painter: QPainter) -> None:
        """Draw the current pet with the active Qt transform and color filter."""
        pet = self._pet_pixmap
        if pet is None or pet.isNull():
            return
        pixmap = self._color_filtered_pixmap()
        scale_x, scale_y = SHAPE_SCALES.get(self._shape_mode, (1.0, 1.0))
        content_height = pet.height() * abs(scale_y)
        center_x = self.width() / 2.0
        center_y = (
            self.height() - PET_BOTTOM_PADDING - content_height / 2.0
        )

        painter.save()
        painter.translate(center_x, center_y)
        painter.scale(scale_x, scale_y)
        painter.drawPixmap(
            QPointF(-pet.width() / 2.0, -pet.height() / 2.0), pixmap
        )
        painter.restore()

    def _color_filtered_pixmap(self) -> QPixmap:
        pet = self._pet_pixmap
        if pet is None:
            return QPixmap()
        mode = self._color_mode
        if mode not in ("gray", "red"):
            return pet
        cached = self._filtered_pixmap_cache.get(mode)
        if cached is not None:
            return cached
        if mode == "gray":
            filtered = self._make_grayscale_pixmap(pet)
        else:
            filtered = self._make_red_pixmap(pet)
        self._filtered_pixmap_cache[mode] = filtered
        return filtered

    @staticmethod
    def _make_grayscale_pixmap(pixmap: QPixmap) -> QPixmap:
        # Convert only an in-memory copy; the source file/pixmap is untouched.
        image = pixmap.toImage().convertToFormat(QImage.Format_ARGB32)
        gray = image.convertToFormat(
            QImage.Format_Grayscale8
        ).convertToFormat(QImage.Format_ARGB32)
        result = QImage(image.size(), QImage.Format_ARGB32)
        result.fill(Qt.transparent)
        painter = QPainter(result)
        painter.drawImage(0, 0, gray)
        painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        painter.drawImage(0, 0, image)
        painter.end()
        return QPixmap.fromImage(result)

    @staticmethod
    def _make_red_pixmap(pixmap: QPixmap) -> QPixmap:
        image = pixmap.toImage().convertToFormat(
            QImage.Format_ARGB32_Premultiplied
        )
        result = QImage(image.size(), QImage.Format_ARGB32_Premultiplied)
        result.fill(Qt.transparent)
        painter = QPainter(result)
        painter.drawImage(0, 0, image)
        painter.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        painter.fillRect(result.rect(), QColor(255, 36, 36, 120))
        painter.end()
        return QPixmap.fromImage(result)

    def _paint_placeholder(self, painter: QPainter) -> None:
        card = QRectF(4.0, 4.0, self.width() - 8.0, self.height() - 8.0)
        card_path = QPainterPath()
        card_path.addRoundedRect(card, CARD_CORNER_RADIUS, CARD_CORNER_RADIUS)

        gradient = QLinearGradient(card.topLeft(), card.bottomRight())
        gradient.setColorAt(0.0, QColor(37, 99, 235, 228))
        gradient.setColorAt(0.55, QColor(79, 70, 229, 218))
        gradient.setColorAt(1.0, QColor(124, 58, 237, 208))
        painter.fillPath(card_path, gradient)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 88), 1.2))
        painter.drawPath(card_path)

        lines = self._placeholder_lines()
        title_font = QFont(self.font())
        title_font.setPixelSize(20)
        title_font.setWeight(QFont.DemiBold)
        body_font = QFont(self.font())
        body_font.setPixelSize(12)

        title_height = QFontMetricsF(title_font).height()
        body_height = QFontMetricsF(body_font).height()
        title_gap = 5.0
        line_gap = 2.0
        secondary_count = len(lines) - 1
        total_height = title_height + title_gap
        if secondary_count > 0:
            total_height += (
                body_height * secondary_count
                + line_gap * (secondary_count - 1)
            )

        text_left = card.left() + 14.0
        text_width = max(80.0, card.width() - 28.0)
        y = card.top() + max(10.0, (card.height() - total_height) / 2.0)

        painter.setFont(title_font)
        painter.setPen(QColor(255, 255, 255, 245))
        painter.drawText(
            QRectF(text_left, y, text_width, title_height),
            Qt.AlignHCenter | Qt.AlignVCenter,
            lines[0],
        )
        y += title_height + title_gap

        painter.setFont(body_font)
        for line in lines[1:]:
            if line == FIRST_RUN_HINT or line.startswith("已开启"):
                color = QColor(254, 240, 138)
            elif line == CHANGE_IMAGE_HINT:
                color = QColor(255, 255, 255, 175)
            else:
                color = QColor(255, 255, 255, 205)
            painter.setPen(color)
            painter.drawText(
                QRectF(text_left, y, text_width, body_height),
                Qt.AlignHCenter | Qt.AlignVCenter,
                line,
            )
            y += body_height + line_gap

    # -- 状态提示（仅处理中 / 错误 / 配置提示时临时显示） -----------------

    def _show_toast(self, text: str, timeout_ms: int | None = None) -> None:
        self._toast_timer.stop()
        self._toast.setText(text)
        self._layout_toast()
        self._toast.show()
        self._toast.raise_()
        if timeout_ms is not None:
            self._toast_timer.start(timeout_ms)

    def _hide_toast(self) -> None:
        self._toast_timer.stop()
        self._toast.hide()

    def _layout_toast(self) -> None:
        if not self._toast.text():
            return
        width = max(120, min(self.width() - 12, 280))
        self._toast.setFixedWidth(width)
        height = self._toast.heightForWidth(width)
        if height <= 0:
            height = self._toast.sizeHint().height()
        height = max(28, min(height, max(28, self.height() - 8)))
        self._toast.setFixedHeight(height)
        x = (self.width() - width) // 2
        y = max(4, self.height() - 8 - height)
        self._toast.move(x, y)

    # -- 菜单操作与图片处理 ----------------------------------------------

    def _set_skip_matting(self, enabled: bool) -> None:
        self._skip_matting = bool(enabled)
        self.update()
        self._update_tooltip()
        if self._task_running:
            return
        if self._pet_pixmap is None:
            return

        if enabled:
            self._show_toast(
                "已开启“跳过抠图”：下次换图将直接显示原图。", 3000
            )
        elif not self._is_model_ready():
            self._show_toast(FIRST_RUN_HINT, 4000)
        else:
            self._show_toast("已关闭“跳过抠图”：换图时自动抠图。", 3000)

    def _choose_image(self) -> None:
        if self._task_running:
            return
        file_path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "选择图片",
            self._last_dir,
            IMAGE_DIALOG_FILTER,
        )
        if not file_path:
            return
        path = Path(file_path)
        self._last_dir = str(path.parent)
        self._start_processing(path, self._skip_matting)

    def _start_processing(self, path: Path, skip_matting: bool) -> None:
        if self._task_running:
            return
        if not path.is_file():
            self._show_toast("找不到所选图片文件。", 6000)
            return
        if not skip_matting and not ONNXRUNTIME_AVAILABLE:
            self._show_toast(MATTING_UNAVAILABLE_MESSAGE, 6000)
            return

        self._task_running = True
        if skip_matting:
            self._show_toast("处理中…")
        elif not self._is_model_ready():
            self._show_toast("处理中…\n" + FIRST_RUN_HINT)
        else:
            self._show_toast("处理中…")

        self._worker_thread = threading.Thread(
            target=_run_processing_task,
            args=(self._signals, path, skip_matting),
            name="desktop-pet-rembg",
            daemon=True,
        )
        self._worker_thread.start()

    def _on_task_succeeded(self, result: object) -> None:
        if not isinstance(result, ProcessingResult):
            self._on_task_failed("处理失败，请换一张图片重试。", repr(result))
            return

        self._task_running = False
        self._worker_thread = None
        self._hide_toast()

        pixmap = QPixmap()
        if not pixmap.loadFromData(result.preview_png, "PNG"):
            self._show_toast("图片显示失败，请重试。", 6000)
            return

        self._pet_image_png = result.preview_png
        self._apply_pet_pixmap(pixmap)
        self.original_path = result.original_path
        self.displayed_path = result.display_path or result.original_path
        self._update_tooltip()
        self.update()

    def _on_task_failed(self, message: str, detail: str) -> None:
        self._task_running = False
        self._worker_thread = None
        self._show_toast(message, 6000)

    # -- 本地音效、设置与搞怪包 --------------------------------------------

    def _play_random_sound(self) -> None:
        if self._prank_settings.sound_muted:
            return
        files = [path for path in self._sound_files if path.is_file()]
        if not files:
            return
        sound_path = random.choice(files)
        try:
            self._media_player.stop()
            self._media_player.setMedia(
                QMediaContent(QUrl.fromLocalFile(str(sound_path)))
            )
            self._media_player.setVolume(self._prank_settings.sound_volume)
            self._media_player.play()
        except Exception:
            # Audio device / codec failures must never break clicking.
            pass

    def _apply_sound_preferences(self) -> None:
        self._media_player.setVolume(self._prank_settings.sound_volume)
        if self._prank_settings.sound_muted:
            self._media_player.stop()

    def _replace_prank_settings(self, **changes) -> None:
        new_settings = replace(self._prank_settings, **changes)
        prank.save_prank_settings(new_settings, self._prank_config_path)
        self._prank_settings = new_settings

    def _refresh_sound_files(self) -> None:
        try:
            self._sound_files = prank.list_sound_files(self._sounds_dir)
        except prank.PrankError:
            self._sound_files = []

    def _set_sound_muted(self, muted: bool) -> None:
        self._replace_prank_settings(sound_muted=bool(muted))
        if self._prank_settings.sound_muted:
            self._media_player.stop()
        else:
            self._media_player.setVolume(self._prank_settings.sound_volume)

    def _set_sound_volume(self, volume: int) -> None:
        value = max(0, min(100, int(volume)))
        self._replace_prank_settings(sound_volume=value)
        self._media_player.setVolume(self._prank_settings.sound_volume)

    def _menu_set_sound_muted(self, muted: bool) -> None:
        try:
            self._set_sound_muted(muted)
        except prank.PrankError as exc:
            self._show_toast(f"无法保存搞怪设置：{exc}", 5000)
        self._refresh_settings_dialog()

    def _menu_set_bubble_enabled(self, enabled: bool) -> None:
        try:
            self._replace_prank_settings(bubble_enabled=bool(enabled))
        except prank.PrankError as exc:
            self._show_toast(f"无法保存搞怪设置：{exc}", 5000)
            return
        if self._prank_settings.bubble_enabled:
            self._schedule_next_bubble()
        else:
            self._bubble_schedule_timer.stop()
            self._bubble_hide_timer.stop()
            self._hide_bubble()

    def _menu_set_inertia_enabled(self, enabled: bool) -> None:
        try:
            self._replace_prank_settings(inertia_enabled=bool(enabled))
        except prank.PrankError as exc:
            self._show_toast(f"无法保存搞怪设置：{exc}", 5000)
            return
        if not self._prank_settings.inertia_enabled:
            self._inertia_active = False
            self._inertia_velocity = QPointF(0.0, 0.0)
            self._dizzy_until = 0.0
            self._dizzy_offset_x = 0.0
            self._dizzy_offset_y = 0.0
            self._schedule_next_sway(time.monotonic())
            self._apply_motion_position()

    def _dialog_add_quote(self, text: str) -> None:
        cleaned = prank.clean_quote_text(text)
        if cleaned in self._quotes:
            raise prank.PrankError("这条语录已经存在。")
        if len(self._quotes) >= prank.MAX_QUOTES:
            raise prank.PrankError(f"语录最多 {prank.MAX_QUOTES} 条。")
        new_quotes = [*self._quotes, cleaned]
        prank.save_quotes(new_quotes, self._quotes_path)
        self._quotes = new_quotes
        self._after_quotes_changed()

    def _dialog_delete_quotes(self, indices: list[int]) -> None:
        if not indices:
            raise prank.PrankError("请先选择要删除的语录。")
        unique = sorted({int(index) for index in indices})
        if any(index < 0 or index >= len(self._quotes) for index in unique):
            raise prank.PrankError("选择的语录已经不存在，请刷新后再试。")
        new_quotes = [
            quote
            for index, quote in enumerate(self._quotes)
            if index not in set(unique)
        ]
        prank.save_quotes(new_quotes, self._quotes_path)
        self._quotes = new_quotes
        self._after_quotes_changed()

    def _after_quotes_changed(self) -> None:
        if self._bubble is not None and self._bubble.isVisible():
            if (
                not self._quotes
                or self._last_quote_text not in self._quotes
            ):
                self._hide_bubble()
        if not self._quotes:
            self._bubble_schedule_timer.stop()
            self._hide_bubble()
            return
        if self._prank_settings.bubble_enabled:
            self._schedule_next_bubble()

    def _dialog_import_sounds(
        self, paths: list[str]
    ) -> tuple[int, list[str]]:
        imported = 0
        errors: list[str] = []
        for raw_path in paths:
            source = Path(raw_path)
            try:
                prank.import_sound_file(source, self._sounds_dir)
            except prank.PrankError as exc:
                errors.append(f"{source.name}：{exc}")
            else:
                imported += 1
        if imported:
            self._refresh_sound_files()
        return imported, errors

    def _dialog_delete_sounds(
        self, names: list[str]
    ) -> tuple[int, list[str]]:
        deleted = 0
        errors: list[str] = []
        # Release any file handle held by the media backend before unlinking.
        self._media_player.stop()
        for name in names:
            try:
                prank.delete_sound_file(name, self._sounds_dir)
            except prank.PrankError as exc:
                errors.append(f"{name}：{exc}")
            else:
                deleted += 1
        if deleted:
            self._media_player.stop()
            self._refresh_sound_files()
        return deleted, errors

    def _open_fun_settings(self) -> None:
        if self._settings_dialog is None:
            self._settings_dialog = FunSettingsDialog(self)
        else:
            self._settings_dialog.refresh()
        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    def _refresh_settings_dialog(self) -> None:
        if self._settings_dialog is not None:
            self._settings_dialog.refresh()

    def _close_fun_windows(self) -> None:
        schedule_timer = getattr(self, "_bubble_schedule_timer", None)
        if schedule_timer is not None:
            schedule_timer.stop()
        hide_timer = getattr(self, "_bubble_hide_timer", None)
        if hide_timer is not None:
            hide_timer.stop()
        if self._bubble is not None:
            try:
                self._bubble.close()
            except RuntimeError:
                pass
        for clone, _offset in list(self._clone_windows):
            try:
                clone.close()
                clone.deleteLater()
            except RuntimeError:
                pass
        self._clone_windows.clear()
        if self._settings_dialog is not None:
            try:
                self._settings_dialog.close()
            except RuntimeError:
                pass

    def _current_pet_png(self) -> bytes | None:
        if self._pet_image_png is not None:
            return self._pet_image_png
        if self.displayed_path is not None:
            try:
                return self.displayed_path.read_bytes()
            except OSError:
                return None
        return None

    def _export_petpack(self) -> None:
        if self._task_running:
            return
        pet_png = self._current_pet_png()
        if pet_png is None:
            self._show_toast("还没有可导出的桌宠图片，请先换图。", 4000)
            return
        timestamp = time.strftime("%Y%m%d-%H%M%S")
        default_path = str(
            Path(self._last_dir) / f"desktop-pet-{timestamp}.petpack"
        )
        file_path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "导出搞怪包",
            default_path,
            "桌面宠物搞怪包 (*.petpack)",
        )
        if not file_path:
            return
        destination = Path(file_path)
        if destination.suffix.lower() != prank.PACK_EXTENSION:
            destination = destination.with_suffix(prank.PACK_EXTENSION)
        try:
            prank.export_petpack(
                destination,
                pet_png,
                list(self._quotes),
                SoundSettings(
                    muted=self._prank_settings.sound_muted,
                    volume=self._prank_settings.sound_volume,
                ),
                self._sounds_dir,
            )
        except prank.PrankError as exc:
            QMessageBox.warning(self, "导出搞怪包", f"导出失败：{exc}")
            return
        self._show_toast(f"搞怪包已导出：{destination.name}", 4000)

    def _import_petpack(self) -> None:
        if self._task_running:
            return
        file_path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "导入搞怪包",
            self._last_dir,
            "桌面宠物搞怪包 (*.petpack)",
        )
        if not file_path:
            return
        try:
            contents = prank.read_petpack(Path(file_path))
            pixmap = QPixmap()
            if not pixmap.loadFromData(contents.pet_png, "PNG"):
                raise prank.PrankError("搞怪包中的桌宠图片无法显示。")
        except prank.PrankError as exc:
            QMessageBox.warning(self, "导入搞怪包", str(exc))
            return

        summary = (
            "搞怪包包含：1 张桌宠图片、"
            f"{len(contents.quotes)} 条语录、{len(contents.sounds)} 个音效。\n"
            f"音效配置：{'静音' if contents.sound_muted else '播放'}，"
            f"音量 {contents.sound_volume}%。\n\n"
            "导入会替换当前的桌宠图片、语录和音效库，并应用音效开关/音量；"
            "当前形态、发疯模式、分身和气泡会复位。\n\n是否继续？"
        )
        answer = QMessageBox.question(
            self,
            "导入搞怪包",
            summary,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        try:
            # Release media file handles before the sound library is replaced.
            self._media_player.stop()
            saved_pet = prank.apply_petpack(
                contents, self._sounds_dir, OUTPUT_DIR
            )
            prank.save_quotes(contents.quotes, self._quotes_path)
            new_settings = replace(
                self._prank_settings,
                sound_muted=contents.sound_muted,
                sound_volume=contents.sound_volume,
            )
            prank.save_prank_settings(new_settings, self._prank_config_path)
        except prank.PrankError as exc:
            QMessageBox.warning(self, "导入搞怪包", f"导入失败：{exc}")
            return

        self._quotes = list(contents.quotes)
        self._prank_settings = new_settings
        self._refresh_sound_files()
        self._apply_sound_preferences()

        self._hide_bubble()
        self._bubble_hide_timer.stop()
        self._bubble_schedule_timer.stop()
        self._last_quote_text = ""
        self._recall_clones()
        self._shape_mode = None
        self._color_mode = None
        self._mad_mode = False
        self._reset_active_motion(time.monotonic())

        self._pet_image_png = contents.pet_png
        self._apply_pet_pixmap(pixmap)
        self.original_path = None
        self.displayed_path = saved_pet
        self._update_tooltip()
        self.update()
        self._refresh_settings_dialog()
        self._schedule_next_bubble()
        self._show_toast(f"搞怪包已导入：{Path(file_path).name}", 4000)

    def _build_context_menu(self) -> QMenu:
        menu = QMenu(self)

        change_action = menu.addAction("换图")
        change_action.setObjectName("actionChangeImage")
        change_action.setEnabled(not self._task_running)
        change_action.triggered.connect(self._choose_image)

        skip_action = menu.addAction("跳过抠图")
        skip_action.setObjectName("actionSkipMatting")
        skip_action.setCheckable(True)
        skip_action.setChecked(self._skip_matting)
        skip_action.setEnabled(not self._task_running)
        skip_action.toggled.connect(self._set_skip_matting)

        menu.addSeparator()

        has_pet = self._pet_pixmap is not None
        shape_specs = (
            ("倒立", "invert", "actionInvert"),
            ("压扁", "squash", "actionSquash"),
            ("拉长", "stretch", "actionStretch"),
        )
        for label, mode, object_name in shape_specs:
            action = menu.addAction(label)
            action.setObjectName(object_name)
            action.setCheckable(True)
            action.setChecked(self._shape_mode == mode)
            action.setEnabled(has_pet)
            action.triggered.connect(
                lambda checked, value=mode: self._set_shape_mode(
                    value if checked else None
                )
            )

        color_specs = (
            ("黑白", "gray", "actionGray"),
            ("发红", "red", "actionRed"),
        )
        for label, mode, object_name in color_specs:
            action = menu.addAction(label)
            action.setObjectName(object_name)
            action.setCheckable(True)
            action.setChecked(self._color_mode == mode)
            action.setEnabled(has_pet)
            action.triggered.connect(
                lambda checked, value=mode: self._set_color_mode(
                    value if checked else None
                )
            )

        mad_action = menu.addAction("发疯模式")
        mad_action.setObjectName("actionMadMode")
        mad_action.setCheckable(True)
        mad_action.setChecked(self._mad_mode)
        mad_action.setEnabled(has_pet)
        mad_action.triggered.connect(self._set_mad_mode)

        restore_action = menu.addAction("恢复原样")
        restore_action.setObjectName("actionRestoreAppearance")
        restore_action.triggered.connect(self._restore_pet_appearance)

        menu.addSeparator()

        bubble_action = menu.addAction("气泡")
        bubble_action.setObjectName("actionBubble")
        bubble_action.setCheckable(True)
        bubble_action.setChecked(self._prank_settings.bubble_enabled)
        bubble_action.triggered.connect(self._menu_set_bubble_enabled)

        mute_action = menu.addAction("静音")
        mute_action.setObjectName("actionMute")
        mute_action.setCheckable(True)
        mute_action.setChecked(self._prank_settings.sound_muted)
        mute_action.triggered.connect(self._menu_set_sound_muted)

        inertia_action = menu.addAction("甩飞碰壁")
        inertia_action.setObjectName("actionInertia")
        inertia_action.setCheckable(True)
        inertia_action.setChecked(self._prank_settings.inertia_enabled)
        inertia_action.triggered.connect(self._menu_set_inertia_enabled)

        settings_action = menu.addAction("语录/音效设置…")
        settings_action.setObjectName("actionFunSettings")
        settings_action.triggered.connect(self._open_fun_settings)

        menu.addSeparator()

        clone_menu = menu.addMenu("影分身")
        clone_menu.setObjectName("menuClones")
        for count in range(1, CLONE_MAX + 1):
            clone_action = clone_menu.addAction(f"生成 {count} 个")
            clone_action.setObjectName(f"actionGenerateClones{count}")
            clone_action.setEnabled(has_pet)
            clone_action.triggered.connect(
                lambda _checked=False, value=count: self._generate_clones(
                    value
                )
            )

        recall_action = menu.addAction("收回分身")
        recall_action.setObjectName("actionRecallClones")
        recall_action.setEnabled(bool(self._clone_windows))
        recall_action.triggered.connect(self._recall_clones)

        menu.addSeparator()

        export_action = menu.addAction("导出搞怪包…")
        export_action.setObjectName("actionExportPetpack")
        export_action.setEnabled(has_pet and not self._task_running)
        export_action.triggered.connect(self._export_petpack)

        import_action = menu.addAction("导入搞怪包…")
        import_action.setObjectName("actionImportPetpack")
        import_action.setEnabled(not self._task_running)
        import_action.triggered.connect(self._import_petpack)

        menu.addSeparator()

        quit_action = menu.addAction("退出")
        quit_action.setObjectName("actionQuit")
        quit_action.triggered.connect(self.close)

        return menu

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        menu = self._build_context_menu()
        menu.exec_(event.globalPos())

    # -- 左键拖拽、单击与松手回位 ----------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            now = time.monotonic()
            # 先停下呼吸 / 晃动 / 回位等位移，再以当前基准位置开始拖拽，
            # 避免动效和拖拽抢窗口位置。
            self._reset_active_motion(now)
            self._drag_velocity_samples.clear()
            self._pressed = True
            self._dragging = False
            self._press_global = event.globalPos()
            self._last_move_global = event.globalPos()
            self._last_drag_delta = QPoint()
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._pressed and event.buttons() & Qt.LeftButton:
            now = time.monotonic()
            current = event.globalPos()
            if not self._dragging:
                if (
                    current - self._press_global
                ).manhattanLength() < DRAG_THRESHOLD:
                    event.accept()
                    return
                self._dragging = True
                self.setCursor(Qt.ClosedHandCursor)
                self._drag_velocity_samples.clear()

            self._drag_velocity_samples.append((now, QPoint(current)))

            delta = current - self._last_move_global
            if delta.x() or delta.y():
                self._last_drag_delta = delta
            self._last_move_global = current

            target = current - self._drag_offset
            self._base_pos = QPoint(target)
            if self.pos() != target:
                self.move(target)
            self._sync_overlay_windows(now)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self._pressed:
            now = time.monotonic()
            was_dragging = self._dragging
            self._pressed = False
            self._dragging = False
            self._drag_offset = QPoint()
            self.setCursor(Qt.OpenHandCursor)
            self._last_tick_time = now

            if was_dragging:
                velocity = self._release_velocity(event.globalPos(), now)
                self._drag_velocity_samples.clear()
                speed = math.hypot(velocity.x(), velocity.y())
                if (
                    self._prank_settings.inertia_enabled
                    and speed >= INERTIA_RELEASE_SPEED
                ):
                    self._start_inertia(velocity, now)
                else:
                    self._start_elastic_return(
                        event.globalPos() - self._press_global
                    )
            else:
                self._start_click_bounce()
                self._show_click_bubble()
                self._play_random_sound()
            self._apply_motion_position()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """关闭窗口时显式退出事件循环。

        Qt.Tool 窗口不计入“最后一个普通窗口关闭后自动退出”的判断，
        因此需要在这里调用 quit()，否则进程会在窗口消失后继续驻留。
        后台任务是 daemon 线程，关闭窗口时不阻塞退出。
        """
        try:
            self._motion_timer.stop()
            self._config_watch_timer.stop()
            self._bubble_schedule_timer.stop()
            self._bubble_hide_timer.stop()
            self._hide_bubble()
            self._close_fun_windows()
            self._media_player.stop()
            super().closeEvent(event)
        finally:
            app = QApplication.instance()
            if app is not None:
                app.quit()


def _configure_qt_plugin_paths() -> None:
    """显式指定 Qt 插件目录，避免非 ASCII 用户名下找不到平台插件。

    Qt 5 在 Windows 上解析安装路径时，可能把中文用户名替换成“?”，
    导致启动时报 ``Could not find the Qt platform plugin "windows"``。
    直接用 Python 取得真实的 PyQt5 目录并通过环境变量传给 Qt 即可规避。
    """
    import PyQt5

    plugins_dir = Path(PyQt5.__file__).resolve().parent / "Qt5" / "plugins"
    platforms_dir = plugins_dir / "platforms"
    if platforms_dir.is_dir():
        os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(platforms_dir))
    if plugins_dir.is_dir():
        os.environ.setdefault("QT_PLUGIN_PATH", str(plugins_dir))


def main() -> int:
    _configure_qt_plugin_paths()

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("DesktopPet")
    app.setApplicationDisplayName("桌面宠物")
    app.setQuitOnLastWindowClosed(True)

    app_font = QFont()
    app_font.setFamilies(["Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"])
    app_font.setPointSize(10)
    app.setFont(app_font)

    lock_path = runtime_paths.instance_lock_path()
    server_name = runtime_paths.instance_server_name()
    guard = _SingleInstanceGuard(lock_path, server_name, app)
    if not guard.acquire():
        _notify_existing_instance(server_name)
        return 0

    runtime_paths.prepare_user_data()
    icon_path = runtime_paths.resource_root() / "assets" / "app.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = DesktopPetWindow()
    guard.set_activation_callback(window.activate_from_secondary)
    window.show()
    try:
        return app.exec_()
    finally:
        guard.close()


if __name__ == "__main__":
    sys.exit(main())
