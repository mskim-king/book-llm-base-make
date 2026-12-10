<!--
**상태**: 🔵 검토 중
**분류**: 06. 비서의 기억 ①: 내 문서를 읽는 비서
**태그**: #RAG #동향
**작성일**: 2026-12-09
-->
> 📅 **최종 확인**: 2026-12-10

06-3의 벡터 검색은 뜻으로는 잘 찾았지만, A-77251 같은 **번호**에서 한 글자 다른 메일을 골랐습니다. 반대로 예전부터 쓰던 **BM25**는 낱말이 정확히 같은지를 보므로 번호에 강하고, 바꿔 말한 질문에 약합니다. **하이브리드 검색**은 두 검색기의 순위를 합칩니다. 여기에 질문과 후보를 한 쌍씩 다시 채점하는 **재정렬(rerank)** 을 더합니다. 이 페이지에서는 네 가지 방법을 같은 질문 14개로 비교합니다.

[TOC]

## 요약

- 1등에 정답이 온 질문 수: **BM25 12 · 벡터 10 · RRF 합치기 12 · RRF+재정렬 13**(14개 중)이었습니다. 3등 안 기준으로는 벡터와 RRF+재정렬이 14개 모두 찾았습니다.
- BM25는 번호 질문을 맞히고 '병원' 질문(뜻으로 찾아야 함)을 놓쳤습니다. 벡터는 반대였습니다. 재정렬까지 하자 **둘 다** 맞혔습니다.
- 재정렬은 후보 5개 기준 **질문당 0.86초**가 더 걸렸습니다. 끝까지 남은 실패는 **KX-200 출시일**(옛 회의록 vs 새 회의록)이었습니다. 검색만으로는 '최신'을 판단하기 어렵습니다.

![두 검색기의 장점을 합치는 길](../assets/p06-4-quest-hybrid.png)

## 개념

### BM25: 낱말이 같은지

BM25는 질문의 낱말이 조각에 **몇 번 나오는지**, 그 낱말이 **얼마나 드문지**(드물수록 점수가 큼)를 보고 점수를 매기는 전통적인 검색 방법입니다. 'HL-2025-00931'처럼 한 문서에만 나오는 번호는 아주 드문 낱말이라 높은 점수를 받습니다. 한국어는 조사가 붙어 "치과"와 "치과에"가 다른 낱말이 되므로, 이 예제는 낱말과 함께 **한글 두 글자 조각**(bigram)도 씁니다.

### RRF: 순위만 보고 합치기

BM25 점수(예: 7.3)와 코사인 유사도(예: 0.65)는 단위가 달라서 그냥 더할 수 없습니다. Reciprocal Rank Fusion(RRF)은 **점수 대신 순위**만 씁니다.

[[TIP("📐 공식 카드: RRF로 순위 합치기")]]

**① 말로** 각 검색기에서 1등이면 큰 점수, 뒤로 갈수록 작은 점수를 줍니다. 여러 검색기의 점수를 더해 다시 줄 세웁니다. $k$는 1등과 2등의 차이를 너무 크게 만들지 않으려고 더하는 상수입니다. RRF 논문은 예비 실험에서 $k=60$을 정했고, 이 값이 최적에 가깝지만 **선택이 결정적이지는 않았다**고 밝힙니다.

**② 식으로**

$$
\mathrm{RRF}(d) = \sum_{r \in \{\text{BM25},\, \text{벡터}\}} \frac{1}{k + \mathrm{rank}_r(d)}, \qquad k = 60
$$

**③ 숫자로** 어떤 조각이 BM25에서 1등, 벡터에서 3등이면 $\frac{1}{61} + \frac{1}{63} = 0.01639 + 0.01587 = 0.03226$입니다. 두 검색기에서 모두 2등인 조각은 $\frac{2}{62} = 0.03226$으로 거의 같습니다. **한쪽에서만 1등**인 조각보다 **양쪽에서 고르게 높은** 조각이 유리합니다.

**④ 코드로** — `code/rag_common.py`

```python
def rrf(rankings, k=60):
    score = Counter()
    for ranking in rankings:
        for rank, idx in enumerate(ranking, 1):
            score[idx] += 1 / (k + rank)
    return [idx for idx, _ in score.most_common()]
```

[[/TIP]]

### 재정렬: 한 쌍씩 다시 읽기

벡터 검색은 질문과 조각을 **따로** 벡터로 바꾼 뒤 비교합니다. 재정렬 모델(cross-encoder)은 질문과 조각을 **한 번에 함께 읽고** 관련도 점수 하나를 냅니다. 더 정확하지만 조각마다 모델을 한 번씩 돌려야 해서 느립니다. 그래서 RRF로 **후보 5개**만 추린 뒤 재정렬합니다. 이 예제는 bge-reranker-v2-m3를 GGUF로 받아 llama-cpp-python의 순위(rank) 풀링으로 실행합니다.

## 코드

전체 코드는 `code/06_hybrid.py`입니다. BM25·RRF·재정렬 함수는 `code/rag_common.py`에 있습니다.

```python
def reranker():                     # 재정렬 모델: 순위(rank) 풀링으로 불러오기
    return llama_cpp.Llama(model_path=str(download("bge-reranker-m3-q8")), embedding=True,
                           pooling_type=llama_cpp.LLAMA_POOLING_TYPE_RANK, n_ctx=1024,
                           n_threads=os.cpu_count(), verbose=False)

def rerank_score(model, query, passage):   # 질문과 조각을 한 쌍으로 넣어 점수 하나
    out = model.embed(f"{query}</s></s>{passage}")
    while isinstance(out, list):
        out = out[0]
    return float(out)

for q, gold, _ in QUESTIONS:
    r_bm = list(np.argsort(-bm25.scores(q)))                                  # ① 낱말 검색
    r_vec = list(np.argsort(-(embed(emb, [QUERY_INSTRUCT + q]) @ V.T)[0]))    # ② 벡터 검색
    r_hyb = rrf([r_bm, r_vec])                                                # ③ 순위 합치기
    cand = r_hyb[:TOPN]                                                       # ④ 후보 5개만
    scores = [rerank_score(rr, q, texts[i]) for i in cand]
    r_rer = [cand[j] for j in np.argsort(scores)[::-1]] + r_hyb[TOPN:]        #    다시 줄 세우기
```

```bash
cd code
python j_models.py bge-reranker-m3-q8      # 약 0.64GB
python 06_hybrid.py                         # 06_collect.py, 06_vector.py 를 먼저 실행
```

## 실행 결과

```text
방법               1등 정답    3등 안 정답   1등이 틀린 질문
BM25              12/14       13/14   ['KX-200 출시일이 최종적으', '이가 아파서 다니는 병원 이름']
벡터                10/14       14/14   ['KX-200 출시일이 최종적으', '신경 치료도 보험으로 처리돼?', 'HL-2025-00931 계약', 'A-77251 주문은 어떻게 ']
하이브리드(RRF)        12/14       13/14   ['KX-200 출시일이 최종적으', '이가 아파서 다니는 병원 이름']
하이브리드+재정렬         13/14       14/14   ['KX-200 출시일이 최종적으']

재정렬 시간: 질문당 0.86초 (후보 5개)

자세히 보기: 'KX-200 출시일이 최종적으로…' 1~3등
   BM25           meeting_2026-12-04_weekly# | meeting_2026-12-08_weekly# | mail_2026-11-29_order#0
   벡터             meeting_2026-12-04_weekly# | meeting_2026-12-08_weekly# | mail_2026-12-05_order#0
   하이브리드(RRF)     meeting_2026-12-04_weekly# | meeting_2026-12-08_weekly# | mail_2026-12-05_order#0
   하이브리드+재정렬      meeting_2026-12-04_weekly# | meeting_2026-12-08_weekly# | meeting_2026-12-04_weekly#
```

![검색 방법별 정답을 찾은 질문 수](../assets/p06-4-chart-methods.png)

## 해석과 주의점

- **BM25가 생각보다 셉니다**: 이 문서 묶음에서는 BM25(12)가 벡터(10)보다 1등을 더 많이 맞혔습니다. 질문에 '치과', 'KX-200', '카드값'처럼 문서와 같은 낱말이 많았기 때문입니다. 내 문서와 내 질문으로 재 보기 전에는 "벡터가 항상 낫다"고 가정하지 않습니다.
- **RRF만으로는 BM25와 같았습니다**: 합친 결과는 BM25와 똑같이 12/14였고, 놓친 질문도 같았습니다. '병원' 질문은 벡터가 1등으로 찾았지만, BM25 순위가 낮아 합계에서 밀린 것으로 보입니다(추정). 합치기만 해서는 각각의 약점이 **서로 메워지지 않을** 수 있습니다.
- **재정렬이 마지막 한 걸음**: 후보 5개를 다시 읽게 하자 '병원' 질문도 1등으로 올라왔습니다. 대신 질문마다 0.86초가 더 듭니다. 후보 수(`TOPN`)를 늘리면 정확도가 오를 수 있지만 시간도 그만큼 늘어납니다.
- **'최신'은 검색의 일이 아닙니다**: 네 방법 모두 KX-200에서 옛 회의록을 1등으로 골랐습니다. 두 회의록 모두 질문과 관련 있으니 검색 입장에서는 틀린 판단이 아닙니다. 그래서 06-5에서는 조각마다 **날짜를 함께** 넘기고 "더 최근 자료를 따르라"는 규칙을 답하는 모델에게 줍니다.

[[TIP("후보 몇 개를 재정렬할까")]]

이 책의 문서는 조각이 15개뿐이라 후보 5개로 충분했습니다. 조각이 많아지면 정답이 후보 안에 들어오도록 후보 수를 늘려야 합니다. 재정렬 시간은 후보 수에 거의 비례하므로, **원하는 응답 시간 안에 들어오는 최대 후보 수**를 재서 정합니다.

[[/TIP]]

## 공감 예시

하린은 "A-77251 주문은 어떻게 됐어?"라고 물었다가, 벡터 검색이 번호가 한 글자 다른 A-77215 반품 안내를 1등으로 가져오는 것을 봤습니다. 민호 선배가 "번호는 낱말 검색이 잘 찾아. 둘을 합치고 마지막에 한 번 더 읽혀 봐"라고 했습니다. 하이브리드+재정렬로 바꾸자 취소 메일이 1등으로 올라왔습니다. 남은 건 KX-200처럼 **둘 다 관련 있는데 하나만 최신인** 경우였습니다.

<!-- crosslinks:start -->
[[TIP("📚 시리즈 함께 보기")]]

- 『LLM × 온톨로지 무엇을 해야할까?』 [06-1. RAG 한눈에 보기: 벡터·그래프·하이브리드](https://wikidocs.net/496498) — 벡터·그래프·하이브리드 RAG를 한눈에 비교하기

[[/TIP]]
<!-- crosslinks:end -->

## 관련 페이지

- 06-3. 임베딩과 벡터 검색을 내 컴퓨터에서
- 06-5. 근거를 인용하며 답하게 하기
- 07-3. 🔥 바뀌는 사실 다루기: 시간 지식그래프 기억

## 근거·출처

| 구분 | 출처 | 비고 |
|---|---|---|
| 논문 | Cormack, Clarke, Büttcher, [Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods](http://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf) (SIGIR 2009) | RRF 공식, $k=60$을 예비 실험으로 정함, 값 선택은 결정적이지 않음 (2026-12-10 확인) |
| 모델 카드 | [BAAI/bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) · [GGUF(gpustack)](https://huggingface.co/gpustack/bge-reranker-v2-m3-GGUF) | bge-m3 기반 다국어 재정렬, 질문·문서를 함께 넣어 점수 출력(시그모이드로 0~1 변환 가능), Apache-2.0 (2026-12-10 확인) |
| 예제 | `code/06_hybrid.py`, `code/rag_common.py` | 2026-12-10 실행, CPU 4코어, llama-cpp-python 0.3.38 |
