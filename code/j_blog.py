"""15장 블로그 비서가 함께 쓰는 도우미 (표준 라이브러리만 사용, 모델 부분은 필요할 때만 불러옴)

자료는 모두 code/sample_docs/blog/ 의 가상의 자료입니다.
  posts/*.md     하린이 예전에 쓴 글 5편 (머리말: title, date, tags)
  feed.xml       가상의 RSS 피드
  ideas.md       글감 메모
  keywords.txt   내 블로그 주제 키워드
  banned_words.txt 발행 전 금칙어·주의 표현
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLOG = HERE / "sample_docs" / "blog"
OUT = HERE / "out" / "blog"
OUT.mkdir(parents=True, exist_ok=True)


def parse_post(text: str) -> dict:
    """--- 머리말 --- 이 붙은 마크다운을 {title, date, tags, body} 로 나눕니다."""
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    meta, body = (m.group(1), m.group(2)) if m else ("", text)
    out = {"body": body.strip()}
    for line in meta.splitlines():
        k, _, v = line.partition(":")
        v = v.strip()
        out[k.strip()] = [t.strip() for t in v.strip("[]").split(",")] if v.startswith("[") else v
    return out


def load_posts() -> list[dict]:
    return [dict(parse_post(p.read_text(encoding="utf-8")), file=p.name) for p in sorted((BLOG / "posts").glob("*.md"))]


def load_feed() -> list[dict]:
    root = ET.parse(BLOG / "feed.xml").getroot()
    items = []
    for it in root.iter("item"):
        items.append({"kind": "피드", "title": it.findtext("title"), "link": it.findtext("link"),
                      "date": parsedate_to_datetime(it.findtext("pubDate")).date().isoformat(),
                      "text": it.findtext("description")})
    return items


def load_ideas() -> list[dict]:
    lines = (BLOG / "ideas.md").read_text(encoding="utf-8").splitlines()
    return [{"kind": "메모", "title": ln[2:].strip(), "link": "ideas.md", "date": "", "text": ln[2:].strip()}
            for ln in lines if ln.startswith("- ")]


def keywords() -> list[str]:
    return [ln.strip() for ln in (BLOG / "keywords.txt").read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


def banned() -> list[tuple[str, str]]:
    out = []
    for ln in (BLOG / "banned_words.txt").read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.startswith("#"):
            w, _, why = ln.partition("|")
            out.append((w.strip(), why.strip()))
    return out


# ── 문체 재기: 숫자로 '내 글다움'을 봅니다 ─────────────────────────
SENT = re.compile(r"[^.!?\n]+[.!?]")
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def style(text: str) -> dict:
    body = re.sub(r"^#+ .*$", "", text, flags=re.M)
    sents = [s.strip() for s in SENT.findall(body) if len(s.strip()) > 1]
    n = max(len(sents), 1)
    haeyo = sum(bool(re.search(r"(요|죠)[.!?]$", s)) for s in sents)
    hamnida = sum(bool(re.search(r"(니다|니까)[.!?]$", s)) for s in sents)
    return {"문장 수": len(sents),
            "평균 문장 길이": round(sum(len(s) for s in sents) / n, 1),
            "해요체 비율": round(haeyo / n, 2),
            "합니다체 비율": round(hamnida / n, 2),
            "이모지 수": len(EMOJI.findall(body)),
            "결론 줄": "오늘의 결론" in body}


# ── 베낌 점검 도우미: 글자 5개 묶음(5-gram)의 겹침 ─────────────────────
def grams(text: str, n: int = 5) -> set[str]:
    t = re.sub(r"\s+", "", re.sub(r"[^\w\s]", "", text))
    return {t[i:i + n] for i in range(len(t) - n + 1)}


def copy_sentences(text: str, texts: list[tuple[str, str]], threshold: float = 0.6):
    """문장 하나하나를 (이름, 본문) 목록과 견줘 가장 많이 겹친 (비율, 이름, 문장). 한 문장만 베껴도 잡힙니다."""
    best = (0.0, "", "")
    for sent in re.split(r"(?<=[.!?])\s+", text):
        g = grams(sent)
        if len(g) < 10:
            continue
        for name, body in texts:
            r = len(g & grams(body)) / len(g)
            if r > best[0]:
                best = (r, name, sent.strip())
    return best, best[0] >= threshold


# ── 모델 호출 도우미 ───────────────────────────────────────────
def chat(llm, system: str, user: str, schema: dict | None = None, max_tokens: int = 800, temperature: float = 0.0):
    kw = {"response_format": {"type": "json_object", "schema": schema}} if schema else {}
    r = llm.create_chat_completion([{"role": "system", "content": system},
                                    {"role": "user", "content": user + " /no_think"}],
                                   temperature=temperature, max_tokens=max_tokens, **kw)
    text = r["choices"][0]["message"]["content"]
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    return (json.loads(text, strict=False) if schema else text), r["usage"]
