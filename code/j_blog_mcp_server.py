"""15-6. 블로그 발행 MCP 서버 — '예약'만 할 수 있고 '지금 발행' 도구는 일부러 만들지 않았습니다.

도구
  list_drafts()                       승인 대기 중인 초안 목록
  schedule_post(draft_id, when)       승인된 초안만 예약(status=future). 승인 안 된 초안은 거절
환경 변수: J_BLOG_URL(가짜 서버 주소), J_BLOG_DRAFTS(초안 JSON 파일), J_BLOG_LEDGER(보낸 기록 JSON 파일)
승인은 사람이 하는 일이라 MCP 도구로 열어 두지 않습니다(초안 파일의 approved 값은 사람이 바꿉니다).
"""
import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

URL = os.environ["J_BLOG_URL"]
DRAFTS = Path(os.environ["J_BLOG_DRAFTS"])
LEDGER = Path(os.environ["J_BLOG_LEDGER"])
AUTH = "Basic " + base64.b64encode(b"haerin:xxxx-demo-app-password").decode()   # 가상의 값. 실제로는 환경 변수·비밀 저장소에서
app = MCPServer("j-blog")


def _read(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


@app.tool()
def list_drafts() -> list[dict]:
    """발행 대기 중인 초안 목록(번호, 제목, 승인 여부)."""
    return [{"id": d["id"], "title": d["title"], "approved": d["approved"], "scheduled": str(d["id"]) in _read(LEDGER, {})}
            for d in _read(DRAFTS, [])]


@app.tool()
def schedule_post(draft_id: int, when: str) -> str:
    """승인된 초안을 when(YYYY-MM-DDTHH:MM) 시각에 예약합니다. 승인 안 된 초안·이미 예약한 초안은 거절합니다."""
    drafts = {d["id"]: d for d in _read(DRAFTS, [])}
    ledger = _read(LEDGER, {})
    d = drafts.get(draft_id)
    if d is None:
        raise ToolError(f"초안 #{draft_id} 이 없습니다")
    if not d["approved"]:
        raise ToolError(f"초안 #{draft_id} 은 아직 사람이 승인하지 않았습니다. 예약하지 않았습니다")
    if str(draft_id) in ledger:
        raise ToolError(f"초안 #{draft_id} 은 이미 예약했습니다(글 번호 {ledger[str(draft_id)]}). 다시 보내지 않았습니다")
    body = json.dumps({"title": d["title"], "content": d["content"], "slug": d["slug"], "status": "future",
                       "date": when, "tags": d["tags"]}).encode()
    req = urllib.request.Request(URL, data=body, method="POST",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            post = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise ToolError(f"블로그가 거절했습니다({e.code}): {json.loads(e.read())['message']}")
    ledger[str(draft_id)] = post["id"]
    LEDGER.write_text(json.dumps(ledger), encoding="utf-8")
    return f"예약 완료: 글 번호 {post['id']} · {post['date']} · 상태 {post['status']}"


if __name__ == "__main__":
    app.run()
