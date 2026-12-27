# LocalDive

**Windows 上的本地优先、视觉驱动桌面助手。** 通过悬浮控制条输入指令，将当前桌面画面交给用户自选的视觉语言模型，一次规划一个动作，再由 Windows 键鼠接口执行。它不是全能智能体或安全沙箱，适合作为个人实验与学习项目。

> Windows-only experimental visual desktop assistant. Uses a user-supplied OpenAI-compatible vision endpoint; local by default. See the setup and privacy notes below. Model weights and dependencies are not bundled.

## 能做什么

- 文字输入指令、屏幕文字/位置标注、左键/双击/右键、滚动与有限按键、单行文字输入。
- 对本机模型服务进行截图问答与桌面操作；协议支持结构化 JSON Schema、JSON 对象和仅提示词模式的有限兼容回退。
- 人机共享模式：检测人工接管，旧规划失效，空闲后按设定延迟重新观察（默认约 0.6 秒）。独占模式遇人工操作暂停，由用户明确继续。
- 单击暂停、继续、结束；Esc 暂停，短间隔双击 Esc 结束当前会话。语音输入可选，支持本地离线识别并中断旧计划；也可用 Windows SAPI 朗读文字。
- 使用严格动作白名单、焦点/画面复核、重复操作保护、有限重观测和固定错误分类。不会把失败的旧动作直接重放。

## 安装

需要支持 Python、PySide6 和 pywin32 的 64 位 Windows 桌面会话（建议 Windows 11 与 Python 3.12；以所选 Qt 和 Python 软件包的系统要求为准），以及**另行准备**一个支持图像输入的 OpenAI 兼容服务。模型可以在本机部署；本仓库不下载或附带任何模型权重。

在仓库目录的 PowerShell 中执行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe localdive.py --check
```

依赖版本取自已工作的 Windows 源码基线。若安装时没有对应的 Python/Windows 轮子，请选用相应 Python 版本并按需调整依赖；这不是包含所有传递依赖的锁文件。

## 配置模型

先启动你自己的兼容 API 服务。默认只连接本机地址 `http://127.0.0.1:8080/v1`。服务需要实现：

1. `GET /models`：返回含模型 ID 的 `data` 数组。
2. `POST /chat/completions`：支持图像加文字消息、流式 SSE 回复；模型最后发出完整 JSON，流中有 `finish_reason: "stop"` 和 `[DONE]`。
3. 若服务拒绝 `response_format` 的结构化格式参数且尚未开始生成，程序会按 JSON Object、普通提示词顺序回退。其它接口错误会提示，不会盲目重发。不同模型和服务的兼容性、上下文和操作可靠性有差异。

环境变量仅对当前 PowerShell 及其启动的子进程生效：

```powershell
$env:LOCALDIVE_BASE_URL = "http://127.0.0.1:8080/v1"
$env:LOCALDIVE_MODEL = "your-vision-model"
# 如果本地服务器明确支持这个字段，可按其文档启用：
# $env:LOCALDIVE_REASONING_EFFORT = "none"
.\.venv\Scripts\python.exe localdive.py
```

留空 `LOCALDIVE_MODEL` 时，只有模型列表中恰好一个模型，程序才自动选择它；多个模型必须明确写 ID。接口如需密钥，使用 `LOCALDIVE_API_KEY` 环境变量，绝不要将真正密钥写进源码或提交仓库。程序不会使用系统代理环境变量，也不会自动跟随重定向。

配置完成后，亦可运行 `run.cmd`。请从已设置环境变量的 PowerShell 中启动，或在个人电脑上通过自己的环境配置设置它们。程序不会自动运行任意模型服务器、命令行或下载器。

### 远程服务（可选，不推荐用于敏感桌面）

默认拒绝非回环地址。若你清楚知道整张桌面截图和任务上下文会发往所选服务器、并信任其隐私策略，可在本次进程显式设置：

```powershell
$env:LOCALDIVE_ALLOW_REMOTE = "1"
$env:LOCALDIVE_BASE_URL = "https://your-provider.example/v1"
$env:LOCALDIVE_MODEL = "your-vision-model"
```

远程接口必须采用 HTTPS。此例仅表示配置格式，并非可用服务。避免将凭据嵌入 URL。按服务方文档准备密钥，勿把密钥或截图交给不可信的服务。

## 使用

1. 展开悬浮条详情，点击「检查模型」。状态在线后，在输入框直接输入明确的小任务。
2. 例如：「只在这个空白测试窗口里右键单击一次」「帮我指出某个控件的位置」；不要让程序无人看守地操作敏感应用。
3. 通过暂停、继续、结束按钮或 Esc 中断。出现焦点变化、动作失败或格式错误时，展开详情和「记录」看原因，再决定要不要继续。
4. 在共享模式中，人工接管会中断旧规划；如果你不希望自动恢复，请选独占模式，或明确暂停/结束。
5. 提示「连续重复操作」时，程序不会派发第三次完全相同的动作。它可重新读取画面一次、请求新策略；再重复则暂停。

### 可选离线语音

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-voice.txt
```

另行从 [sherpa-onnx 官方 SenseVoice 模型说明](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html) 和 [Silero VAD 说明](https://k2-fsa.github.io/sherpa/onnx/vad/silero-vad.html) 准备有权使用的兼容文件。将**一份**匹配的 SenseVoice ONNX 模型（文件名以 `model` 开头）、匹配的 `tokens.txt`、Silero VAD 权重（命名为 `silero.onnx`）放在仓库本地 `models/` 下，或通过 `LOCALDIVE_SPEECH_DIR` 指定独立目录。请遵守对应模型权重和词表许可；这些文件不属于本仓库许可证。

麦克风默认关闭，需要时用界面麦克风按钮或 Ctrl + Shift + 空格开启。语音识别在本机，识别成的文字可能作为任务指令被所选视觉模型接收。不装语音依赖也可以正常使用文字输入。

## 安全、数据与限制

- **桌面截图很敏感。** 每次规划会采集整个虚拟桌面（含多屏）并把 JPEG 图像和近期任务上下文发送给所选模型服务。程序不把这些截图写入文件，但所选服务可能保存数据。务必关闭敏感窗口、通知和账户页面，选择可信的模型服务。包含聊天文字、模型动作、坐标等的会话记录保留在应用内存中；本项目不提供遥测或自动上传功能。
- 模型的系统提示要求把屏幕文字视为数据，拒绝运行命令/脚本、处理密码或验证码、支付、发布、发送、删除、授权、安装、提交表单或覆盖存档；Windows 终端、安全窗口等也有基于窗口的防护。但这些规则不能完美识别所有敏感操作或提示注入，**不是强制访问控制边界**。请始终监督实际操作，不要在银行、密码管理、管理员界面或其它高风险应用中使用，也不要用管理员权限运行。
- 桌面控制基于 Windows 原生输入派发。权限等级、UIPI、UAC 安全桌面、全屏游戏、某些游戏保护机制、多显示器/DPI 和持续变化的 UI 都可能影响效果。遇到阻止请手动处理，不应绕过系统限制。
- 模型可能看错控件、给出无效 JSON 或重复无效方案。暂停和重试是保护机制，并不等同于任务失败原地重放；操作一旦发出，不能自动撤销。
- 当前界面及模型指令以中文为主。仅本地运行/测试流程，不包含云服务、模型权重、构建好的可执行文件或私有测试截图。

## 测试与版本来源

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

这些公开测试使用合成图像、API 模拟和离线配置，不访问在线模型，不发送真实键鼠输入；其中纯 Python 测试也可在 Linux 运行。Windows 源码基线曾在专门的无敏感测试窗口验证实际本地视觉模型规划、真正右键和回车，以及离屏测试共享模式、焦点保护和有限重试。本公开版进一步去除了设备专用的模型启动器、增加通用接口配置，**公开版并未重新完成 Windows GUI、每一种模型或语音硬件的完整实机实测**。请按上述步骤自行进行受控测试。

## 许可证

本仓库自身源码和文档按 MIT 许可发布，详见 [LICENSE](LICENSE)。第三方依赖与模型有各自的许可证；详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。未捆绑或重新许可任何第三方模型、软件二进制、商标、图标或字体文件。
