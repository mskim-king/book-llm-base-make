"""04-4. 간단한 채팅 화면 — 표준 라이브러리 웹 서버 + HTML 한 장으로 J와 브라우저에서 대화합니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   (qwen3-1.7b-q8, 약 1.8GB)
실행: python 04_chat_ui.py  → 브라우저에서 http://127.0.0.1:8765
- 127.0.0.1(이 컴퓨터)에서만 열리므로 같은 와이파이의 다른 기기에서도 접속할 수 없습니다.
- 답은 토큰이 만들어지는 대로 조금씩 보냅니다(스트리밍).
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

from j_models import load

HOST, PORT = "127.0.0.1", 8765
MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3-1.7b-q8"
SYSTEM = ("너는 하린의 개인 비서 'J'다. 합니다체로 세 문장 이내로 답한다. 이모지는 쓰지 않는다. "
          "확인할 수 없는 사실은 지어내지 말고 \"확인할 수 없습니다\"라고 말한다.")
KEEP = 10            # 최근 메시지 몇 개만 모델에 보낼지(04-2)

llm = load(MODEL, n_ctx=4096)
lock = Lock()        # 모델 하나를 여러 요청이 동시에 쓰지 않도록

PAGE = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>J 채팅</title>
<style>
 body{margin:0;font-family:system-ui,sans-serif;background:#FFFBEB;color:#1F2937}
 header{padding:14px 18px;background:#0891B2;color:#fff;font-weight:700}
 header small{font-weight:400;opacity:.85;margin-left:8px}
 #log{max-width:720px;margin:0 auto;padding:16px;display:flex;flex-direction:column;gap:10px;min-height:60vh}
 .m{padding:10px 14px;border-radius:14px;max-width:80%;line-height:1.5;white-space:pre-wrap;border:2px solid #1F2937}
 .user{align-self:flex-end;background:#E0F2FE}
 .bot{align-self:flex-start;background:#fff}
 .meta{font-size:12px;color:#6B7280;align-self:flex-start;margin-top:-6px}
 form{position:sticky;bottom:0;display:flex;gap:8px;max-width:720px;margin:0 auto;padding:12px 16px;background:#FFFBEB}
 input{flex:1;padding:12px;border:2px solid #1F2937;border-radius:12px;font-size:16px}
 button{padding:0 18px;border:2px solid #1F2937;border-radius:12px;background:#FDE047;font-weight:700;font-size:16px}
</style>
<header>🤖 J <small>이 컴퓨터 안에서만 동작합니다</small></header>
<div id="log"></div>
<form id="f"><input id="q" placeholder="J에게 말 걸기…" autocomplete="off"><button>보내기</button></form>
<script>
const log=document.getElementById('log'), q=document.getElementById('q'); let history=[];
function add(cls,text){const d=document.createElement('div');d.className='m '+cls;d.textContent=text;log.appendChild(d);return d;}
document.getElementById('f').onsubmit=async e=>{
  e.preventDefault(); const text=q.value.trim(); if(!text) return; q.value='';
  add('user',text); history.push({role:'user',content:text});
  const bot=add('bot','…'); const t0=performance.now();
  const res=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages:history})});
  const reader=res.body.getReader(), dec=new TextDecoder(); let answer='';
  for(;;){const {done,value}=await reader.read(); if(done) break; answer+=dec.decode(value,{stream:true}); bot.textContent=answer;}
  history.push({role:'assistant',content:answer});
  const m=document.createElement('div');m.className='meta';m.textContent=((performance.now()-t0)/1000).toFixed(1)+'초';log.appendChild(m);
};
</script></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        recent = data["messages"][-KEEP:]
        messages = [{"role": "system", "content": SYSTEM}] + [
            {"role": m["role"], "content": m["content"] + (" /no_think" if m["role"] == "user" else "")} for m in recent]
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()                        # 길이를 미리 정하지 않고, 다 보내면 연결을 닫습니다
        with lock:
            in_think = False
            for chunk in llm.create_chat_completion(messages=messages, temperature=0.7, top_p=0.8, top_k=20,
                                                    max_tokens=300, stream=True):
                piece = chunk["choices"][0]["delta"].get("content") or ""
                if "<think>" in piece:
                    in_think = True
                if in_think:                      # 비어 있는 생각 블록은 화면에 보내지 않음
                    in_think = "</think>" not in piece
                    continue
                self.wfile.write(piece.lstrip("\n").encode("utf-8") if piece.startswith("\n\n") else piece.encode("utf-8"))
                self.wfile.flush()

    def log_message(self, *args):                 # 대화 내용이 터미널 기록에 남지 않도록 요청 로그를 끔
        pass


print(f"J 채팅 화면: http://{HOST}:{PORT}  (모델 {MODEL}, 끝내려면 Ctrl+C)")
ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
