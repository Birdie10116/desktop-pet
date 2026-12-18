# 自定义桌宠（DesktopPet）

把一张图片变成会呼吸、会整活的透明桌面宠物。程序使用 PyInstaller 的 `--onedir` 方式打包为 `DesktopPet` 文件夹，并通过 Inno Setup 6 生成安装器；安装和运行时都不需要安装 Python，也不需要运行时解压到 `%TEMP%`。适用于 Windows 10/11（64 位）。

## 安装步骤

1. 双击 `DesktopPetSetup.exe`。
2. 如果 Windows 弹出 **“Windows 已保护你的电脑”**（未知发布者），这是未做代码签名的正常提示。按下面的“SmartScreen 提示”操作后继续安装。
3. 按安装向导完成安装。安装器按当前用户安装，不需要管理员权限：
   - 程序目录：`%LOCALAPPDATA%\Programs\DesktopPet`
   - 桌面快捷方式：**自定义桌宠**
   - 开始菜单：**自定义桌宠**（包含启动和卸载入口）
4. 双击桌面上的 **“自定义桌宠”** 图标启动。
5. 右键桌宠 → **换图**，选择一张 PNG / JPG / JPEG / WebP 图片。第一次抠图会需要下载模型，详见下一节。
6. 需要退出时，右键桌宠 → **退出**。
7. 需要卸载时，打开开始菜单中的 **“卸载自定义桌宠”**，或在 Windows 设置 → 应用 中找到 **自定义桌宠** 卸载。

> 安装包是未签名的个人项目文件，所以 Windows 可能提示“未知发布者”；这并不代表安装包损坏。

## 首次抠图需要下载模型

安装包不会把 rembg 模型打进 exe，以控制安装包体积。第一次点击“换图”时，程序会联网下载 `u2netp` 模型（约 4.6 MB）：

- 下载源依次尝试 Hugging Face 镜像和 GitHub 官方发布页；全部下载后都会做 MD5 校验。
- 下载过程中，桌宠会显示加载提示；模型越大或网络越慢，首次等待时间越长。
- 下载成功后模型保存在：

  ```text
  %APPDATA%\DesktopPet\models\u2netp\u2netp.onnx
  ```

- 之后再次换图或重启程序都可以直接使用本地模型，不需要重新下载。
- 如果首次下载失败，请确认网络能访问这些下载源，然后重试换图。已下载的模型会保留在本地。

## SmartScreen 提示“未知发布者”时如何处理

安装器和程序都没有数字签名，Windows 10/11 可能显示：

1. 蓝色窗口：**“Windows 已保护你的电脑”**，发布者显示为 **未知发布者**。
2. 单击窗口中的 **“更多信息”**。
3. 出现 **“仍要运行”** 按钮后，单击它继续。
4. 如果安装器运行时再次出现类似提示，按同样方式处理。

这是 SmartScreen 对未签名可执行文件的默认提醒。只有当你确认安装包来自可信的人时，才应选择“仍要运行”。

## 安装器被系统拦截或临时目录权限异常

- 如果安装器仍被系统拦截，可右键 `DesktopPetSetup.exe` → **以管理员身份运行**，再按向导继续。程序安装目录仍为 `%LOCALAPPDATA%\Programs\DesktopPet`。
- 如果提示“无法创建临时目录”、`Could not create temporary directory!` 或出现 `TEMP`/`TMP` 权限错误，可把当前用户的 `TEMP`、`TMP` 临时指向 `C:\Temp` 后再安装。例如在 PowerShell 中执行：

  ```powershell
  New-Item -ItemType Directory -Force C:\Temp
  $env:TEMP = 'C:\Temp'
  $env:TMP = 'C:\Temp'
  .\DesktopPetSetup.exe
  ```

  也可以在“系统属性 → 环境变量”中把当前用户的 `TEMP`、`TMP` 改为 `C:\Temp`，重新登录后再双击安装器。安装完成后建议改回原来的临时目录。
- 安装版本身是文件夹式程序，启动时不会再向 `%TEMP%` 解压；上面的临时目录设置只用于安装器自身的临时文件。

## 首次使用与桌面行为

- **右键菜单**：换图、形态整活（倒立 / 压扁 / 拉长 / 黑白 / 发红 / 发疯）、恢复原样、气泡、静音、甩飞碰壁、语录/音效设置、影分身、搞怪包导入/导出、退出。
- **音效默认静音**：为了不打扰人，点击音效默认关闭。想要声音时，右键取消勾选 **“静音”**，或到“语录/音效设置…”中调整。
- **语录/音效设置**：支持增删语录、导入 WAV/MP3 和调节音量。
- **拖拽**：左键按住拖动；快速甩出会在屏幕边缘反弹并眩晕。
- **导入搞怪包**：支持导入他人的 `.petpack` 桌宠包。
- 桌宠没有任务栏窗口，需要通过右键菜单退出；退出后不会残留分身、气泡或设置窗口。
- 重复双击桌面快捷方式不会启动第二个桌宠：程序会自动激活已经运行的桌宠实例。

用户数据保存在 `%APPDATA%\DesktopPet`，包括：

```text
config.json           动效参数（显示期间可热更新）
quotes.json           本机语录
prank_config.json     气泡/静音/音量/甩飞开关
assets\sounds\        点击音效库
models\u2netp\        首次下载的抠图模型
outputs\              抠图结果
```

安装器卸载时会一并删除这些用户数据、桌面和开始菜单快捷方式以及安装目录。

## 验收清单

在**未安装 Python** 的 Windows 10/11（64 位）电脑上：

- [ ] 双击 `DesktopPetSetup.exe` 可以完成安装，不需要管理员权限，也不需要 Python。
- [ ] 桌面出现 **“自定义桌宠”** 快捷方式，双击后能启动桌宠。
- [ ] 右键 → **换图** → 选择图片，首次能下载模型并完成抠图，随后显示透明桌宠。
- [ ] 右键 → **退出** 可以关闭桌宠。
- [ ] 重复双击桌面快捷方式不会出现第二个桌宠实例，只会激活已有桌宠。
- [ ] 卸载后安装目录、桌面/开始菜单快捷方式和 `%APPDATA%\DesktopPet` 数据目录都被清理干净。

## 常见问题

**安装器提示未知发布者怎么办？**
按上面的 SmartScreen 步骤：更多信息 → 仍要运行。

**点击没有声音？**
默认静音。右键取消“静音”，或打开“语录/音效设置…”取消静音。也可在设置里导入自己的 WAV/MP3。

**首次抠图卡在“正在下载模型”？**
首次需要联网下载约 4.6 MB 模型。等待提示消失；如果网络无法访问下载源，确认网络后重试。

**需要 Python 吗？**
不需要。运行所需文件都在安装目录的 `DesktopPet.exe` 和 `_internal` 文件夹里；安装器负责复制整个程序文件夹并创建快捷方式。请勿只移动 `DesktopPet.exe` 而丢弃 `_internal`。

**如何完全卸载？**
开始菜单 → **自定义桌宠** → **卸载自定义桌宠**，或在 Windows 设置的应用列表中卸载。卸载会删除本地配置、语录、音效、模型缓存和输出图片。

## 开发者构建（可选）

源码模式下运行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

构建（需要 PyInstaller 6 和 Inno Setup 6.x Unicode；安装器脚本必须保存为 UTF-8 with BOM）：

```powershell
# 在项目根目录
powershell -ExecutionPolicy Bypass -File .\build.ps1
# 只构建 exe、不编译安装器：
powershell -ExecutionPolicy Bypass -File .\build.ps1 -SkipInstaller
```

`build.ps1` 执行的 PyInstaller 参数包含 `--onedir --windowed --name DesktopPet --icon assets\app.ico --add-data "assets;assets"`，另外会打入 `config.json`、`quotes.json`、`prank_config.json` 默认值，附加 onnxruntime 运行时预加载 hook，并复制 pymatting/rembg 的包元数据；最后把 `README.md` 和 `assets\app.ico` 放入 `dist\DesktopPet\`，调用 `installer\DesktopPetSetup.iss` 递归打包整个文件夹。脚本会自动处理非 ASCII 用户名下的 Qt 插件路径问题、PyInstaller 分析阶段的 onnxruntime/PyQt5 加载顺序冲突，以及打包环境里 PyMatting 的 Numba 缓存和包元数据问题；直接复制 PyInstaller 命令可能因这些环境问题失败。安装器必须使用 Inno Setup 6.x Unicode 版本编译。构建产物位于 `dist\`：

- `dist\DesktopPet\DesktopPet.exe`（及其 `dist\DesktopPet\_internal\` 运行文件）
- `dist\DesktopPetSetup.exe`

`u2netp` 模型不会被打进构建产物，程序仍只会在首次换图时下载。
