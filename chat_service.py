

import os
from collections import defaultdict
from threading import Lock

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from pydantic import BaseModel


model = ChatOllama(
    model=os.environ.get("CHAT_MODEL", "qwen3.5:4b"),
    base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
    temperature=0.7,
    reasoning=False,   # 关闭思考模式，开思考模式我4G显存跑太慢
    keep_alive="10m",  # 模型加载后常驻显存 10 分钟，避免频繁卸载、下一条消息卡 30~60 秒
    timeout=300,
)

SYSTEM = SystemMessage(content="你是一个耐心的中文AI助手，回答简洁、准确、友好。")

# 每个用户一份独立的消息列表（历史对话）
histories: dict[str, list] = defaultdict(list)
locks: dict[str, Lock] = defaultdict(Lock)
_guard = Lock()

MAX_MESSAGES = 41  # system 1 条 + 最多 20 轮问答，防止上下文无限膨胀


def _trim(hist: list) -> None:
    if len(hist) > MAX_MESSAGES:
        del hist[1:MAX_MESSAGES - 1]


app = FastAPI(title="带记忆的聊天助手服务", version="1.0.0")


class ChatIn(BaseModel):
    user_id: str
    message: str


class ChatOut(BaseModel):
    user_id: str
    reply: str
    rounds: int


@app.post("/chat", response_model=ChatOut)
def chat(body: ChatIn) -> ChatOut:
    with _guard:
        hist = histories[body.user_id]
        lock = locks[body.user_id]
    with lock:
        if not any(isinstance(m, SystemMessage) for m in hist):
            hist.append(SYSTEM)
        hist.append(HumanMessage(content=body.message))
        _trim(hist)
        res = model.invoke(hist)
        reply = res.content
        hist.append(AIMessage(content=reply))
        rounds = sum(1 for m in hist if isinstance(m, HumanMessage))
        return ChatOut(user_id=body.user_id, reply=reply, rounds=rounds)


@app.get("/history/{user_id}")
def history(user_id: str):
    hist = histories.get(user_id, [])
    return {
        "user_id": user_id,
        "messages": [
            {"role": type(m).__name__.replace("Message", ""), "content": m.content}
            for m in hist
        ],
    }


@app.post("/history/{user_id}/clear")
def clear(user_id: str):
    with _guard:
        histories.pop(user_id, None)
        locks.pop(user_id, None)
    return {"ok": True, "user_id": user_id}



# 聊天网页：浏览器打开 http://localhost:8000 直接聊天
HTML_PAGE = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>聊天助手</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  body { font-family:"Microsoft YaHei",sans-serif; background:#f2f4f8;
         height:100vh; display:flex; justify-content:center; align-items:center; }
  .card { width:520px; height:86vh; background:#fff; border-radius:14px;
          box-shadow:0 6px 24px rgba(0,0,0,.12); display:flex; flex-direction:column; overflow:hidden; }
  header { background:#2f6fe4; color:#fff; padding:14px 18px; }
  header h1 { font-size:17px; font-weight:600; }
  header p  { font-size:12px; opacity:.85; margin-top:2px; }
  #log { flex:1; overflow-y:auto; padding:16px; background:#f7f9fc; }
  .row { display:flex; margin:8px 0; }
  .me { justify-content:flex-end; }
  .bubble { max-width:78%; padding:10px 12px; border-radius:12px;
            font-size:14px; line-height:1.6; white-space:pre-wrap; word-break:break-word; }
  .me .bubble { background:#2f6fe4; color:#fff; border-top-right-radius:2px; }
  .ai .bubble { background:#fff; color:#222; border:1px solid #e3e8f0; border-top-left-radius:2px; }
  .who { font-size:11px; color:#8a94a6; margin-bottom:3px; }
  .me .who { text-align:right; }
  footer { border-top:1px solid #e3e8f0; padding:10px; display:flex; gap:8px; background:#fff; }
  #uid { width:90px; border:1px solid #d6dce5; border-radius:8px; padding:9px 10px; font-size:14px; }
  #msg { flex:1; border:1px solid #d6dce5; border-radius:8px; padding:9px 12px; font-size:14px; outline:none; }
  #msg:focus { border-color:#2f6fe4; }
  #send { background:#2f6fe4; color:#fff; border:none; border-radius:8px;
          padding:9px 18px; font-size:14px; cursor:pointer; }
  #send:disabled { opacity:.5; cursor:wait; }
</style>
</head>
<body>
<div class="card">
  <header>
    <h1>聊天助手 <span style="font-size:12px;font-weight:400">qwen3.5:4b</span></h1>
    <p>带记忆 · 多用户 · LangChain + FastAPI + Ollama</p>
  </header>
  <div id="log"></div>
  <footer>
    <input id="uid" value="张三" title="用户ID：不同ID各自有独立记忆">
    <input id="msg" placeholder="输入消息，回车发送…">
    <button id="send" onclick="send()">发送</button>
  </footer>
</div>
<script>
const log = document.getElementById('log');
const msg = document.getElementById('msg');
const uid = document.getElementById('uid');
const btn = document.getElementById('send');

function add(who, text, cls) {
  const row = document.createElement('div');
  row.className = 'row ' + cls;
  const b = document.createElement('div');
  b.innerHTML = '<div class="who">' + who + '</div>';
  const t = document.createElement('div');
  t.className = 'bubble';
  t.textContent = text;
  b.appendChild(t);
  row.appendChild(b);
  log.appendChild(row);
  log.scrollTop = log.scrollHeight;
  return row;                    // 返回这一行，回复回来时要更新它
}

let busy = false;
let slowTimer = null;

async function send() {
  const text = msg.value.trim();
  if (!text || busy) return;      // 上一条还没回，不再叠加新请求
  busy = true;
  btn.disabled = true;
  add(uid.value, text, 'me');
  msg.value = '';
  const wait = add('助手', '思考中…', 'ai');
  const bubble = wait.querySelector('.bubble');
  // 超过 10 秒没回，提示是模型在加载，而不是页面坏了
  const slowTimer = setTimeout(() => {
    bubble.textContent = '模型加载中（约 30~60 秒），请稍候…';
  }, 10000);
  try {
    const r = await fetch('/chat', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({user_id: uid.value, message: text})
    });
    const d = await r.json();
    clearTimeout(slowTimer);
    bubble.textContent = d.reply;
  } catch (e) {
    clearTimeout(slowTimer);
    bubble.textContent = '出错了：' + e + '（检查 Ollama 是否在跑）';
  } finally {
    busy = false;
    btn.disabled = false;
    msg.focus();
    log.scrollTop = log.scrollHeight;
  }
}
msg.addEventListener('keydown', e => { if (e.key === 'Enter') send(); });

// 切换用户ID或打开页面时，自动加载该用户的历史对话
async function loadHistory() {
  const u = uid.value.trim();
  try {
    const r = await fetch('/history/' + encodeURIComponent(u));
    const d = await r.json();
    log.innerHTML = '';
    for (const m of d.messages) {
      if (m.role === 'System') continue;
      add(m.role === 'Human' ? u : '助手', m.content,
          m.role === 'Human' ? 'me' : 'ai');
    }
  } catch (e) {}
}
uid.addEventListener('change', loadHistory);
loadHistory();
</script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def index():
    """聊天网页：浏览器打开根地址直接用。"""
    return HTML_PAGE


@app.get("/health")
def health():
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
