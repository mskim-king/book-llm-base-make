"""6장 RAG 예제가 함께 쓰는 도우미: 조각 읽기, 임베딩, BM25, 순위 합치기(RRF), 재정렬, 시험 질문.
06_collect.py 를 먼저 실행해 code/out/chunks.jsonl 을 만들어 두어야 합니다.
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CHUNKS = HERE / "out" / "chunks.jsonl"
VECTORS = HERE / "out" / "vectors.npy"

# Qwen3-Embedding 모델 카드: 질문 쪽에만 지시문을 붙이고, 지시문은 영어로 쓰기를 권장
QUERY_INSTRUCT = "Instruct: Given a question about my personal notes, retrieve passages that answer it\nQuery: "

# 시험 질문: (질문, 정답이 들어 있는 파일들, 정답 낱말). 정답 파일이 비어 있으면 '문서에 없는 질문'
# (질문, 정답 문서, 답에 들어 있어야 할 말 — | 는 "또는", 예: 18일|12-18)
QUESTIONS = [
    ("다음 치과 예약 언제야?", {"memo_2026-11-28_health.md", "schedule_2026-12.csv"}, "18일|12-18"),
    ("KX-200 출시일이 최종적으로 언제로 정해졌어?", {"meeting_2026-12-08_weekly.md"}, "2월 24일"),
    ("주문번호 A-77215 반품은 언제까지 할 수 있어?", {"mail_2026-12-05_order.eml"}, "7일"),
    ("이번 달 카드값 얼마 나와?", {"mail_2026-12-02_card.eml"}, "523,400"),
    ("엔진오일은 언제 갈아야 해?", {"memo_2026-12-01_car.md"}, "58,000"),
    ("보일러 점검하러 몇 시에 와?", {"mail_2026-12-07_landlord.eml", "schedule_2026-12.csv"}, "10시|10:00"),
    ("신경 치료도 보험으로 처리돼?", {"insurance_summary.pdf"}, "급여"),
    ("워크숍 버스 몇 시에 출발해?", {"meeting_2026-11-20_kickoff.md"}, "8시"),
    ("다음 주간 회의 어디서 해?", {"meeting_2026-12-08_weekly.md", "schedule_2026-12.csv"}, "5층"),
    ("팀 스터디 교재가 뭐였지?", {"notes_book_list.md"}, "데이터로 일하는 법"),
    # 낱말이 거의 겹치지 않는 질문(뜻으로 찾아야 함)
    ("이가 아파서 다니는 병원 이름이 뭐야?", {"memo_2026-11-28_health.md", "schedule_2026-12.csv"}, "연세치과"),
    ("집 난방 기계 손보러 오는 날이 언제야?", {"mail_2026-12-07_landlord.eml", "schedule_2026-12.csv"}, "12일|12-12"),
    # 번호·코드가 핵심인 질문(글자가 정확히 맞아야 함)
    ("HL-2025-00931 계약은 언제 끝나?", {"insurance_summary.pdf"}, "2045"),
    ("A-77251 주문은 어떻게 됐어?", {"mail_2026-11-29_order.eml"}, "취소"),
]
UNANSWERABLE = ("내 여권 만료일이 언제야?", set(), "")


def load_chunks():
    return [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines()]


def embedder():
    from llama_cpp import Llama
    from j_models import download
    return Llama(model_path=str(download("qwen3-embed-0.6b-q8")), embedding=True, n_ctx=2048,
                 n_threads=os.cpu_count(), verbose=False)


def embed(model, texts):
    v = np.array(model.embed(texts), dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)         # 길이를 1로 맞추면 내적 = 코사인 유사도


def doc_text(c) -> str:
    """조각 앞에 출처 종류와 날짜를 붙여 검색에 함께 쓰게 합니다."""
    return f"[{c['type']} {c['date']}] {c['text']}"


# ── BM25: 낱말이 겹치는 정도로 점수를 매기는 전통적인 검색 ─────────────
def tokens(text: str):
    """한국어는 띄어쓰기 단위만으로는 조사가 붙어 잘 안 맞으므로, 낱말 + 한글 두 글자 조각(bigram)을 함께 씁니다."""
    words = re.findall(r"[A-Za-z]+-?\d*|\d[\d,]*|[가-힣]+", text.lower())
    out = []
    for w in words:
        out.append(w)
        if re.fullmatch(r"[가-힣]{3,}", w):
            out += [w[i:i + 2] for i in range(len(w) - 1)]
    return out


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.docs = [Counter(tokens(d)) for d in docs]
        self.len = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.len) / len(self.len)
        df = Counter(t for d in self.docs for t in d)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def scores(self, query):
        q = tokens(query)
        out = []
        for d, L in zip(self.docs, self.len):
            s = 0.0
            for t in q:
                if t in d:
                    tf = d[t]
                    s += self.idf[t] * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * L / self.avg))
            out.append(s)
        return np.array(out)


def rrf(rankings, k=60):
    """여러 검색기의 순위 목록을 Reciprocal Rank Fusion 으로 합칩니다: 점수 = Σ 1 / (k + 순위)."""
    score = Counter()
    for ranking in rankings:
        for rank, idx in enumerate(ranking, 1):
            score[idx] += 1 / (k + rank)
    return [idx for idx, _ in score.most_common()]


def reranker():
    import llama_cpp
    from j_models import download
    return llama_cpp.Llama(model_path=str(download("bge-reranker-m3-q8")), embedding=True,
                           pooling_type=llama_cpp.LLAMA_POOLING_TYPE_RANK, n_ctx=1024,
                           n_threads=os.cpu_count(), verbose=False)


def rerank_score(model, query: str, passage: str) -> float:
    """질문과 조각을 한 쌍으로 넣어 관련도 점수 하나를 받습니다(클수록 관련 있음)."""
    out = model.embed(f"{query}</s></s>{passage}")
    while isinstance(out, list):
        out = out[0]
    return float(out)


def hit(ranked_ids, chunks, gold, k):
    return any(chunks[i]["source"] in gold for i in ranked_ids[:k])
