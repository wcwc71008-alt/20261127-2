"""聊天助手 · 桌面版启动器

双击 聊天助手.exe 后自动完成：
1. 检查/启动包内自带的 Ollama（模型也在包内，对方电脑无需安装任何东西）
2. 在后台启动 FastAPI 聊天服务（只监听本机 127.0.0.1）
3. 打开原生桌面窗口聊天；关闭窗口即退出，并停掉自己拉起的 Ollama

打包：PyInstaller --windowed --onedir
"""
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request

APP_DIR = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(APP_DIR, "app.log")
MODEL_NAME = "qwen3.5:4b"


def log(msg: str) -> None:
    line = time.strftime("[%Y-%m-%d %H:%M:%S] ") + str(msg)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def show_error(msg: str) -> None:
    log("错误: " + msg)
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "聊天助手 - 启动失败", 0x10)
    except Exception:
        pass


def http_ok(url: str, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def http_json(url: str, timeout: float = 2.0):
    import json
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))
    except Exception:
        return None


def find_free_port(start: int = 8000, end: int = 8060) -> int:
    for p in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise RuntimeError("找不到空闲端口")


def ollama_has_model(host: str) -> bool:
    data = http_json(f"http://{host}/api/tags")
    if not data:
        return False
    for m in data.get("models", []):
        if m.get("name", "").startswith(MODEL_NAME.split(":")[0]):
            return True
    return False


def start_ollama():
    """返回 (Ollama 主机地址, 需要本程序负责关闭的进程或 None)"""
    # 1) 系统里已有 Ollama 且带模型：直接复用
    if http_ok("http://127.0.0.1:11434/api/version", timeout=0.5):
        if ollama_has_model("127.0.0.1:11434"):
            log("复用已运行的 Ollama（11434）")
            return "127.0.0.1:11434", None
        log("11434 上已有 Ollama 但缺少模型，改用包内自带的 Ollama")

    # 2) 用包里自带的 Ollama
    exe = os.path.join(APP_DIR, "ollama", "ollama.exe")
    if not os.path.exists(exe):
        raise RuntimeError("程序包不完整：找不到 ollama\\ollama.exe\n请重新解压完整的安装包。")
    models_dir = os.path.join(APP_DIR, "models")
    if not os.path.isdir(models_dir):
        raise RuntimeError("程序包不完整：找不到 models 文件夹（模型文件）。\n请重新解压完整的安装包。")

    # 选端口：11434 被占了就换 11435
    port = 11434
    for p in (11434, 11435, 11436):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                port = p
                break
            except OSError:
                continue

    env = os.environ.copy()
    env["OLLAMA_MODELS"] = models_dir
    env["OLLAMA_HOST"] = f"127.0.0.1:{port}"
    env["OLLAMA_KEEP_ALIVE"] = "30m"
    env["OLLAMA_NOPRUNE"] = "1"
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    log(f"启动包内 Ollama，端口 {port}，模型目录 {models_dir}")
    proc = subprocess.Popen(
        [exe, "serve"], cwd=os.path.dirname(exe), env=env,
        creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    host = f"127.0.0.1:{port}"
    for _ in range(240):  # 最多等 120 秒
        if proc.poll() is not None:
            raise RuntimeError(f"Ollama 启动失败（退出码 {proc.returncode}）。\n可能是杀毒软件拦截了 ollama.exe，请把整个文件夹加入白名单后重试。")
        if http_ok(f"http://{host}/api/version", timeout=0.5):
            log("Ollama 已就绪")
            return host, proc
        time.sleep(0.5)
    proc.terminate()
    raise RuntimeError("Ollama 启动超时（120 秒）。\n请检查是否有杀毒软件拦截。")


def main() -> None:
    log("=" * 40)
    log(f"应用启动，目录 {APP_DIR}")

    # 已有本程序实例在跑：直接再开一个窗口连过去
    for p in range(8000, 8060):
        if http_ok(f"http://127.0.0.1:{p}/health", timeout=0.2):
            log(f"检测到已有实例（{p}），直接打开窗口")
            open_window(p, None)
            return

    ollama_proc = None
    try:
        host, ollama_proc = start_ollama()
        os.environ["OLLAMA_BASE_URL"] = f"http://{host}"
        os.environ.setdefault("CHAT_MODEL", MODEL_NAME)

        port = find_free_port()
        import uvicorn
        import chat_service

        server = uvicorn.Server(uvicorn.Config(
            chat_service.app, host="127.0.0.1", port=port, log_level="warning",
        ))
        threading.Thread(target=server.run, daemon=True).start()
        if not any(http_ok(f"http://127.0.0.1:{port}/health", timeout=0.3) or time.sleep(0.1)
                   for _ in range(100)):
            raise RuntimeError("聊天服务启动失败。")

        log(f"聊天服务已就绪：http://127.0.0.1:{port}")
        open_window(port, ollama_proc)
    except Exception as e:
        show_error(str(e) or traceback.format_exc())
    finally:
        if ollama_proc is not None and ollama_proc.poll() is None:
            log("退出：关闭包内 Ollama")
            ollama_proc.terminate()
            try:
                ollama_proc.wait(timeout=10)
            except Exception:
                ollama_proc.kill()
        log("应用退出")


def open_window(port: int, ollama_proc) -> None:
    import webview

    webview.create_window(
        "聊天助手 · 带记忆的 AI 对话",
        f"http://127.0.0.1:{port}/",
        width=600, height=840, min_size=(440, 620),
        text_select=True,
    )
    webview.start()  # 阻塞，直到窗口全部关闭


if __name__ == "__main__":
    try:
        main()
    except Exception:
        show_error(traceback.format_exc())
