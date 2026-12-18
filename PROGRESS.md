# 桌面宠物 · 进度记录

## 当前阶段

阶段 7：onedir 打包修复（已完成，2026-12-16）

在非 ASCII 用户名（如 `MengメFing`）下，旧版 onefile 程序/安装器会出现 `Could not create temporary directory!`。本阶段把程序改为 PyInstaller 的 `--onedir` 文件夹模式，并重编安装器：

- `dist\DesktopPet\DesktopPet.exe`（连同 `dist\DesktopPet\_internal\`，共 493 个文件）：PyInstaller `--onedir --windowed --name DesktopPet --icon assets\app.ico --add-data "assets;assets"` 构建；启动时不再向 `%TEMP%` 解压 `_MEI` 目录，无控制台窗口。
- `dist\DesktopPetSetup.exe`：使用 **Inno Setup 6.7.4（Unicode）** 编译的安装器（136,954,332 字节）；`.iss` 保持 UTF-8 with BOM，`SetupLogging=yes`，`[Files]` 递归打包整个 `dist\DesktopPet\*`；默认安装到 `{localappdata}\Programs\DesktopPet`，`PrivilegesRequired=lowest`。
- 安装后仍创建桌面快捷方式“自定义桌宠”、开始菜单启动/卸载入口和卸载注册表项；快捷方式目标为 `{app}\DesktopPet.exe`，图标为 `{app}\assets\app.ico`。
- 程序仍是单实例：第二实例通过 `QLockFile` + `QLocalServer/QLocalSocket` 激活已有窗口后退出（本次安装版测试约 0.66 秒退出，始终只有 1 个桌宠窗口）；模型仍只在首次换图时下载到 `%APPDATA%\DesktopPet\models`。
- `README.md` 已补充：安装器被系统拦截时可右键“以管理员身份运行”；`TEMP`/`TMP` 权限异常时可临时改到 `C:\Temp` 后安装；SmartScreen“更多信息 → 仍要运行”的处理方式。另更新了 `--onedir` 的开发者构建说明。
- 详细修改和验收记录见下方“阶段 7 实现”和“阶段 7 onedir 修复验收”。

阶段 5 新增的「搞怪整活」功能都在本机完成，不调用任何 AI API，也不依赖在线语录或在线音效：沙雕语录气泡、形态整活（倒立 / 压扁 / 拉长 / 黑白 / 发红 / 发疯模式）、点击随机音效、甩飞碰壁与眩晕、影分身、`.petpack` 搞怪包导出/导入。所有功能都有明确的右键开关、收回按钮或「恢复原样」入口；退出菜单始终保留。

阶段 2–4 的图片换图、首次模型下载、rembg 抠图、跳过抠图、透明无边框窗口、右键菜单、QTimer 待机动效及 `config.json` 热更新均保留。仍**没有**自动走动、AI 人设或 AI 对话气泡；当前气泡只显示本地 `quotes.json` 中的静态语录。

## 项目结构

```text
desktop-pet/
├── main.py            # 程序入口、桌宠窗口、动效、整活功能、后台抠图与模型下载
├── motion_config.py   # config.json 的数据结构、校验、默认值与热更新支持（仅标准库）
├── prank.py           # 本地搞怪数据层：语录、音效库、设置和 .petpack（仅标准库 + Pillow）
├── prank_ui.py        # 点击穿透的气泡/分身窗口与语录/音效设置对话框
├── runtime_paths.py   # 源码/打包模式的资源与用户数据路径、首次运行默认文件复制
├── config.json        # 阶段 4 的动效参数，运行时可热更新
├── prank_config.json  # 搞怪功能开关与音量
├── quotes.json        # 本机沙雕语录（字符串数组）
├── requirements.txt   # 运行与打包依赖
├── build.ps1          # 一键构建 onedir 程序和安装器的 PowerShell 脚本（--onedir）
├── README.md          # 安装、使用、SmartScreen 处理与验收清单
├── packaging/
│   └── rthook_preload_onnxruntime.py  # PyInstaller 运行时 hook：先加载 onnxruntime、禁用 Numba JIT 缓存
├── installer/
│   └── DesktopPetSetup.iss            # Inno Setup 安装器脚本
├── assets/
│   ├── .gitkeep
│   ├── app.ico        # 多尺寸应用/安装器/快捷方式图标
│   ├── app_icon_preview.png
│   └── sounds/        # 本地默认及用户导入的 WAV / MP3 音效
│       ├── boing.wav
│       ├── ding.wav
│       ├── pop.wav
│       └── wah.wav
├── dist/
│   ├── DesktopPet/
│   │   ├── DesktopPet.exe      # 最终主程序
│   │   ├── _internal/          # PyInstaller onedir 运行文件（Python/Qt/依赖）
│   │   ├── assets/app.ico      # 快捷方式图标
│   │   └── README.md           # 安装说明（由 build.ps1 复制）
│   └── DesktopPetSetup.exe     # 最终安装器（递归打包 DesktopPet 文件夹）
└── PROGRESS.md        # 本文件
```

说明：项目目录下保留了 `.venv/`（本机验证用虚拟环境）。它不属于源码，复制、提交或打包项目时请排除；删除后可按下方步骤重建。构建安装器还需要本机安装 Inno Setup 6 的 Unicode 版本（本次为 6.7.4，安装在当前用户的 `%LOCALAPPDATA%\Programs\Inno Setup 6`），它不属于运行依赖，也不会安装到用户机器上。

**源码模式**（直接运行 `main.py`）继续使用项目目录下的 `config.json`、`quotes.json`、`prank_config.json` 和 `assets/sounds`；模型和输出仍使用下面的 `%APPDATA%\DesktopPet`。

**安装后的 onedir 打包模式**中，只读默认文件位于程序目录的 `_internal`（PyInstaller 的 `sys._MEIPASS`）；首次启动会把缺失的默认配置、语录和 4 个默认 WAV 复制到可写的 `%APPDATA%\DesktopPet`。程序启动时不再解压到 `%TEMP%`。安装后的用户数据和程序文件如下：

```text
%APPDATA%\DesktopPet\
├── config.json
├── quotes.json
├── prank_config.json
├── assets\
│   └── sounds\                  # 默认和用户导入的 WAV / MP3
├── models\
│   └── u2netp\
│       └── u2netp.onnx          # 首次抠图时下载的本地模型（4,574,861 字节）
└── outputs\
    ├── <原文件名去扩展名>_<原图路径 SHA-256 前 8 位>_cutout.png
    └── pack_<图片内容 SHA-256 前 8 位>_cutout.png   # 导入搞怪包时保存的桌宠

%LOCALAPPDATA%\DesktopPet\
└── instance.lock                # 单实例锁文件（运行期间存在）

%LOCALAPPDATA%\Programs\DesktopPet\
├── DesktopPet.exe
├── _internal\                   # Python、PyQt5、onnxruntime 等运行文件
├── unins000.exe / unins000.dat
├── README.md
└── assets\app.ico
```

- `%APPDATA%` 在本机是 `C:\Users\<用户名>\AppData\Roaming`。
- rembg 2.0.93 使用 `REMBG_HOME`，并以 `<REMBG_HOME>/models/<模型名>/` 存放模型。`main.py` 将 `REMBG_HOME` 设为 `%APPDATA%\DesktopPet`，因此模型实际位于 `%APPDATA%\DesktopPet\models\u2netp\`。
- 模型、输出 PNG、`prank_config.json`、`quotes.json` 和音效文件写入时都尽量使用 `.part` 临时文件再替换；导入搞怪包保存的新桌宠会进入 `outputs\`。
- 桌面快捷方式“自定义桌宠”指向安装目录中的 `DesktopPet.exe`，图标为 `assets\app.ico`；开始菜单“自定义桌宠”组同时提供启动和“卸载自定义桌宠”。
- 安装器卸载会删除安装目录、桌面/开始菜单快捷方式和卸载注册表项，并清理 `%APPDATA%\DesktopPet`、`%LOCALAPPDATA%\DesktopPet`（模型、输出、配置、语录、音效和单实例锁目录）。

## 阶段 7 实现（onedir 打包修复）

### 修复内容

- 修改 `build.ps1`：
  - PyInstaller 参数从 `--onefile` 改为 `--onedir`，构建前删除旧的 `dist\DesktopPet.exe` 和旧的 `dist\DesktopPet\`，避免交付目录残留 onefile 程序。
  - 保持 `--windowed --name DesktopPet --icon assets\app.ico --add-data "assets;assets"` 以及默认配置/元数据/运行时 hook；没有使用 `--runtime-tmpdir`，因为本次方案不依赖单文件临时解压。
  - PyInstaller 完成后把 `README.md` 复制到 `dist\DesktopPet\README.md`，把 `assets\app.ico` 复制到 `dist\DesktopPet\assets\app.ico`，再调用 Inno Setup 编译安装器。
  - 仍保留非 ASCII 构建路径的 ASCII junction 规避；该 junction 只在构建时使用，不会进入安装包。
- 修改 `installer\DesktopPetSetup.iss`：
  - `[Files]` 改为一条递归规则：`Source: "..\dist\DesktopPet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs`。
  - `[Icons]` 保持快捷方式目标 `{app}\DesktopPet.exe`、图标 `{app}\assets\app.ico`、工作目录由安装器默认使用安装目录。
  - 保持 `DefaultDirName={localappdata}\Programs\DesktopPet`、`PrivilegesRequired=lowest`、`SetupLogging=yes`、`UninstallDelete` 清理用户数据。
  - 使用 Inno Setup **6.7.4 Unicode** 版本编译；`build.ps1` 和 `DesktopPetSetup.iss` 均保存为 UTF-8 with BOM（字节头 `EF BB BF`）。安装日志显示 Inno Setup version 6.7.4。
- `README.md` 新增/更新：
  - 安装器被系统拦截时，右键 `DesktopPetSetup.exe` → **以管理员身份运行**。
  - `TEMP`/`TMP` 权限异常或提示无法创建临时目录时，可临时改为 `C:\Temp` 后安装，并给出了 PowerShell 示例。
  - SmartScreen 的“更多信息 → 仍要运行”处理说明；说明 onedir 版启动不再解压到 `%TEMP%`。
  - 开发者构建说明改为 `--onedir` 和 `dist\DesktopPet\DesktopPet.exe`。
- 没有改动桌宠核心功能：单实例、换图、抠图、气泡、整活、拖动、设置、退出等逻辑均未改动；只改了打包方式和文档。

### 本次最终产物

| 产物 | 大小 | SHA-256 |
| --- | ---: | --- |
| `dist\DesktopPetSetup.exe` | 136,954,332 字节 | `E40DD2F45D8A7FB6489B4A0537DF0B1B367B626BA5348E553F385582DDED16D2` |
| `dist\DesktopPet\DesktopPet.exe` | 15,629,283 字节 | `D359386581E915710B9DF9A00CA6DAA93E2E47941F5E80A3F94AD9EEC03ED5CC` |

- `dist\DesktopPet\` 为 onedir 程序文件夹，共 493 个文件、411,713,646 字节（含 `_internal`、README 和快捷方式图标）。安装器会递归安装整个文件夹。
- 旧的 `dist\DesktopPet.exe` onefile 文件已删除；`dist\` 现在只保留 `DesktopPet\` 文件夹和 `DesktopPetSetup.exe`。
- 安装器与主程序均未做代码签名，Windows 可能显示 SmartScreen/未知发布者提示；处理方式见 README。

## 阶段 6 历史实现（已废弃的 onefile 方案）

> 以下内容记录 2026-12-16 早期使用 `--onefile` 的构建和安装验收记录。它已被阶段 7 的 onedir 方案取代；相关 onefile 文件、旧哈希和旧的 4.8 秒启动数据不再代表最终交付物。保留此节用于说明问题背景和排查历史。

### PyInstaller 构建

`build.ps1` 在项目根目录执行核心命令（Windows 下）：

```powershell
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name DesktopPet --icon assets\app.ico `
  --add-data "assets;assets" `
  --add-data "config.json;." --add-data "quotes.json;." `
  --add-data "prank_config.json;." `
  --runtime-hook "packaging\rthook_preload_onnxruntime.py" `
  --copy-metadata pymatting --copy-metadata rembg main.py
```

- 必需参数已覆盖：`--onefile`、`--windowed`、`--name DesktopPet`、`--icon assets\app.ico`、`--add-data "assets;assets"`。额外的两份 JSON 数据默认值和 `--copy-metadata` 用于保证安装版首次启动与 rembg 依赖可用。
- `--windowed` 使 PE 子系统为 GUI（subsystem=2），双击无控制台；运行时只依赖 exe 内的 Python/PyQt5/rembg/onnxruntime，目标机器不需要 Python。
- 资源定位在 `runtime_paths.py`：
  - 源码模式：`resource_root()`、`user_data_root()` 都是项目根目录；
  - 打包模式：`resource_root()` 使用 `sys._MEIPASS`/`sys.executable`，`user_data_root()` 使用 `%APPDATA%\DesktopPet`；
  - `prepare_user_data()` 在首次启动时从只读打包目录复制缺失的 `config.json`、`quotes.json`、`prank_config.json` 和 `assets/sounds/*.wav`，不覆盖已有用户文件。
- 构建时还处理了四个实际环境兼容问题：
  1. **非 ASCII 用户名**：PyInstaller 的 Qt hook 在中文用户名路径下解析插件目录会变成 `?`。`build.ps1` 自动用 `%PUBLIC%` 下的 ASCII 目录联接（junction）运行构建，结束后只删除联接，不删除真实工程。
  2. **PyQt5 与 onnxruntime 的加载顺序**：在 Windows 上先导入 PyQt5 再导入 onnxruntime 会访问冲突。运行时使用自定义 `rthook_preload_onnxruntime.py` 先加载 onnxruntime，再让内置 PyQt5 hook 执行；构建时的隔离分析子进程通过 `sitecustomize.py` 预载 onnxruntime。
  3. **单文件内的 Numba 缓存**：PyMatting 的 `kdtree.py` 在导入时使用 `@njit(cache=True)`，打包后没有真实源文件，Numba 报 `no locator available`。`main.py` 和运行时 hook 在导入 rembg/Numba 前设置 `NUMBA_DISABLE_JIT=1`，避开文件缓存；默认 u2netp 推理使用 onnxruntime，不依赖 PyMatting JIT kernel。
  4. **PyMatting 包元数据**：PyMatting 的 `__init__.py` 用 `importlib.metadata.version("pymatting")`，未打包元数据会抛 `PackageNotFoundError`。构建参数 `--copy-metadata pymatting`（并为 rembg 附上同项）解决此问题。
- 最终 exe：`dist\DesktopPet.exe`，158,085,497 字节，SHA-256 `7B6C8A97D31CCD66138F6ED107078679CB6E8DEE0698146F1B01BE0420149879`。它是 x64 GUI 单文件程序（machine `0x8664`、PE subsystem 2），图标已嵌入。
- 模型不进入 exe：归档检查没有 `u2netp.onnx`/模型文件；`rembg` 只在 `%APPDATA%\DesktopPet\models\u2netp\u2netp.onnx` 查找/下载模型。
- `assets\app.ico` 是新增的多尺寸图标（16/24/32/48/64/128/256）；`assets\app_icon_preview.png` 是图标预览/源文件，随 assets 数据打包。

### 单实例

- 入口在 `main()` 中、创建窗口之前使用 QLockFile（`%LOCALAPPDATA%\DesktopPet\instance.lock`）作为单实例锁；锁文件的父目录会自动创建，异常退出后由 QLockFile 的 stale-lock 逻辑清理。
- 持锁的实例建立 `QLocalServer`，名称根据用户锁路径哈希得到；第二个实例发现锁占用后，通过 `QLocalSocket` 发送 `activate` 请求并立即退出（不创建窗口）。首个实例收到消息后调用 `activate_from_secondary()`：`show/raise/activateWindow`，并尝试 Win32 `ShowWindow`、`BringWindowToTop`、`SetForegroundWindow`。
- 第二个进程是短生命周期进程，其唯一的桌宠窗口不会出现；存在 2 个分身/气泡/设置窗口时退出也不会残留窗口。

### Inno Setup 安装器

`installer/DesktopPetSetup.iss`（UTF-8 BOM，英文向导）关键设置：

```text
AppId={{E66A0573-988B-43DD-AB50-3AFB05AE770A}
AppName=自定义桌宠
AppVersion=1.0.0
DefaultDirName={localappdata}\Programs\DesktopPet
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\dist
OutputBaseFilename=DesktopPetSetup
SetupIconFile=..\assets\app.ico
```

- 安装文件：`dist\DesktopPet.exe`、`assets\app.ico`、`README.md`。
- 无条件创建：
  - 桌面快捷方式“自定义桌宠”，目标 `{app}\DesktopPet.exe`，图标 `{app}\assets\app.ico`；
  - 开始菜单组“自定义桌宠”及同名启动快捷方式；
  - 开始菜单组“卸载自定义桌宠”；
  - Windows 应用列表/HKCU 卸载入口（Inno 自动生成）。
- 卸载时通过 `[UninstallDelete]` 删除 `{userappdata}\DesktopPet`（配置、语录、音效、模型、输出）和 `{localappdata}\DesktopPet`（单实例锁目录），并自动删除安装目录、快捷方式和注册表卸载项。
- 安装器不写入系统范围目录，不使用管理员权限；测试安装日志显示 `User privileges: None`、`Administrative install mode: No`。
- 最终安装器：`dist\DesktopPetSetup.exe`，159,049,143 字节，SHA-256 `C4592BCDA7407FCB56911F0E2EDA0B7B20C0E63C010C2F94A99C4659F1894340`。
- 安装器和 exe 都未做代码签名。朋友从浏览器下载后，Windows SmartScreen 可能提示“未知发布者”；README 给出“更多信息 → 仍要运行”的处理步骤。

### 文档与验收

- 新增 `README.md`：安装步骤、首次模型下载说明、SmartScreen 处理、验收清单、常见问题及开发者构建方式。
- 验收环境和结果见后面的“阶段 6 验证”。

## 阶段 5 实现（搞怪整活，全部本地）

### 右键菜单与开关一览

加载角色后，右键菜单包含：

| 菜单项 | 作用 / 状态 |
| --- | --- |
| 换图、跳过抠图 | 保留阶段 2/3 功能；处理期间禁用 |
| 倒立、压扁、拉长 | 可勾选的形态变换，互斥；没有角色时禁用 |
| 黑白、发红 | 可勾选的色彩滤镜，互斥；可与形态组合；没有角色时禁用 |
| 发疯模式 | 可勾选的高频抖动开关，可与形态/滤镜组合 |
| 恢复原样 | 清除形态、滤镜、发疯，取消甩飞/眩晕，收回分身，隐藏当前气泡 |
| 气泡 | 可勾选；默认开启；关闭后不再自动/点击弹语录气泡，并隐藏当前气泡 |
| 静音 | 可勾选；**默认勾选，即默认不播放音效**；取消勾选后点击桌宠才播放 |
| 甩飞碰壁 | 可勾选；默认开启；关闭后拖拽松手退回阶段 4 的弹性回位 |
| 语录/音效设置… | 打开非模态设置对话框：增删语录、导入/删除音效、静音与音量 |
| 影分身 → 生成 1 个 … 生成 5 个 | 将分身总数设为 1～5，重新排布并显示同款分身；没有角色时禁用 |
| 收回分身 | 一键关闭全部分身；没有分身时禁用 |
| 导出搞怪包… | 导出当前桌宠底图、语录、音效库和音效配置为 `.petpack`；没有桌宠时禁用 |
| 导入搞怪包… | 读取并应用他人的 `.petpack`；处理任务期间禁用 |
| 退出 | 始终位于菜单末尾；关闭桌宠并退出事件循环 |

- 气泡、静音、甩飞碰壁三个开关以及音量保存在 `prank_config.json`；重启后保持。
- 形态、发疯模式、分身数量、当前气泡不持久化；重启回到普通外形且没有分身。
- 设置对话框是非模态的（`isModal() == False`），可以同时在主窗口操作；它有“关闭”按钮、标题栏关闭按钮和 Esc 关闭方式。
- “恢复原样”不会改动词录、音效文件或气泡/静音/甩飞开关；它只复位视觉与动作状态。它隐藏当前气泡，但如果“气泡”仍开启，之后还会按计划再弹语录。
- 实际弹出 QMenu 的测试已验证：菜单可在多个分身、气泡打开时正常弹出，鼠标点击“退出”可以结束程序。

### 沙雕语录气泡

- 读取项目根目录的 `quotes.json`（UTF-8，也接受 BOM）。格式是字符串数组；也兼容 `{"quotes": [...]}` 对象形式。默认内置 22 条语录；单条最长 200 字符、最多 300 条。文件缺失或 JSON 非法时使用内置语录并显示启动提示。
- 显示时机：
  - 左键单击桌宠（未拖动）会随机显示一条语录；
  - 另外有一个随机 QTimer，在窗口显示期间每隔 **15～30 秒**自动显示一条。
  - 点击显示后会重新安排下一次自动显示的时间；自动显示后也会安排下一次。连续显示会尽量避免立即重复上一条。
- 气泡在 **4500 ms** 后自动隐藏；再次点击会刷新内容和隐藏计时。关闭“气泡”开关时立即隐藏当前气泡并停止定时器。
- 气泡是独立的 Qt Tool 顶层窗口，不是常驻子控件；使用 `Qt.WindowTransparentForInput`、`WA_TransparentForMouseEvents` 和 `WA_ShowWithoutActivating`，不抢焦点、不接收鼠标，因此不阻挡拖拽、点击或右键菜单。窗口会跟随桌宠并保持在屏幕内（优先在角色上方，放不下时放到下方，必要时在屏幕内夹取）。
- 气泡本身由 `prank_ui.SpeechBubbleWindow` 用 QPainter 绘制圆角底板、文字和指向桌宠的小尾巴；不会修改角色图片，也不发起网络请求。
- 语录设置：“语录/音效设置…”对话框提供语录列表、输入框、添加按钮和“删除所选语录”。添加/删除后立即写回 `quotes.json` 并更新气泡调度；空内容、重复内容、超长/超量会被拒绝并提示。
- 本阶段只读取启动时的 `quotes.json`；程序运行中从外部直接改文件不会热重载。通过设置对话框增删则立即生效。
- 语录内容完全来自本地静态文件，不是 AI 生成或 AI 对话气泡。

### 形态整活（Qt 变换与内存滤镜）

- **倒立**：垂直镜像（`scale(1, -1)`）；窗口尺寸保持原尺寸，角色上下颠倒。
- **压扁**：以 `(1.18, 0.64)` 缩放；窗口按变换后的包围盒调整，角色变矮变宽。
- **拉长**：以 `(0.88, 1.30)` 缩放；窗口按变换后的包围盒调整，角色变高变窄。
- **黑白**：在内存中把角色图转换到 Qt 灰度格式，再用原 alpha 作为掩码保留透明边缘；不修改原图。
- **发红**：在内存中将角色图转成预乘格式，并在角色不透明区域上叠加半透明红色（`CompositionMode_SourceAtop`）；透明边缘保持透明。
- **发疯模式**：约 2.9 / 2.2 逻辑像素的水平/垂直窗口高频抖动（约 12.5 / 10 Hz 的叠加正弦），叠加在当前窗口位置上；可单独开关，也可与其他形态组合。
- 所有变换都在绘制时通过 `QPainter` 完成；颜色滤镜结果缓存为内存中的 `QPixmap`，角色源 `QPixmap`、`_pet_image_png` 和磁盘上的图片文件均不被改写。切换形态时窗口以当前中心为锚点缩放并重新限制在屏幕内；分身和气泡会同步更新。
- 形态控件可以组合：例如“拉长 + 黑白”；同一类中的形态互斥。每个动作都是可勾选的；再次点击可关闭，也可以用“恢复原样”一键复位。
- 保存到 `.petpack` 或再次换图时，使用的基础图片是当前抠图，而不是当前屏幕上的变形画面。
- 窗口尺寸公式现在是：角色图先限制最长边 280 逻辑像素；设当前形态缩放为 `sx, sy`，可用内容宽高为 `ceil(角色宽×|sx|)`、`ceil(角色高×|sy|)`；窗口宽为 `max(220, 内容宽 + 8)`，高为 `max(140, 内容高 + 4)`。普通形态下与阶段 4 一致。

### 搞怪音效

- 音效库目录是 `assets/sounds/`，默认提供 4 个由程序在本地合成的短 WAV：`boing.wav`、`ding.wav`、`pop.wav`、`wah.wav`。没有下载音频文件，也没有音频版权依赖。
- 左键单击（未拖动）时，如果“静音”没有勾选，会从当前音效库中随机选择一个文件播放；拖动松手不播放。播放由 `QMediaPlayer` 异步完成，不占用 UI 线程，也不会因为播放失败阻塞点击。
- **默认静音**（`prank_config.json` 中 `sound_muted: true`），菜单“静音”和设置对话框里的“静音（不播放点击音效）”复选框都可以一键切换；静音时会停止当前正在播放的音效。
- Windows 上优先把 `QT_MULTIMEDIA_PREFERRED_PLUGINS` 设为 `windowsmediafoundation`（仅当用户没有自己设置时），因为本机 DirectShow 后端无法解码测试 MP3，而 Windows Media Foundation 可以同时播放 WAV 和 MP3。若系统没有 WMF 插件，Qt 会回退到默认后端。
- 设置对话框提供音效列表、静音复选框、0～100 音量滑条，以及：
  - “导入音效（WAV/MP3）…”：文件保存到 `assets/sounds/`，文件名会清理非法字符并在重名时自动加序号；单个文件最大 20 MB，音效库最多 100 个；
  - “删除所选音效”：从音效库移除所选文件（同时停止当前播放）。
- 音量、静音状态保存在 `prank_config.json` 并立即写入；重启后沿用。更换或删除音效文件后，下一次点击从新的列表随机选取。外部直接往 `assets/sounds` 放文件，需要重启（或在设置中重新导入）才会被扫描到。
- 只支持 `.wav` 和 `.mp3` 扩展名；导入时只做扩展名/文件大小/可读性检查，不转码、不做深度解码校验。无效音频可能在点击时静默失败。
- `.petpack` 中的“音效配置”会带上静音开关、音量和音效库文件；导入后会替换本地音效库，详见下文。

### 甩飞与碰壁

- 拖拽期间记录最近约 120 ms 的指针位置和时间；松手时按最近采样估算速度。速度低于 350 逻辑像素/秒、或者“甩飞碰壁”被关闭时，仍使用阶段 4 的弹性回位；速度足够且开关开启时进入惯性滑动。
- QTimer 的同一帧驱动惯性：速度上限 2200 逻辑像素/秒，每秒按约 1.35 的指数衰减，速度低于 60 时停止；碰到当前屏幕可用区域的左/右/上/下边界时，对应分量按 0.58 的恢复系数反向，窗口基准位置被夹在屏幕内。
- 每次撞边触发一次约 0.9 秒的眩晕：用额外的衰减正弦位移（水平约 5、垂直约 4 逻辑像素，约 10/12 Hz）叠加到窗口位置上，与呼吸/晃动/发疯/回位等偏移合成；不会修改角色图片。连续撞边会刷新眩晕时间。
- 拖拽途中、甩飞途中、眩晕途中左键按下都会取消惯性/眩晕并回到基准位置；点击“恢复原样”或关闭“甩飞碰壁”也会立即停止甩飞。撞边后的基准位置就是最终停留位置，不是拖拽前位置。
- “甩飞碰壁”默认开启；关闭后改用阶段 4 的弹性回位，不产生惯性滑动。速度阈值、摩擦、恢复系数和眩晕参数当前是代码常量，未放进配置文件。

### 影分身

- 右键“影分身”子菜单提供“生成 1 个”到“生成 5 个”；选择后会把分身总数设为该值（如果已有分身会先关闭再按新的数量重建，而不是在现有数量上追加），并排布在当前屏幕可用区域内。没有角色时该子菜单禁用。
- 每个分身是独立的透明 Qt Tool 顶层窗口，使用 `Qt.WindowTransparentForInput`、`WA_TransparentForMouseEvents`、`WA_ShowWithoutActivating`，不接收输入、不抢焦点；它们由同一个桌宠对象绘制，使用同一张角色图、相同形态和相同滤镜。
- 分身会跟随主桌宠的基准位置和当前动效（呼吸、甩飞、发疯等）；另外所有分身共享一个很轻的同步抖动（水平约 1.5、垂直约 1.0 逻辑像素，约 4.2 Hz），一起轻微晃动。分身不会复制气泡或设置对话框。
- 分身位置偏好主桌宠左侧/下方的格子，只在完全放进当前屏幕时优先选择，否则夹取到屏幕内；因此在边缘可能互相重叠。主桌宠换图或切换形态尺寸时，现有分身会按新尺寸重建。
- “收回分身”位于主菜单，一键关闭全部分身窗口；主窗口关闭时也会关闭全部分身。分身不持久化，重启后没有分身。
- 系统级测试检查了分身窗口的扩展样式：均包含 `WS_EX_TRANSPARENT`（鼠标穿透）和 `WS_EX_TOOLWINDOW`；关闭程序后没有分身窗口残留。

### 搞怪包（.petpack）

- `.petpack` 是 ZIP 文件。导出必须已有当前桌宠图片；会导出：
  - `manifest.json`：格式标识 `desktop-pet.petpack`、版本 `1`、创建时间 UTC、桌宠/语录/音效配置文件名、音效文件名列表；
  - `pet.png`：当前抠图底图（规范化成 RGBA PNG；**不包含当前倒立、压扁、拉长、滤镜或发疯效果**）；
  - `quotes.json`：当前内存中的语录列表；
  - `sound_config.json`：`{"muted": bool, "volume": 0~100}`；
  - `sounds/`：当前 `assets/sounds/` 中的所有 WAV/MP3 文件。
- 导出流程会先用 Pillow 验证/规范化桌宠图，验证音效大小，再用 `zipfile` 先写 `.part` 文件再替换目标。目标路径没有扩展名时会自动补 `.petpack`。图片文件大小上限 20 MB、单音效 20 MB、压缩包 80 MB、解压后总大小 120 MB、ZIP 条目 200 个；超出限制会给出中文错误提示。
- 导入流程：
  1. 选择 `.petpack`，解析并验证 manifest、版本、路径、大小、图片和全部音效；任何路径穿越（如 `../`）、绝对路径、重复文件名、非法音效扩展名或不支持版本都会被拒绝；
  2. 显示确认摘要，明确说明将替换当前桌宠、语录和音效库，并应用包内静音/音量、重置当前形态/发疯/分身/气泡；选择“否”不改动任何状态；
  3. 选择“是”后，把音效库替换为包内音效（当前库中不在包内的 WAV/MP3 会被移除，非音频文件保留），把包内桌宠保存为 `%APPDATA%\DesktopPet\outputs\pack_<哈希>_cutout.png`，写回 `quotes.json` 和 `prank_config.json` 的静音/音量；
  4. 当前桌宠立即换成导入的图片，主动画基准重新定位；形态/滤镜/发疯复位，收回分身并隐藏当前气泡；窗口重新计算尺寸；设置对话框若存在会刷新；
  5. 成功率/失败提示使用 `QMessageBox` 或状态 toast。读取/验证失败（无效包、损坏 ZIP、无效图片等）不会改变界面状态；若写入阶段才发生磁盘错误，可能留下部分已写文件并显示错误。
- 导入后 `window.original_path` 为空（没有原图路径），`displayed_path` 指向输出目录中的 `pack_..._cutout.png`；再次导出会使用当前图片。当前闹剧状态（形态、分身、气泡）被复位，气泡/甩飞开关本身保持不变。
- 包内不含 AI 配置、不联网、不执行脚本；只包含图片、文本和音频。导入后音效文件的原有位置和上层目录由应用控制。

### 本地搞怪数据与持久化

`prank_config.json` 当前默认内容：

```json
{
  "bubble_enabled": true,
  "sound_muted": true,
  "sound_volume": 60,
  "inertia_enabled": true
}
```

- `bubble_enabled`：是否允许点击/定时弹出语录气泡，默认 `true`。
- `sound_muted`：是否静音，默认 `true`（不扰民）；取消勾选后才有点击音效。
- `sound_volume`：QMediaPlayer 音量，0～100，默认 60。
- `inertia_enabled`：拖拽松手是否启用甩飞/碰壁，默认 `true`。
- 这些开关通过菜单/设置对话框修改时立即写回；启动时读取，文件缺失或损坏时用默认值并显示提示。它们不做外部文件热重载。
- `quotes.json` 默认是一个 22 项的字符串数组；经典设置对话框是增删入口。文件缺失/损坏时使用内置默认并提示。外部直接修改要重启才加载。
- 音效库不单独存文件清单；目录中的 `.wav`/`.mp3` 就是当前库。导入/删除/导入搞怪包时会刷新列表。
- 形态、发疯、分身数量、当前气泡以及甩飞/眩晕等瞬时状态不持久化；重启回到普通静止桌宠（如果关闭了气泡/音效则沿用开关）。
- 阶段 4 的 `config.json` 不在搞怪包中；包内只带“音效配置”，不带动效参数。

### 与阶段 4 动效、拖拽和菜单的配合

- 阶段 4 的一个 QTimer（默认 30 ms 一帧）继续统一推进呼吸、晃动、单击弹跳、拖拽回位，现在也推进甩飞、眩晕和分身同步；所有位移都加到窗口位置上，不改绘图像素。
- 左键按下会取消当前呼吸/晃动/弹跳/回位/甩飞/眩晕并回到基准位置，然后开始拖动，确保拖动仍精确跟随指针；松手按速度/开关选择甩飞或阶段 4 回位。
- 单击（未拖动）会同时触发阶段 4 弹跳、语录气泡（若开启）和随机音效（若非静音）；任何一项关闭都不影响其他项。
- 形态切换、发疯、甩飞、眩晕、分身和气泡跟随都基于同一窗口基准位置；气泡和分身的窗口不接收输入，因此不会挡住主窗口拖动或右键菜单。
- 右键菜单处理期间动效可以继续；退出时停止所有计时器并关闭气泡、分身、设置对话框和音频播放。
- 阶段 4 的“呼吸 2.6 秒/±3 像素、晃动 8～15 秒/0.5 秒/4 像素、单击 11 像素/280 ms、拖拽回位 7 像素/480 ms”默认值未变；`config.json` 仍可热更新。

## 保留的既有能力（阶段 1–4）

- 初始没有图片时显示 260 × 170 逻辑像素的半透明提示卡（四边各留 4 逻辑像素），显示“等待上传图片”；模型未下载时提示首次下载；换图后只显示透明角色，没有常驻卡片或按钮。
- 角色最长边限制为 280 逻辑像素（只缩小不放大）；窗口无边框、透明背景、始终置顶、`Qt.Tool`，不出现在任务栏。
- 左键拖动；单次拖动超过 6 逻辑像素开始；单击有弹跳；右键菜单提供换图、跳过抠图、退出及本阶段的整活入口。
- 图片读取、EXIF 方向修正、rembg CPU 抠图、透明 PNG 保存、模型下载均在 daemon 后台线程完成；UI 线程只通过 Qt 信号更新。
- 抠图结果按 alpha 外接框裁剪、最长边缩至不超过 512，保存为 RGBA PNG；跳过抠图不写输出、不调用 rembg、不需要模型。支持 PNG / JPG / JPEG / WebP，单张上限 6400 万像素。
- 模型名 `u2netp`，MD5 `8e83ca70e441ab06c318d82300c84806`；下载源依次为 Hugging Face 镜像（Heliosoph、xingren23、tomjackson2023、nfa04）和 GitHub 官方 release。本阶段回归重新走通了首次下载流程；回退源未逐一测试。
- 异常图片、模型/下载/写入失败显示中文错误提示，不崩溃并保留上一张桌宠；错误提示 6 秒后自动隐藏。

阶段 4 的 `config.json` 仍为（当前值在文件中可直接修改）：

```json
{
  "frame_interval_ms": 30,
  "breathing": {"enabled": true, "period_seconds": 2.6, "amplitude_px": 3.0},
  "sway": {"enabled": true, "min_interval_seconds": 8.0, "max_interval_seconds": 15.0, "duration_seconds": 0.5, "amplitude_px": 4.0},
  "elastic_return": {"enabled": true, "duration_ms": 480, "amplitude_px": 7.0},
  "click_bounce": {"enabled": true, "height_px": 11.0, "duration_ms": 280}
}
```

参数含义仍是：帧间隔 10～100 ms；呼吸周期 0.5～10 秒、幅度 0～20；晃动间隔 0.2～3600 秒、时长 0.05～5 秒、幅度 0～30；回位时长 50～5000 ms、幅度 0～40；单击高度 0～30、时长 50～3000 ms。`config.json` 显示期间每 1 秒检查修改时间/大小并热更新；无效 JSON 保留上次配置并提示。它的加载/校验逻辑在 `motion_config.py`。

### 状态提示

- 处理中、首次下载提示、错误、跳过模式切换、配置错误通过窗口底部临时 toast 显示；toast 鼠标穿透，跟随窗口，错误/加载失败分别自动隐藏。
- 语录气泡是独立的顶层窗口，不是 toast；`SpeechBubbleWindow` 自动隐藏，同样鼠标穿透。
- 设置对话框、搞怪包确认框和错误对话框是操作型窗口，不会替代主窗口的退出入口。

## 启动方式

**安装版（交付给朋友使用）**：双击 `DesktopPetSetup.exe`，按向导安装；安装完成后桌面会创建“自定义桌宠”快捷方式，开始菜单中也有启动和卸载入口。安装位置为 `%LOCALAPPDATA%\Programs\DesktopPet`，不需要管理员权限。详细步骤和 SmartScreen 处理见 `README.md`。

在项目根目录（`desktop-pet/`）执行：

```powershell
.\.venv\Scripts\python.exe main.py
```

或者先激活虚拟环境，再执行：

```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

首次安装或重建环境：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
```

下载较慢时可用 PyPI 镜像：

```powershell
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

构建 exe 和安装器（需要 Inno Setup 6）：

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

### 使用方式

1. **换图**：右键桌宠 →“换图”，选择 PNG / JPG / JPEG / WebP。首次需要下载模型和抠图。
2. **语录**：左键单击桌宠会随机弹语录（默认每 15～30 秒也会自动弹）；“语录/音效设置…”里可以添加或删除语录；“气泡”开关可一键关闭。
3. **音效**：默认静音；右键取消“静音”或到设置里取消静音后，单击桌宠会随机播放一个本地音效。设置里可导入 WAV/MP3、删除音效和调音量。
4. **形态整活**：右键选择“倒立”“压扁”“拉长”“黑白”“发红”“发疯模式”，可组合不同类别的效果；随时选择“恢复原样”。
5. **拖拽与甩飞**：左键拖动桌宠，松手后基准位置停在落点；快速甩出时会按速度惯性滑动并在屏幕边缘反弹、眩晕抖动。关闭“甩飞碰壁”则使用阶段 4 的回位。
6. **影分身**：右键“影分身”→“生成 N 个”（1～5）；它们一起跟随并轻微抖动；点击“收回分身”一键关闭。
7. **搞怪包**：右键“导出搞怪包…”选择 `.petpack` 保存当前桌宠、语录、音效库和音效配置；“导入搞怪包…”选择他人的包并确认后直接应用。
8. **退出**：右键菜单最底部“退出”；气泡、分身和设置对话框会随之清理。设置对话框的关闭按钮、标题栏关闭和 Esc 也可以关闭该对话框。

## 依赖安装说明

| 依赖 | 用途 | 使用阶段 |
| --- | --- | --- |
| `PyQt5` | 窗口、鼠标交互、右键菜单、QTimer 动效、文件选择框；`QtMultimedia` 播放本地音频；Qt 变换/滤镜；QtNetwork 单实例通信 | 运行时 / 构建时打包 |
| `Pillow` | 图片读取、EXIF 处理、裁剪、缩放、保存及搞怪包图片验证 | 运行时 / 构建时打包 |
| `rembg[cpu]` | 本地 CPU 抠图；`[cpu]` 附带 onnxruntime | 运行时 / 构建时打包 |
| `pyinstaller` | 以 `--onedir` 打包无控制台 `DesktopPet.exe` 和 `_internal` | 仅构建时 |
| Inno Setup 6.x Unicode | 把整个 `dist\DesktopPet\` 编译成 `DesktopPetSetup.exe` 安装器；不是 pip 包、不是运行依赖 | 仅构建时（本次 6.7.4） |

- `requirements.txt` 仍为：`PyQt5>=5.15.9`、`Pillow>=10.0.0`、`rembg[cpu]>=2.0.93,<3.0.0`、`pyinstaller>=6.0.0`。没有新增 pip 依赖；`QtMultimedia` 和 `QtNetwork` 包含在 PyQt5 wheel 中。Inno Setup 需要单独安装，本次构建使用 6.7.4。
- 当前在 Windows（NT 10.0.26300）+ Python 3.12.10 下验证；已安装版本：PyQt5 5.15.11（Qt 5.15.2）、Pillow 13.0.0、rembg 2.0.93、onnxruntime 1.32.0、pyinstaller 6.22.3。
- `rembg 2.0.93` 要求 Python `>=3.12,<4.0`，推荐 Python 3.12。
- 在 Windows 上，`main.py` 在导入 PyQt5 之前预加载 onnxruntime，避免 DLL 加载顺序崩溃；rembg 在后台线程中懒加载。
- Qt 插件路径在非 ASCII Windows 用户名下可能解析异常；`_configure_qt_plugin_paths()` 通过环境变量指定真实的 PyQt5 插件路径。
- 本地音频优先使用 Windows Media Foundation（`QT_MULTIMEDIA_PREFERRED_PLUGINS=windowsmediafoundation`，仅当该环境变量未由用户设置时）；Windows 10 及以上通常自带该组件。
- 安装版额外依赖随 exe 打包的 Python 运行时、Qt 插件、onnxruntime 及 VC 运行库；目标机不需要安装 Python 或上述 pip 包。

## 验收记录

- [x] 不配置任何 AI API 也能完整使用；没有调用 AI/在线语录/在线音效。
- [x] 点击和定时都会弹出本地 `quotes.json` 中的语录气泡；气泡自动消失、鼠标穿透、不阻挡交互。
- [x] 设置对话框支持增删语录并立即写入 `quotes.json`。
- [x] 右键菜单提供倒立、压扁、拉长、黑白、发红、发疯模式；可一键“恢复原样”；不修改原图文件。
- [x] 单击随机本地音效；默认静音，可一键切换；支持导入 MP3/WAV 和删除音效。
- [x] 拖拽松手按速度产生惯性滑动；撞到屏幕边缘反向并触发眩晕抖动；可关闭甩飞、可被按下/恢复动作中止。
- [x] 影分身可生成 1～5 个同款分身，一起轻微抖动；可一键收回全部。
- [x] 当前桌宠（基础抠图）、语录、音效库和音效配置可导出为 `.petpack`；导入他人 `.petpack` 后直接应用，并重置相关瞬时状态。
- [x] 所有搞怪功能有明确的勾选开关、设置入口或恢复按钮；退出操作始终可用于菜单末尾。
- [x] 关闭程序后气泡、分身、设置对话框均被关闭；系统级测试确认进程退出后没有残留目标窗口。
- [x] 阶段 4 的呼吸、配置热更新，以及阶段 2/3 的真实 rembg、首次模型下载、跳过、换图、退出等功能回归通过。

阶段 7 交付验收：

- [x] PyInstaller 使用 `--onedir --windowed --name DesktopPet --icon assets\app.ico --add-data "assets;assets"` 构建；输出 `dist\DesktopPet\DesktopPet.exe` 和 `_internal`，PE 子系统为 GUI（subsystem=2），无控制台窗口，旧的 onefile `dist\DesktopPet.exe` 已删除。
- [x] 打包资源通过 `sys._MEIPASS`（onedir 时为 `_internal`）读取；首次启动把默认配置、语录、音效复制到 `%APPDATA%\DesktopPet`，源码模式路径保持原样。
- [x] `installer\DesktopPetSetup.iss` 与 `build.ps1` 保存为 UTF-8 with BOM；安装器用 Inno Setup 6.7.4 Unicode 编译，`SetupLogging=yes`；安装日志显示长路径（含 `MengメFing` 的临时目录），未依赖 `MENGメ~1` 短路径。
- [x] `[Files]` 递归打包 `dist\DesktopPet\*`；安装后目录包含 `DesktopPet.exe`、`_internal\`、`README.md`、`assets\app.ico` 和卸载程序；默认目录为 `{localappdata}\Programs\DesktopPet`，`PrivilegesRequired=lowest`，测试中为非管理员/非管理安装模式。
- [x] 安装后自动出现桌面快捷方式“自定义桌宠”、开始菜单启动/卸载入口；快捷方式目标为 `{app}\DesktopPet.exe`，图标为 `{app}\assets\app.ico`。
- [x] 通过桌面快捷方式启动成功，桌宠主窗口出现，安装版首次启动在 `%APPDATA%\DesktopPet` 生成默认配置/语录/音效。
- [x] 安装版使用仅含系统目录的 PATH 启动；通过真实右键菜单和原生文件对话框选择图片，首次下载模型（MD5 `8e83ca70e441ab06c318d82300c84806`）并完成 rembg 抠图，输出 RGBA 图像、透明区域非空，桌宠窗口尺寸变化并显示角色。
- [x] 重复启动只激活原桌宠；第二实例退出码 0（本次约 0.66 秒），始终只有 1 个桌宠窗口。
- [x] 右键菜单“退出”可关闭程序，主进程退出码 0，无残留目标窗口。
- [x] 卸载清除安装目录（含 `_internal`）、桌面/开始菜单快捷方式、卸载注册表项，以及 UserAppData/LocalAppData 中本程序的配置、模型、输出和锁目录（含测试标记文件）。
- [x] `README.md` 包含安装步骤、首次模型下载、SmartScreen“更多信息 → 仍要运行”、右键以管理员身份运行、`TEMP`/`TMP` 改到 `C:\Temp` 的故障处理、验收清单和卸载说明。

说明：当前 Windows 工具会话实际账户名为 `Meng乄Fing`（同样是含非 ASCII 字符的账户）；本机无法切换到名为 `MengメFing` 的第二个账户。因此安装器源文件/临时目录/安装环境以及应用的 APPDATA/LOCALAPPDATA 测试路径均使用了包含 `MengメFing` 的目录，以覆盖该用户名和 8.3 短路径相关的 Unicode/长路径问题。

## 已知限制

- 默认音效是静音的（不扰民）。要听点击音效必须取消“静音”或设置中的静音勾选；菜单和对话框都不会主动发出声音。
- 音效播放后端依赖 QtMultimedia。当前在 Windows 上优先使用 WMF；若系统缺少 WMF 插件或用户自行改回 DirectShow，MP3 的兼容性取决于系统解码器。本次测试中 DirectShow 无法播放测试 MP3，而 WMF 可正常播放 WAV/MP3。播放错误不弹窗，只可能静默无声音。
- 导入音频只验证扩展名/大小/是否可读，不做深度解码；损坏的 WAV/MP3 也会被复制进音效库，点击时可能静默失败。
- 语录 `quotes.json` 和 `prank_config.json` 只在启动及设置操作时加载/写入，不做外部文件热重载；从外部修改需要重启。音效目录也只在启动、导入/删除/导入搞怪包时扫描。
- 气泡的自动间隔固定为 15～30 秒、显示 4500 ms（用于测试时通过临时覆盖常量验证）；这两个数值未放进 `config.json`。点击会推迟下一次自动气泡。
- “恢复原样”会同时清除形态/滤镜/发疯、收回分身、隐藏当前气泡并停止甩飞/眩晕；它不会关闭“气泡”或“甩飞碰壁”开关，也不会取消“静音”。如需完全停用这些功能，请再点对应开关。
- 形态、发疯、分身数量、当前气泡不保存；重启后恢复普通形态且没有分身。保存的是气泡/静音/甩飞开关和音量。
- 形态缩放固定为倒立镜像、压扁 (1.18, 0.64)、拉长 (0.88, 1.30)；不能自定义比例。发疯/眩晕/甩飞的速度阈值、摩擦、恢复系数和振幅是代码常量，未提供 UI 或配置文件。
- 分身是跟随主桌宠的独立顶层窗口，位置按当前屏幕自动排布并夹取；靠近屏幕边缘时可能互相重叠。分身的生成动作设置“当前总数”，不是在已有数量上追加。分身不接收鼠标事件，不能单独拖动。
- 甩飞、碰到边缘和眩晕在逻辑像素坐标中计算，并限制在当前屏幕的可用区域；未对多显示器、不同 DPI 之间跨屏甩飞做专项适配。
- 搞怪包导入会**替换**当前音效库：包中不存在的本地 WAV/MP3 会被移除，非音频文件保留；导入前会弹出确认。不能只导入其中一部分内容。包内要求有有效的 `pet.png`、`quotes.json` 和 `sound_config.json`。重复导入相同桌宠会覆盖同一哈希的 `pack_*_cutout.png`。
- 导入/导出在 UI 线程同步执行压缩/解压和文件复制；正常大小很快，但接近上限的超大包可能短暂卡住界面。包格式大小上限见上文。
- 形态/滤镜只影响屏幕渲染；导出的 `.petpack` 始终是不含形态效果的基础抠图。当前屏幕上的变形不能保存为新的基础抠图。
- 设置对话框非模态且置顶，窗口较大，可能遮挡桌宠；用“关闭”按钮、标题栏关闭按钮或 Esc 关闭。若同时打开系统或确认对话框，它们会出现在前面。
- 右键菜单有 18 个顶层项及一个分身子菜单；在 3072 × 1920、200% 缩放的验证屏幕上可完整显示。更小的屏幕可能依赖 Qt 菜单的滚动行为，未做专门测试。
- 气泡是本地静态语录展示，不具备 AI 人设、记忆、对话或上下文能力；仍然没有自动走动。
- 源码模式仍通过 `.venv` 的 `python main.py` 启动并显示控制台；安装版无控制台。窗口位置不保存，重启回右上角；跳过抠图状态不保存；复杂抠图质量有限；模型下载回退源未逐一测试。
- 最终 onedir 程序文件夹共 493 个文件、约 393 MiB，安装器约 131 MiB；启动时不再向 `%TEMP%` 解压 `_MEI` 目录，因此不会触发 onefile 的“Could not create temporary directory!”问题。安装器自身仍需使用 `%TEMP%`；权限异常时可按 README 把 `TEMP`/`TMP` 临时改到 `C:\Temp`。本次安装版第二实例约 0.66 秒退出。
- 单实例锁与 `QLocalServer` 名称按当前用户的 `%LOCALAPPDATA%\DesktopPet\instance.lock` 生成；不同 Windows 用户各自独立。通过任务管理器结束进程时若留下锁文件，QLockFile 会在下次启动按 stale 规则清理。
- 安装器与 exe 均没有代码签名证书，Windows 可能提示“未知发布者”；README 提供“更多信息 → 仍要运行”的操作。交付前未能自动化验证在另一台全新无 Python 物理机上的安装；已验证移除 PATH 中 Python 后安装版可直接运行，以及用真实安装器完成安装/卸载。当前工具会话的登录账户实际是 `Meng乄Fing`，本机没有名为 `MengメFing` 的可切换账户；已用包含 `MengメFing` 的安装源、TEMP/TMP 和应用数据路径复测非 ASCII/长路径行为。
- 当前工具宿主对从“下载”目录直接启动的未签名安装器仍可能增加额外的 Windows 文件安全提示/限制；本次安装验收把同一 `DesktopPetSetup.exe` 复制到 `%TEMP%\MengメFing\` 后以 Unicode 长路径进行静默安装；未自动逐项点击 SmartScreen 界面，README 已给出人工操作步骤。
- 安装版把 `NUMBA_DISABLE_JIT=1` 作为 PyMatting 无法在打包环境中定位 `@njit(cache=True)` 源文件的规避措施；默认 U2Net 路径不依赖 PyMatting 的 JIT 性能，因此本次模型推理工作正常。将来若启用依赖 PyMatting JIT 的 alpha matting，需要重新评估这一开关。Numba 的 TBB 可选库未打包（日志有 `tbb12.dll` 缺失告警），默认推理路径不受影响。
- 安装版将可写配置、语录和音效放到 `%APPDATA%\DesktopPet`，不会把默认文件复制到安装目录；源码模式的同名文件仍位于项目根目录。打包版的 `sys._MEIPASS` 指向安装目录下只读的 `_internal`，不要在那里保存用户数据。
- 卸载会删除 `%APPDATA%\DesktopPet` 和 `%LOCALAPPDATA%\DesktopPet`，包括下载过的模型、输出的抠图、语录、音效和单实例锁目录；不会保留用户数据。

## 后续计划

1. 把气泡间隔/显示时长、甩飞物理参数、发疯/分身抖动参数也做成可选配置，并在设置界面中暴露。
2. 增加位置记忆、多显示器适配和“回到右上角”。
3. 增加更多本地语录包/音效管理能力（搜索、启用/停用单个音效、导入拖动文件等）。
4. 评估为 exe 和安装器获取代码签名证书，减少 SmartScreen 提示；增加安装器语言选择、自动更新或版本迁移策略。
5. 评估更高质量的抠图模型与 alpha matting（如启用，需重新验证打包后的 PyMatting/Numba 路径）。
6. 如用户明确需要，再评估 AI 人设/对话功能；当前所有气泡、音效、形态、分身和包导入都不调用 AI。

## 验证详情

验证日期：2026-12-16。

验证环境：Windows（NT 10.0.26300）、Python 3.12.10、PyQt5 5.15.11 / Qt 5.15.2、Pillow 13.0.0、rembg 2.0.93、onnxruntime 1.32.0、PyInstaller 6.22.3、Inno Setup 6.7.4；主屏 3072 × 1920、系统缩放 200%、可用区域 3072 × 1824。QtMultimedia 后端使用 Windows Media Foundation；Qt 安装包含 `dsengine.dll`、`wmfengine.dll` 和 `qtaudio_windows.dll`。

阶段 5 的验证图片来自 rembg 的公开示例、自绘透明 PNG 测试角色，以及一段公开的 1 秒静音 MP3 样本；阶段 7 onedir 安装版验收使用自绘猫图标合成图（`assets/app_icon_preview.png` 叠在浅色背景上），并在文件名中使用中文，用它验证非 ASCII 文件路径和真实 rembg 抠图。所有这些测试输入仅用于本地验收，未随项目交付。默认 WAV 音效由本项目用 Python 标准库合成。

### 阶段 7 onedir 修复验收

| 验证项 | 验证方式 | 结果 |
| --- | --- | --- |
| PyInstaller onedir 构建 | 用 `build.ps1` 执行 `--onedir --windowed --name DesktopPet --icon assets\app.ico --add-data "assets;assets"`，检查输出目录、PE 头和文件清单 | 通过；输出 `dist\DesktopPet\DesktopPet.exe`（15,629,283 字节，SHA-256 `D359386581E915710B9DF9A00CA6DAA93E2E47941F5E80A3F94AD9EEC03ED5CC`）和 `_internal`；整个应用目录 493 个文件、411,713,646 字节；exe 为 x64 SEH PE、GUI 子系统 2、无控制台。旧的 onefile `dist\DesktopPet.exe` 已删除。 |
| 资源与模型 | 检查 `_internal` 中的默认文件，并在干净的测试 APPDATA 中首次换图 | 通过；`_internal` 含 `config.json`、`quotes.json`、`prank_config.json`、4 个 WAV、`app.ico`；`dist` 下没有 `*.onnx`/`u2netp.onnx`，模型仍只在首次换图时下载到 `%APPDATA%\DesktopPet\models\u2netp\u2netp.onnx`。 |
| 构建兼容处理 | 检查构建日志与打包运行行为 | 通过；非 ASCII 构建路径仍通过 ASCII junction 规避 PyInstaller 的 Qt 路径问题；运行时 hook 先于 PyQt5 加载 onnxruntime；打包版 `NUMBA_DISABLE_JIT=1` 避开 PyMatting 的 Numba 源文件缓存问题；`--copy-metadata pymatting/rembg` 解决元数据缺失。 |
| Inno Setup 版本与编码 | 读取已安装 Inno Setup 注册表项、编译日志，检查 `.iss`/`build.ps1` 文件头 | 通过；已从 Inno Setup 6.7.3 升级到 **6.7.4 Unicode**（注册表显示 Inno Setup version 6.7.4）；`installer\DesktopPetSetup.iss` 和 `build.ps1` 均为 UTF-8 with BOM（文件头 `EF BB BF`）；安装器 manifest 为 `asInvoker`，无管理员权限要求。 |
| 安装器编译与递归打包 | 用 Inno Setup 6.7.4 的 `ISCC.exe` 编译 `installer\DesktopPetSetup.iss`，检查生成文件和 `[Files]` 规则 | 通过；`dist\DesktopPetSetup.exe` 为 136,954,332 字节，SHA-256 `E40DD2F45D8A7FB6489B4A0537DF0B1B367B626BA5348E553F385582DDED16D2`；`[Files]` 为 `Source: "..\dist\DesktopPet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs`；快捷方式目标为 `{app}\DesktopPet.exe`、图标为 `{app}\assets\app.ico`。 |
| Unicode 长路径安装 | 把最终安装器复制到 `%TEMP%\MengメFing\DesktopPetSetup.exe`，将 `TEMP`/`TMP` 指向 `%TEMP%\MengメFing\Temp`，用 `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART` 安装并读取日志 | 通过；安装退出码 0；日志显示 Inno Setup version 6.7.4、`Created temporary directory: C:\Users\Meng乄Fing\AppData\Local\Temp\MengメFing\Temp\is-3KTNSSRG0C.tmp`（长 Unicode 路径），未出现 `MENGメ~1` 短路径；`User privileges: None`、`Administrative install mode: No`；安装到 `%LOCALAPPDATA%\Programs\DesktopPet`，日志以 `Installation process succeeded.` 结束；安装后的 `DesktopPet.exe` 与 `dist\DesktopPet\DesktopPet.exe` 哈希一致。 |
| 安装内容与入口 | 检查安装目录、`.lnk` 目标和 HKCU 卸载项 | 通过；安装目录含 `DesktopPet.exe`、`_internal\`、`README.md`、`assets\app.ico`、`unins000.exe`/`.dat`；桌面“自定义桌宠”和开始菜单“自定义桌宠”均指向安装目录 exe，图标为 `{app}\assets\app.ico,0`；开始菜单“卸载自定义桌宠”存在；HKCU 卸载项 `DisplayName=自定义桌宠 1.0.0`。 |
| 桌面快捷方式启动 | 用 `Start-Process` 打开安装器创建的桌面 `自定义桌宠.lnk` | 通过；启动桌面快捷方式后出现 `桌面宠物` Qt.Tool 主窗口，并且真实 `%APPDATA%\DesktopPet` 首次生成 `config.json`、`quotes.json`、`prank_config.json` 和 `sounds` 目录。 |
| 安装版上传、抠图与显示 | 以仅含系统目录的 PATH、隔离的 APPDATA/LOCALAPPDATA/TEMP 启动安装版 exe；通过真实右键菜单 → 换图 → 原生文件对话框选择 `测试图片_猫.png` | 通过；测试路径为 `C:\Users\Meng乄Fing\Downloads\MengメFing-test\appenv\...`，文件对话框使用真实控件；首次下载模型 MD5 `8e83ca70e441ab06c318d82300c84806`；输出 `测试图片_猫_32a640de_cutout.png`，模式 RGBA、271×292、非零 alpha 像素 54,259；主窗口从 520×340 变为 534×568 物理像素并显示角色（截图核对）。测试 TEMP 下未产生 `_MEI` 目录。 |
| 单实例 | 在首个桌宠运行时以相同隔离环境再次启动安装版 exe | 通过；第二实例退出码 0，耗时约 0.66 秒；前后桌宠窗口 PID 集合均为 `{52780}`，窗口数为 1。 |
| 右键退出 | 使用真实右键 QMenu，鼠标点击“退出” | 通过；主窗口消失，`primary_exit_code=0`，无残留目标窗口。 |
| 卸载干净 | 在真实 `%APPDATA%\DesktopPet` 和 `%LOCALAPPDATA%\DesktopPet` 放置标记文件，调用安装后的 `unins000.exe /VERYSILENT` | 通过；卸载退出码 0；安装目录、桌面/开始菜单快捷方式、开始菜单组、HKCU 卸载项以及两个带标记的用户数据目录全部消失。 |

说明：

- 当前 Windows 工具会话实际账户名为 `Meng乄Fing`（也是非 ASCII 用户名）；本机没有名为 `MengメFing` 的账户可用来登录。为专门覆盖报错中的用户名，以上安装器副本、`TEMP`/`TMP`、APPDATA 和 LOCALAPPDATA 测试路径均包含 `MengメFing`，并验证了 Inno Setup/OneDir 在这些长 Unicode 路径下工作。
- 当前工具宿主对“下载”目录直接启动的未签名安装器可能附加额外的 Windows 文件安全提示；本次安装验收用同一安装器的临时副本在 Unicode 临时目录中静默安装。SmartScreen 的“更多信息 → 仍要运行”界面未自动化点击，README 给出人工处理步骤。
- Inno Setup 从 6.7.3 升级到 6.7.4 时仅重新编译了安装器，没有重建 onedir 应用目录；升级前后 `dist\DesktopPet\DesktopPet.exe` 的哈希保持不变。完整的安装版 GUI 流程（真实菜单、原生文件对话框、上传/抠图/显示、单实例、退出）是在升级前用 6.7.3 安装的同一份 onedir 应用内容完成的；6.7.4 安装器重新安装后复验了安装、快捷方式启动、卸载和安装后 exe 哈希一致，但没有在升级后的安装器上重复整个 GUI 流程。

### 阶段 5 自动化测试

| 测试组 | 检查数 | 结果与关键数据 |
| --- | --- | --- |
| 搞怪数据层单元测试（`prank.py`） | 41 | 全部通过。配置/语录缺失、非法 JSON、类型错误、BOM、空/超长/重复列表、音效导入/重名/非法扩展名/路径穿越、`.petpack` 导出读取、ZIP 路径穿越、缺少文件、错误格式/版本、无效图片、非法音效名均按预期处理；临时 `.part` 文件无残留。 |
| 核心整活行为测试（`stage5_core_test.py`） | 162 | 全部通过。点击气泡、自动隐藏、缩短间隔后的周期气泡、气泡开关、设置对话框增删语录、真实 WAV/MP3 导入、MP3 可由 WMF 加载、静音/音量、音量持久化、点击实际播放、形态尺寸、灰度/发红像素统计、像素未改写、发疯抖动、分身 1～5 生成/同步抖动/收回、甩飞触发/撞边反向/眩晕/停止、关闭甩飞后的弹性回位、恢复原样、关闭时连气泡/分身/设置窗口一起清理。 |
| `.petpack` 界面测试（`stage5_pack_test.py`） | 46 | 全部通过。导出使用实际菜单动作和模拟文件框；包内桌宠为未变形的当前底图，语录/音效库/静音与音量正确；损坏包只警告不改状态；取消导入不改状态；确认导入后图片字节、显示文件、语录、静音/音量、音效库全部应用，原本地多余音效被移除，形态/分身/气泡复位；设置对话框同步；再次导出得到同一桌宠/语录/音效。 |
| 旧功能回归（`stage5_regression_test.py`） | 29 | 全部通过。使用交付的默认文件与隔离的测试用 `APPDATA` 路径完成首次模型下载和 rembg：输出 147×280 显示角色、220×284 窗口，输出 RGBA PNG；呼吸回归保持 ±3 逻辑像素；第二阶段窗口的 `config.json` 热更新把帧间隔 30→20 ms、呼吸幅度 3→8、周期 2.6→0.8，并实测呼吸幅度随之变化。 |
| **合计** | **278** | **全部通过（0 失败）**。 |

补充说明：

- 气泡自动隐藏测试把 `BUBBLE_VISIBLE_MS` 临时缩短到 260 ms，周期气泡测试把间隔临时缩短到 0.24～0.3 秒；产品默认值仍是 4.5 秒 / 15～30 秒，已在同一测试中检查默认常量。
- 文件选择框、确认框在自动化中使用测试替身/模拟返回值；真实右键 QMenu 的弹出与“退出”点击由下一节的真实菜单测试和系统级测试覆盖。
- 测试期间创建了隔离的 `.test-data`、`.test-inputs` 和测试用 `APPDATA`；交付的 `quotes.json`、`prank_config.json`、`config.json` 和 `assets/sounds` 未被测试改写。

### 阶段 5 系统级、真实菜单和生命周期验证

| 验证项 | 验证方式 | 结果 |
| --- | --- | --- |
| 真实应用启动 | 用 `.venv\Scripts\python.exe main.py` 和默认文件启动，读取 Windows 窗口样式与尺寸 | 通过；空状态窗口 520 × 340 物理像素（260 × 170 逻辑像素），无标题栏、始终置顶、工具窗口，stderr 为空；WM_CLOSE 后退出码 0，无目标窗口残留。 |
| 功能宿主窗口 | 宿主显示拉伸+灰度形态的桌宠、3 个分身、1 个语录气泡和 1 个设置对话框 | 通过；同时找到 1 个“桌面宠物”、3 个“桌宠分身”、1 个“桌宠语录”、1 个“搞怪整活设置”窗口；主窗口 440 × 736、分身窗口 440 × 736、气泡 504 × 94 物理像素；截图显示设置对话框与桌面内容，无黑底。 |
| 分身/气泡穿透与工具窗口样式 | 读取原生 `GWL_EXSTYLE` | 通过；3 个分身的扩展样式均包含 `WS_EX_TRANSPARENT`、`WS_EX_LAYERED`、`WS_EX_TOOLWINDOW`；气泡同样包含这三项。设置对话框是正常可交互窗口。 |
| 关闭后不残留 | 宿主在分身/气泡/设置窗口打开时通过菜单动作退出；比较退出前后的可见窗口标题和计数 | 通过；退出前 1+3+1+1 个目标窗口，退出后全部为 0；进程退出码 0、stderr 为空。 |
| 真实右键菜单 | 使用真实 QMenu，保持 2 个分身和气泡打开，用 QTest 鼠标点击菜单中的“退出” | 通过；菜单显示全部 18 个顶层动作及子菜单，点击“退出”成功，未走 `.trigger()` 兜底；事件循环约 0.37 秒退出，退出码 0，主窗口、分身、气泡均不再可见。 |
| 真实单击音效/MP3 播放 | 用独立 QMediaPlayer 探测设置中的真实 MP3，并在点击测试中检查媒体路径 | 通过；WMF 下 WAV 和 MP3 均无资源错误；点击后 QMediaPlayer 的媒体文件位于测试音效目录且为当前音效库成员。DirectShow 下本机测试 MP3 报 0x80040266，因此程序默认优先 WMF。 |

### 清理

- 验收过程中生成的测试图片、测试脚本、测试配置、测试用 `APPDATA`、测试用模型/输出缓存、截图、临时安装副本、Inno Setup 安装器下载文件、带 Unicode 的临时目录，以及真实 `%APPDATA%\DesktopPet`、`%LOCALAPPDATA%\DesktopPet`、测试快捷方式、测试用注册表和临时构建目录均已清理；测试用安装器已卸载。
- 当前交付目录只保留项目源码、项目自带配置/语录/音效、`.venv`、`assets`（含图标）、构建辅助脚本、安装器脚本、`README.md`、本文件，以及 `dist\DesktopPet\`（onedir 程序文件夹）和 `dist\DesktopPetSetup.exe`；用户第一次实际使用时仍会经历一次模型下载并看到首次提示。
- 构建机保留 Inno Setup 6.7.4 作为后续构建工具（不在项目目录内，也不会被安装到最终用户机器）。
- 阶段 1 的“上传图片”按钮在阶段 3 已替换为右键菜单的“换图”；阶段 4 的动效配置和阶段 5 的整活入口都在当前菜单中并存。
