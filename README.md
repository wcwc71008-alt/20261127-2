# LangChain 作业：带记忆的聊天助手（网页版 + 桌面 App 版）

基于 **FastAPI + LangChain + Ollama（qwen3.5:4b）** 的多用户带记忆聊天助手，
并已打包成**免安装桌面 App**（PyInstaller + pywebview，内置 Ollama 引擎和模型，对方电脑什么都不用装）。

## 功能

- 多用户独立记忆：不同 `user_id` 各自保存对话上下文（保留最近 20 轮，自动裁剪）
- 聊天网页：浏览器打开 `http://localhost:8000` 直接聊（气泡界面、回车发送、自动加载历史）
- 桌面 App：双击 `聊天助手.exe` 打开原生窗口，首次启动自动拉起内置 Ollama，关窗自动退出、不留后台
- 兼容性：若电脑上已装 Ollama 且带同款模型则直接复用；没有则使用包内自带引擎

## 文件说明

| 文件 | 作用 |
|---|---|
| `chat_service.py` | 聊天服务本体（FastAPI 路由 + LangChain 记忆 + 内嵌聊天网页） |
| `desktop_app.py` | 桌面版启动器（管理内置 Ollama、启动服务、打开原生窗口） |
| `make_icon.py` | 生成 App 图标（Pillow） |
| `zip_package.py` | 打包压缩脚本 |
| `使用说明.txt` | 发给使用者看的说明（随成品文件夹分发） |

## 运行方式（网页版）

```bash
# 依赖：fastapi uvicorn langchain-core langchain-ollama；本机需先装好 Ollama 并拉取 qwen3.5:4b
python chat_service.py
# 浏览器打开 http://localhost:8000
```

## 构建桌面 App（免安装版）

```bash
pyinstaller --noconfirm --clean --windowed --onedir --name 聊天助手 --icon app.ico \
  --collect-all uvicorn --collect-all langchain_ollama --collect-all langchain_core \
  --collect-all ollama --collect-all webview desktop_app.py
```

构建后把 `ollama.exe`、Ollama 运行库和 `models/`（qwen3.5:4b）装配进成品文件夹即可分发。

> 成品文件夹约 3.4GB（模型 3.1GB 单文件超 GitHub 100MB 限制），因此**未上传**，仅本地保留；
> 本仓库包含构建它的全部源码。
