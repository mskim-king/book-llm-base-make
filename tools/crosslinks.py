#!/usr/bin/env python3
"""시리즈 교차 링크(📚 시리즈 함께 보기)를 crosslinks.yaml 에서 자동으로 만들고 점검합니다.

사용법:  python tools/crosslinks.py          # 위키독스 목차를 받아 상자 갱신 + 점검
         python tools/crosslinks.py --check  # 페이지는 바꾸지 않고 점검만
generate.py 가 마지막에 자동으로 호출합니다.

- 링크 대상은 위키독스 페이지 번호(id)로 적습니다. 제목·장 번호는 위키독스 목차에서 그때그때 가져옵니다.
- 대상 페이지가 사라졌거나 공개 목록에 없으면 → 같은 장의 첫 페이지 → 책 첫 페이지 순으로 자동 대체하고 알려 줍니다.
- 네트워크가 안 되면 tools/wikidocs_toc_cache.json(마지막으로 받은 목차)을 씁니다.
- 상자는 <!-- crosslinks:start --> ~ <!-- crosslinks:end --> 사이만 다시 씁니다. 손으로 고치지 마세요.
"""
from __future__ import annotations
import json, re, sys, urllib.request
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "crosslinks.yaml"
CACHE = ROOT / "tools" / "wikidocs_toc_cache.json"
W = "https://wikidocs.net/"
BOOKS = {  # key: (위키독스 책 번호, 책 이름)
    "ai": (22293, "AI 300% 활용법"),
    "pseudonym": (22299, "가명정보 A to Z"),
    "quant": (22336, "파이썬으로 시작하는 실전 퀀트 투자"),
    "ontology": (22298, "LLM × 온톨로지 무엇을 해야할까?"),
}
START, END = "<!-- crosslinks:start -->", "<!-- crosslinks:end -->"
ANCHORS = ("## 실무 체크포인트", "## 근거·출처", "## 관련 페이지")


def fetch_tocs() -> tuple[dict, bool]:
    tocs, online = {}, True
    for key, (bid, _) in BOOKS.items():
        try:
            with urllib.request.urlopen(f"{W}napi/books/{bid}/toc/", timeout=15) as r:
                data = json.load(r)
            flat = []
            def walk(nodes):
                for n in nodes:
                    flat.append({"id": n["id"], "subject": n["subject"]})
                    walk(n.get("children", []))
            walk(data.get("pages", []))
            tocs[key] = flat
        except Exception:
            online = False
    if online:
        CACHE.write_text(json.dumps(tocs, ensure_ascii=False, indent=1), encoding="utf-8")
        return tocs, True
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8")), False
    return {}, False


def resolve(t: dict, tocs: dict) -> tuple[str, str, str | None]:
    """대상 → (링크 글자, URL, 대체 사유 또는 None)"""
    key = t["book"]; bid, bname = BOOKS[key]
    toc = tocs.get(key, [])
    if t.get("id") is None or t.get("id") == bid:
        return f"{bname} (책)", f"{W}book/{bid}", None
    hit = next((p for p in toc if p["id"] == t["id"]), None)
    if hit:
        return hit["subject"], f"{W}{hit['id']}", None
    ch = str(t.get("chapter", ""))
    chap = next((p for p in toc if ch and re.match(rf"^{re.escape(ch)}\.\s", p["subject"])), None)
    if chap:
        return chap["subject"], f"{W}{chap['id']}", f"{t['id']} 없음 → {ch}장 첫 페이지"
    return f"{bname} (책)", f"{W}book/{bid}", f"{t['id']} 없음 → 책 첫 페이지"


def render(block: dict, tocs: dict, warns: list, page: str) -> str:
    rows = []
    if block.get("type") == "table":
        head = block["columns"]
        rows.append("| " + " | ".join(head) + " |")
        rows.append("|" + "---|" * len(head))
        for r in block["rows"]:
            links = []
            for t in r["to"]:
                text, url, why = resolve(t, tocs)
                if why: warns.append(f"{page}: {why}")
                links.append(f"[{text}]({url})")
            rows.append(f"| {r['need']} | 『{BOOKS[r['to'][0]['book']][1]}』 | {', '.join(links)} |")
        body = "\n".join(rows)
    else:
        for t in block["to"]:
            text, url, why = resolve(t, tocs)
            if why: warns.append(f"{page}: {why}")
            rows.append(f"- 『{BOOKS[t['book']][1]}』 [{text}]({url}) — {t.get('why', '')}".rstrip(" —"))
        body = f'[[TIP("{block.get("title", "📚 시리즈 함께 보기")}")]]\n\n' + "\n".join(rows) + "\n\n[[/TIP]]"
    return f"{START}\n{body}\n{END}"


def check_links(tocs: dict, warns: list) -> None:
    """페이지 본문의 wikidocs.net/<번호> 링크가 공개 목록에 있는지 점검 (crosslinks 블록 밖 포함)."""
    ids = {p["id"] for toc in tocs.values() for p in toc} | {b for b, _ in BOOKS.values()}
    for p in sorted((ROOT / "pages").glob("*.md")):
        for m in re.finditer(r"wikidocs\.net/(?:book/)?(\d+)\)", p.read_text(encoding="utf-8")):
            if int(m.group(1)) not in ids:
                warns.append(f"{p.name}: 공개 목록에 없는 링크 {m.group(1)} (직접 확인 필요)")


def main() -> None:
    check_only = "--check" in sys.argv
    if not CONF.exists():
        return
    conf = yaml.safe_load(CONF.read_text(encoding="utf-8")) or {}
    tocs, online = fetch_tocs()
    if not tocs:
        print("[교차 링크] 위키독스 목차를 받지 못했고 캐시도 없어 건너뜁니다.")
        return
    warns, changed = [], 0
    for page, blocks in (conf.get("pages") or {}).items():
        path = ROOT / "pages" / f"{page}.md"
        if not path.exists():
            warns.append(f"{page}: 페이지 파일 없음"); continue
        s = path.read_text(encoding="utf-8")
        new_block = "\n\n".join(render(b, tocs, warns, page) for b in blocks)
        if START in s:
            # 첫 시작 표시 ~ 마지막 끝 표시 사이를 새 블록으로 교체
            new = s[: s.index(START)] + new_block + s[s.rindex(END) + len(END):]
        else:
            anchor = next((a for a in ANCHORS if a in s), None)
            if not anchor:
                warns.append(f"{page}: 넣을 위치(실무 체크포인트 등) 없음"); continue
            new = s.replace(anchor, new_block + "\n\n" + anchor, 1)
        if new != s:
            changed += 1
            if not check_only:
                path.write_text(new, encoding="utf-8")
    check_links(tocs, warns)
    src = "위키독스 목차" if online else "캐시된 목차(오프라인)"
    verb = "바뀔" if check_only else "갱신한"
    print(f"[교차 링크] {src} 기준, {verb} 페이지 {changed}개, 경고 {len(warns)}개")
    for w in warns:
        print("  ⚠", w)


if __name__ == "__main__":
    main()
