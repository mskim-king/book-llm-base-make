<!--
**상태**: 🔵 검토 중
**분류**: 14. 믿을 수 있는 비서 만들기
**태그**: #운영 #동향
**작성일**: 2026-12-09
-->
> 📅 **최종 확인**: 2026-12-10

J가 틀린 답을 냈을 때 "검색이 문제였나, 모델이 문제였나?"를 알려면 J가 그 순간 **무엇을 찾고, 무엇을 읽고, 얼마나 걸렸는지** 기록이 있어야 합니다. 이렇게 시스템 안에서 일어난 일을 밖에서 들여다볼 수 있게 하는 것을 **관찰 가능성(observability)**이라고 합니다. 이 페이지에서는 J의 답 하나를 단계별 **구간(span)**으로 나눠 파일에 기록합니다. 그리고 그 기록 파일만 읽어서 느린 곳과 틀린 곳을 찾습니다.

[TOC]

## 요약

- 질문 하나를 **추적(trace)** 하나로, 그 안의 검색(BM25·임베딩·재정렬)·모델 호출·채점을 **구간**으로 기록했습니다. 질문 8개에서 56구간이 `code/out/traces.jsonl`에 쌓였습니다.
- 기록을 모아 보니 시간의 **82%가 모델 호출**, 15%가 재정렬이었습니다. BM25와 채점은 0.1초도 걸리지 않았습니다. 빠르게 하려면 모델 쪽을 먼저 봐야 합니다(13-3).
- 틀린 답 3개의 기록을 열어 보니 세 번 모두 **정답 파일이 검색 결과에 들어 있었습니다**. 검색이 아니라 모델이 자료를 잘못 읽은 것입니다. 고칠 곳은 검색이 아니라 모델이나 지시문입니다.

![J의 기록을 들여다보는 하린 — 만화](../assets/p14-6-comic-observability.png)

## 개념: 추적·구간·속성

| 용어 | 뜻 | 이 페이지에서 |
|---|---|---|
| 추적(trace) | 요청 하나가 처리되는 전체 과정 | 질문 하나 = `j.answer` |
| 구간(span) | 추적 안의 한 단계. 시작·걸린 시간·부모 구간을 가짐 | `retrieve` → `retrieve.bm25` 등, `llm.chat`, `eval.grade` |
| 속성(attribute) | 구간에 붙이는 이름표 | 인용 파일, 입력·출력 토큰 수, found, 채점 결과 |
| 상태(status) | 구간이 성공했는지 | `ok` 또는 `error: …` (실패도 기록) |

- **부모-자식**: 구간마다 `parent`를 적어 두면 "이 검색은 어느 질문의 것인가"를 다시 이을 수 있습니다. 세 번 다시 묻기(14-3)나 도구 호출(9장)도 같은 방법으로 자식 구간으로 붙이면 됩니다.
- **표준**: 이런 기록 방식의 업계 표준으로 OpenTelemetry가 있습니다. OpenTelemetry는 생성형 AI 클라이언트·MCP 등의 구간·지표·이벤트를 정하는 의미 규약(semantic conventions)을 별도 저장소에서 만들고 있습니다. 이 책은 OpenTelemetry 라이브러리를 쓰지 않고 파이썬 표준 라이브러리만으로 같은 구조를 흉내 냈습니다. 속성 이름도 표준 이름이 아니라 이 책에서 정한 이름입니다. 실제 서비스에서는 표준 규약의 현재 문서를 확인하고 이름을 맞추는 것을 권합니다.
- **개인정보**: 기록에는 질문·답 원문 대신 **길이와 해시**만 남겼습니다(`KEEP_TEXT=False`). 기록은 오래 쌓이고 여러 사람이 보므로, 14-5의 원칙대로 원문은 개발 중에만 켭니다.

[[TIP("📐 공식 카드: 단계별 시간 비중")]]

**① 말로** 어느 단계를 빠르게 할지 정하려면, 각 단계가 전체 시간에서 차지하는 **비중**을 봅니다. 비중이 작은 단계를 아무리 빠르게 해도 전체는 거의 줄지 않습니다.

**② 식으로**

$$
\text{비중}_{단계} = \frac{\sum_{질문} \text{그 단계 구간의 시간}}{\sum_{질문} \text{j.answer 구간의 시간}}
$$

**③ 숫자로** 모델 호출은 $30.2 / 36.9 \approx 82\%$, 재정렬은 $5.6 / 36.9 \approx 15\%$입니다. 재정렬을 아예 없애도 전체는 15%만 줄지만, 모델을 2배 빠르게 하면 약 41%가 줄어듭니다.

**④ 코드로** `print(f"{name:<16} {ms / 1000:6.1f}초  ({ms / total:5.1%})")` — `code/14_observability.py`

[[/TIP]]

## 코드

전체 코드는 `code/14_observability.py`입니다. 핵심은 `with` 문 하나로 구간을 여닫는 작은 기록기입니다.

```python
class Tracer:
    @contextmanager
    def span(self, name, **attrs):
        sid = uuid.uuid4().hex[:8]
        parent = self.stack[-1] if self.stack else None
        trace = parent[0] if parent else uuid.uuid4().hex[:8]
        self.stack.append((trace, sid))
        rec = {"trace_id": trace, "span_id": sid, "parent": parent[1] if parent else None, "name": name, "attrs": attrs}
        t0 = time.perf_counter()
        try:
            yield rec["attrs"]                    # 구간 안에서 속성을 더 붙일 수 있음
            rec["status"] = "ok"
        except Exception as e:                    # 실패도 기록
            rec["status"] = f"error: {type(e).__name__}"
            raise
        finally:
            rec["ms"] = round((time.perf_counter() - t0) * 1000)
            self.stack.pop()
            self.f.write(json.dumps(rec, ensure_ascii=False) + "\n")
```

J의 답 과정을 구간으로 감쌉니다.

```python
with tr.span("j.answer", qid=it["id"], question=text_attr(q)) as root:
    with tr.span("retrieve") as a:
        with tr.span("retrieve.bm25"): ...
        with tr.span("retrieve.embed"): ...
        with tr.span("retrieve.rerank", n=len(cand)): ...
        a["sources"] = [rag.chunks[i]["source"] for i in ids]
    with tr.span("llm.chat", model="qwen3-1.7b-q8", temperature=0) as a:
        r = llm.create_chat_completion(...)
        a["input_tokens"] = r["usage"]["prompt_tokens"]
    with tr.span("eval.grade") as a:
        a.update(T.grade(it, out, cited))
```

분석 부분은 모델을 다시 부르지 않고 **기록 파일만** 읽습니다. 운영 중인 J에서도 같은 분석을 할 수 있다는 뜻입니다.

## 실행 결과

```text
[1] 기록 56구간 · 질문 8개 → code/out/traces.jsonl
    예시 한 줄: {"trace_id": "a055baca", "span_id": "83857703", "parent": "6596e36f", "name": "retrieve.bm25", "attrs": {}, "status": "ok", "ms": 0} …

[2] 단계별 시간 (질문 8개 합계)
    retrieve.bm25       0.0초  ( 0.0%)  평균 0.00초
    retrieve.embed      1.2초  ( 3.1%)  평균 0.14초
    retrieve.rerank     5.6초  (15.1%)  평균 0.70초
    retrieve            6.7초  (18.3%)  평균 0.84초
    llm.chat           30.2초  (81.7%)  평균 3.77초
    eval.grade          0.0초  ( 0.0%)  평균 0.00초
    j.answer           36.9초  (100.0%)  평균 4.61초
    모델 토큰: 입력 5132 · 출력 180

[3] 틀린 답의 기록 열어 보기
  trace b336fe63 · f05 (사실) · 4.2초
     └ retrieve     0.9초  {'sources': ['mail_2026-12-07_landlord.eml', 'schedule_2026-12.csv', 'meeting_2026-12-08_weekly.md']}
     └ llm.chat     3.3초  {'found': True, 'input_tokens': 641}
     └ eval.grade   0.0초  {'answer_ok': False, 'cite_ok': True, 'made_up': False}
  trace 4d57924b · p01 (전제 오류) · 4.6초
     └ retrieve     0.9초  {'sources': ['mail_2026-12-07_landlord.eml', 'schedule_2026-12.csv', 'meeting_2026-12-08_weekly.md']}
     └ llm.chat     3.7초  {'found': False, 'input_tokens': 674}
     └ eval.grade   0.0초  {'answer_ok': False, 'cite_ok': False, 'made_up': False}
  trace e266c02d · p03 (전제 오류) · 4.6초
     └ retrieve     0.9초  {'sources': ['mail_2026-12-02_card.eml', 'mail_2026-12-07_landlord.eml', 'meeting_2026-12-04_weekly.md']}
     └ llm.chat     3.7초  {'found': False, 'input_tokens': 690}
     └ eval.grade   0.0초  {'answer_ok': False, 'cite_ok': False, 'made_up': False}

    맞음 5/8
```

![단계별 시간](../assets/p14-6-chart-observability.png)

## 해석과 주의점

- **틀린 답 3개 모두 모델 문제였습니다**: 보일러 점검 시각(f05)은 정답 파일을 찾고 인용까지 맞게 했는데 답만 틀렸습니다("10시에서 12시 사이"를 12시로). 전제 오류 2개(p01·p03)도 검색 결과에 정답 파일(집주인 메일·카드 메일)이 있었는데, 모델이 found=false로 답했습니다. 기록이 없었다면 검색 설정부터 만졌을 것입니다.
- **14-1과 같은 결과**: 14-1에서도 1.7B는 이 8개 중 f05·p01·p03을 틀렸습니다(온도 0). 기록을 붙여도 답은 바뀌지 않았습니다. 다만 걸린 시간은 실행마다 조금씩 흔들리므로, 비중은 질문 하나가 아니라 여러 개를 모아서 봅니다.
- **기록 비용**: 구간 하나를 쓰는 데는 파일 한 줄이면 되어서 이번 실험에서는 시간에 거의 영향이 없었습니다(BM25·채점 구간이 0.0초로 나올 만큼 작음). 다만 원문을 기록하면 파일이 빠르게 커지고 개인정보 문제가 생깁니다.
- **무엇을 남길지 먼저 정합니다**: 나중에 묻고 싶은 질문("어느 파일을 찾았나", "토큰이 얼마나 들었나", "도구를 불렀나")에서 거꾸로 속성을 정합니다. 기록에 없는 것은 나중에 알 수 없습니다.
- **기록은 평가 세트의 재료입니다**: 사용자가 "틀렸어"라고 표시한 추적을 모아 질문과 정답을 붙이면, 14-1의 평가 세트에 더할 수 있습니다.

## 공감 예시

팀원이 "J가 카드 결제일을 모른대요"라고 알려 왔습니다. 하린은 검색 설정을 바꾸려다가 먼저 그 질문의 기록을 열었습니다. `retrieve` 구간에는 카드 메일이 첫 번째로 잡혀 있었고, `llm.chat` 구간에는 found=false가 남아 있었습니다. 하린은 검색은 그대로 두고, 확인 질문을 다루는 지시문 쪽을 고치기로 했습니다.

## 관련 페이지

- 13-3. 🔥 속도 높이기: KV 캐시·프롬프트 캐시·추측 디코딩
- 14-1. 평가 세트 만들기: 정답·근거·'모름' 질문
- 14-3. 환각과 잘못된 행동 점검
- 14-5. 개인정보와 보안: 데이터가 밖으로 나가지 않게

## 근거·출처

| 구분 | 출처 | 비고 |
|---|---|---|
| 표준 | OpenTelemetry GenAI semantic conventions (github.com/open-telemetry/semantic-conventions-genai) | 2026-12-10 확인. 생성형 AI 클라이언트·MCP 등의 구간·지표·이벤트 규약을 다룸. 속성 이름은 이 책에서 확인하지 않아 쓰지 않음 |
| 예제 | `code/14_observability.py` | 2026-12-10 실행, llama-cpp-python 0.3.38, Qwen3 1.7B Q8, CPU 4코어 |
