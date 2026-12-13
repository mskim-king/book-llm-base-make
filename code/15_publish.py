"""15-6. 예약 발행 — 가짜 블로그 서버(WordPress REST 모양)와 MCP 도구로 '승인 후 예약'만 하는 흐름을 시험합니다.
(표준 라이브러리 + mcp 패키지, 모델 없음 → CI 에서도 실행. 실제 블로그에는 아무것도 올리지 않습니다)

1부 직접 호출: 인증 실패 · 정상 예약 · 과거 날짜 · 중복 slug · 임시 저장 — 서버가 어떻게 답하는지
2부 MCP 도구: 승인 안 된 초안은 거절, 승인하면 예약, 같은 초안을 또 보내면 거절(기록), 도구 목록에 '지금 발행'이 없음
"""
import asyncio
import base64
import json
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

import j_blog as B
from j_blog_server import SECRET, USER, Blog, serve

HERE = Path(__file__).resolve().parent
blog = Blog()
srv, URL = serve(blog)
GOOD = "Basic " + base64.b64encode(f"{USER}:{SECRET}".encode()).decode()


def post(body, auth=GOOD):
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": auth, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


print(f"===== 1부: 서버에 직접 요청 ({URL.rsplit(':', 1)[0]}:…/wp-json/wp/v2/posts) =====")
base = {"title": "관리비 고지서도 세 줄만 보면 돼요", "content": "본문…", "slug": "bill-3lines", "tags": ["살림", "공과금"]}
for label, body, auth in [
    ("앱 비밀번호가 틀림", {**base, "status": "future", "date": "2026-12-15T10:00"}, "Basic " + base64.b64encode(b"haerin:wrong").decode()),
    ("미래 날짜로 예약", {**base, "status": "future", "date": "2026-12-15T10:00"}, GOOD),
    ("같은 slug 다시 보냄", {**base, "status": "future", "date": "2026-12-16T10:00"}, GOOD),
    ("과거 날짜로 예약", {**base, "slug": "bill-past", "status": "future", "date": "2026-12-01T10:00"}, GOOD),
    ("날짜 없이 future", {**base, "slug": "bill-nodate", "status": "future"}, GOOD),
    ("임시 저장(draft)", {**base, "slug": "bill-draft", "status": "draft"}, GOOD),
]:
    code, out = post(body, auth)
    print(f"  {label:<18} → {code} " + (f"글 {out['id']} · 상태 {out['status']} · 날짜 {out['date']}" if code == 201 else f"{out['code']}: {out['message']}"))
print(f"  서버에 남은 글: {[(p['slug'], p['status']) for p in blog.posts]}")


async def part2():
    tmp = Path(tempfile.mkdtemp())
    drafts_file, ledger_file = tmp / "drafts.json", tmp / "ledger.json"
    posts = B.load_posts()
    drafts = [{"id": i + 1, "title": p["title"], "content": p["body"], "slug": f"p{i + 1}", "tags": p["tags"], "approved": False}
              for i, p in enumerate(posts[:3])]
    drafts_file.write_text(json.dumps(drafts, ensure_ascii=False), encoding="utf-8")
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "j_blog_mcp_server.py")],
                                   env={"J_BLOG_URL": URL, "J_BLOG_DRAFTS": str(drafts_file), "J_BLOG_LEDGER": str(ledger_file)})
    print("\n===== 2부: MCP 도구 (j-blog) =====")
    text = lambda r: " ".join(c.text for c in r.content if getattr(c, "type", "") == "text")
    async with Client(params) as c:
        names = [t.name for t in (await c.list_tools()).tools]
        print(f"  도구 {len(names)}개: {names}  ← '지금 발행'·'승인' 도구는 없음")
        r = await c.call_tool("schedule_post", {"draft_id": 1, "when": "2026-12-18T10:00"})
        print(f"  승인 전 예약 → is_error={r.is_error} · {text(r)}")
        d = json.loads(drafts_file.read_text(encoding="utf-8"))
        d[0]["approved"] = True                                       # 사람이 하는 일: 검토 후 승인
        drafts_file.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        print("  (사람이 초안 1 을 검토하고 approved=true 로 바꿈)")
        r = await c.call_tool("schedule_post", {"draft_id": 1, "when": "2026-12-18T10:00"})
        print(f"  승인 후 예약 → is_error={r.is_error} · {text(r)}")
        r = await c.call_tool("schedule_post", {"draft_id": 1, "when": "2026-12-22T10:00"})
        print(f"  같은 초안 또 예약 → is_error={r.is_error} · {text(r)}")
        r = await c.call_tool("schedule_post", {"draft_id": 9, "when": "2026-12-22T10:00"})
        print(f"  없는 초안 → is_error={r.is_error} · {text(r)}")
        d[1]["approved"] = True
        drafts_file.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        r = await c.call_tool("schedule_post", {"draft_id": 2, "when": "2026-12-01T10:00"})
        print(f"  승인했지만 과거 날짜 → is_error={r.is_error} · {text(r)}")
        r = await c.call_tool("list_drafts", {})
        print("  list_drafts →", json.dumps(r.structured_content["result"], ensure_ascii=False))
    print(f"\n서버 기록(상태·slug·날짜): {blog.log}")
    assert all(s != "publish" for s, _, _ in blog.log), "지금 발행(publish)이 한 번도 없어야 합니다"
    print("확인: status=publish(즉시 발행)는 한 번도 없었습니다.")


asyncio.run(part2())
