"""16-5. 블로그 운영 비서 완성 — 15장의 조각을 '글 한 편이 지나가는 길' 하나로 조립합니다.
(표준 라이브러리 + mcp 패키지, 모델 없음 → CI 에서도 실행. 실제 블로그에는 아무것도 올리지 않습니다)

글 한 편: 초안(J가 쓴 것, 15-3 실행 결과 그대로) → 검토(15-5) → 막히면 사람이 고침 → 다시 검토 → 사람 승인 → 예약(15-6, MCP) → 기록
  · 단계마다 누가 했는지·결과를 기록(JSON)에 남기고, 막히면 거기서 멈춥니다.
  · 같은 길을 다시 돌려도 이미 예약한 글은 다시 보내지 않습니다.
초안 파일 3개는 sample_docs/blog/drafts/ 에 있습니다: v1(J의 초안), v2(사람이 고침), v3(숫자 하나를 다시 고침).
"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

import j_blog_review as R
from j_blog_server import Blog, serve

HERE = Path(__file__).resolve().parent
DRAFT_DIR = HERE / "sample_docs" / "blog" / "drafts"
TITLE = "관리비 고지서도 세 줄만 보면 돼요"
FACTS = "12월 관리비 184,000원 25일까지 납부. 11월 관리비 171,000원. 항목: 공용 전기·수도, 청소비, 장기수선충당금."
WHEN = "2026-12-18T10:00"

blog = Blog()
srv, URL = serve(blog)
tmp = Path(tempfile.mkdtemp())
DRAFTS, LEDGER, RUNLOG = tmp / "drafts.json", tmp / "ledger.json", tmp / "run.json"


def log(stage, who, result, note=""):
    rows = json.loads(RUNLOG.read_text(encoding="utf-8")) if RUNLOG.exists() else []
    rows.append({"단계": stage, "누가": who, "결과": result, "메모": note})
    RUNLOG.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    print(f"  [{stage}] {who} · {result}" + (f" — {note}" if note else ""))


def read(name):
    return (DRAFT_DIR / f"{name}.md").read_text(encoding="utf-8").strip()


def write_drafts(text, approved):
    DRAFTS.write_text(json.dumps([{"id": 1, "title": TITLE, "content": text, "slug": "bill-3lines",
                                   "tags": ["살림", "공과금"], "approved": approved}], ensure_ascii=False), encoding="utf-8")


async def schedule(c):
    r = await c.call_tool("schedule_post", {"draft_id": 1, "when": WHEN})
    return r.is_error, " ".join(x.text for x in r.content if getattr(x, "type", "") == "text")


async def main():
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "j_blog_mcp_server.py")],
                                   env={"J_BLOG_URL": URL, "J_BLOG_DRAFTS": str(DRAFTS), "J_BLOG_LEDGER": str(LEDGER)})
    print("===== 1회차: 글 한 편이 지나가는 길 =====")
    log("① 글감", "하린", "고름", "15-2 기획 중 '관리비 고지서도 세 줄만'")
    text = read("bill_v1_J")
    log("② 초안", "J", "작성", f"15-3 의 4B·안내+예시 글 그대로({len(text)}자)")
    final = None
    for name, who in [("bill_v1_J", "J"), ("bill_v2_human", "하린"), ("bill_v3_human", "하린")]:
        text = read(name)
        flags = R.review(TITLE, text, FACTS)
        if flags:
            log("③ 검토", "코드", f"막힘 {len(flags)}건 ({name})", " / ".join(flags))
            log("④ 고침", "하린", "다시 씀", "걸린 곳을 보고 직접 고침")
        else:
            log("③ 검토", "코드", f"걸린 것 없음 ({name})", "안전하다는 뜻은 아님")
            final = text
            break
    assert final, "고친 글도 통과하지 못했습니다"

    # 승인하기 전에 예약을 시도하면?
    write_drafts(final, approved=False)
    async with Client(params) as c:
        names = [t.name for t in (await c.list_tools()).tools]
        err, msg = await schedule(c)
        log("⑤ 승인 전 예약 시도", "J", "거절" if err else "예약됨", msg)
        assert err
        write_drafts(final, approved=True)                                    # 사람이 하는 일
        log("⑤ 승인", "하린", "승인", "글과 요약·태그를 나란히 보고 approved=true")
        err, msg = await schedule(c)
        log("⑥ 예약", "J(MCP)", "실패" if err else "예약됨", msg)
        assert not err
        log("⑦ 보고 대기", "코드", "기록", "발행 7일 뒤 15-7 방식으로 같은 기간 조회를 비교")

    print("\n===== 2회차: 같은 길을 다시 돌리면 =====")
    async with Client(params) as c:
        err, msg = await schedule(c)
        log("⑥ 예약(다시)", "J(MCP)", "거절" if err else "예약됨", msg)
        assert err
    print(f"\n도구 {len(names)}개: {names}")
    print(f"서버 기록(상태·slug·날짜): {blog.log}")
    assert [s for s, _, _ in blog.log] == ["future"], "서버에는 예약 한 건만 있어야 합니다"
    print("확인: 서버에 간 요청은 예약(future) 1건, 즉시 발행(publish) 0건, 중복 0건")
    rows = json.loads(RUNLOG.read_text(encoding="utf-8"))
    by = {}
    for r in rows:
        by[r["누가"]] = by.get(r["누가"], 0) + 1
    print(f"단계 기록 {len(rows)}줄 · 누가: {by}")


asyncio.run(main())
