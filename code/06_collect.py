"""06-1. 내 문서 모으기와 정리 — 메모(.md)·메일(.eml)·일정표(.csv)·PDF 를 읽어 글자만 꺼내고, 출처·날짜를 붙여 조각(chunk)으로 나눕니다.
표준 라이브러리 + pypdf.   필요: pip install pypdf
결과: code/out/chunks.jsonl, code/out/docs.jsonl(문서 전체)  (6장의 다른 예제가 이 파일을 읽습니다)
"""
import csv
import email
import email.policy
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE / "sample_docs"
OUT = HERE / "out" / "chunks.jsonl"
CHUNK, OVERLAP = 200, 50          # 조각 길이와 겹치는 길이(글자 수)


def read_md(p: Path):
    text = p.read_text(encoding="utf-8")
    meta = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)          # 맨 위의 type·date 머리말
    if m:
        meta = dict(line.split(": ", 1) for line in m.group(1).splitlines())
        text = text[m.end():]
    return meta.get("type", "메모"), meta.get("date", ""), text


def read_eml(p: Path):
    msg = email.message_from_bytes(p.read_bytes(), policy=email.policy.default)
    date = email.utils.parsedate_to_datetime(msg["Date"]).date().isoformat()
    return "메일", date, f"제목: {msg['Subject']}\n보낸 사람: {msg['From']}\n\n{msg.get_body().get_content()}"


def read_csv(p: Path):
    rows = list(csv.DictReader(p.open(encoding="utf-8")))
    lines = [f"{r['날짜']} {r['시간']} {r['일정']} (장소: {r['장소']})" for r in rows]   # 표의 한 줄을 문장 한 줄로
    return "일정표", rows[0]["날짜"][:7], "\n".join(lines)


def clean_pdf_text(t: str) -> str:
    """PDF 에서 꺼낸 글자의 흔한 문제(낱말 사이 이중 공백, 문장부호 앞 공백, 줄 끝에서 잘린 낱말)를 고칩니다."""
    t = re.sub(r"(?<=[가-힣])\n(?=[가-힣])", "", t)              # '합\n니다' → '합니다'
    t = re.sub(r" +([.,:)\]])", r"\1", t)                      # '원입니다 .' → '원입니다.'
    t = re.sub(r"([(\[]) +", r"\1", t)
    t = re.sub(r"(\d) (년|월|일|회|만)", r"\1\2", t)              # '2025 년' → '2025년'
    t = re.sub(r" {2,}", " ", t)
    return t


def read_pdf(p: Path):
    from pypdf import PdfReader
    raw = "\n".join(page.extract_text() for page in PdfReader(p).pages)
    return "PDF", "", raw


def chunks(text: str):
    """문단을 이어 붙이다가 CHUNK 글자를 넘으면 자르고, 다음 조각은 앞 조각의 끝 OVERLAP 글자부터 시작합니다."""
    text = re.sub(r"\n{2,}", "\n", text.strip())
    out, start = [], 0
    while start < len(text):
        end = min(start + CHUNK, len(text))
        if end < len(text):                                   # 가능하면 줄바꿈·마침표에서 자르기
            cut = max(text.rfind("\n", start + OVERLAP, end), text.rfind(". ", start + OVERLAP, end))
            end = cut + 1 if cut > start else end
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return out


READERS = {".md": read_md, ".eml": read_eml, ".csv": read_csv, ".pdf": read_pdf}
records, docs = [], []
print(f"{'파일':<34}{'종류':<6}{'날짜':<12}{'글자':>5}{'조각':>5}")
for p in sorted(DOCS.iterdir()):
    if p.name == "README.md" or p.suffix not in READERS:
        continue
    kind, date, text = READERS[p.suffix](p)
    if not text.strip():   # 글자 정보가 없는 파일(스캔본 PDF 등) → 그대로 두면 '빈 문서'가 됨
        print(f"{p.name:<34}{kind:<6}⚠ 글자를 하나도 꺼내지 못해 건너뜀 (스캔본? → 6-2 참고)")
        continue
    if kind == "PDF":
        print("   [PDF 원문 앞부분]", repr(text[:70]))
        text = clean_pdf_text(text)
        print("   [정리 후 앞부분]", repr(text[:70]))
    docs.append({"source": p.name, "type": kind, "date": date, "text": text})
    cs = chunks(text)
    for i, c in enumerate(cs):
        records.append({"id": f"{p.stem}#{i}", "source": p.name, "type": kind, "date": date, "text": c})
    print(f"{p.name:<34}{kind:<6}{date:<12}{len(text):>5}{len(cs):>5}")

OUT.parent.mkdir(exist_ok=True)
OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
(OUT.parent / "docs.jsonl").write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in docs), encoding="utf-8")  # 6-6 에서 통째로 넣을 때 씀
L = sum(len(r["text"]) for r in records)
print(f"\n문서 {len({r['source'] for r in records})}개 → 조각 {len(records)}개 (조각 길이 {CHUNK}자, 겹침 {OVERLAP}자, 조각 글자 합 {L})")
n_text = len(read_md(DOCS / "meeting_2026-12-04_weekly.md")[2].strip().replace("\n\n", "\n"))
n_real = sum(r["source"] == "meeting_2026-12-04_weekly.md" for r in records)
print(f"공식 확인(12월 4일 회의록 {n_text}자): ceil(({n_text} - {OVERLAP}) / ({CHUNK} - {OVERLAP})) = "
      f"{math.ceil((n_text - OVERLAP) / (CHUNK - OVERLAP))}개 어림 → 실제 {n_real}개")
print("조각 예:", json.dumps(records[0], ensure_ascii=False)[:160], "…")
