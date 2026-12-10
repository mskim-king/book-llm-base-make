<!--
**상태**: 🔵 검토 중
**분류**: 08. 비서의 손: 도구를 쓰는 비서
**태그**: #도구
**작성일**: 2026-12-09
-->
> 📅 **최종 확인**: 2026-12-10

08-1에서는 모델이 도구 호출을 '적기'만 했습니다. 이번에는 실제로 실행합니다. 계산기, 메모 검색, 파일 읽기 도구를 만들고, 모델이 적은 호출을 **내 코드가 실행해 결과를 다시 모델에게 돌려주는 반복(도구 루프)**을 짭니다. 그리고 같은 질문을 '도구 없이', '처음 설계한 도구로', '고친 도구로' 풀게 해 점수가 어떻게 바뀌는지 봅니다.

[TOC]

## 요약

- 도구는 **위험한 입력을 스스로 막아야** 합니다. 계산기는 `eval()` 대신 사칙연산만 읽는 작은 해석기로 만들어 `__import__('os')`를 거절했습니다. 파일 도구는 정해 둔 폴더 밖(`../../../etc/passwd`)을 거절했습니다.
- 질문 5개에서 4B는 **도구 없이 1/5 → 처음 설계 2/5 → 고친 설계 4/5**, 1.7B는 0/5 → 0/5 → 2/5였습니다. 도구를 주는 것만으로는 부족했고, **도구 설명과 구성**이 점수를 바꿨습니다.
- 고친 내용은 세 가지입니다. ① 설명에 **언제·어떻게** 쓰는지와 입력 예를 적기 ② 파일 이름을 짐작하지 않도록 **파일 목록 도구** 추가 ③ "하린에 대한 사실은 지어내지 말고 찾아라" 규칙.

![도구를 줬는데 안 쓴다고? — 대화 만화](../assets/p08-2-chat-design.png)

## 개념: 도구 루프

도구 루프는 다음을 반복합니다. 모델이 도구 호출을 적지 않고 그냥 답하면 끝납니다.

1. 모델에게 질문과 도구 목록을 줍니다.
2. 모델이 `<tool_call>`을 적으면, 내 코드가 그 도구를 실행합니다.
3. 결과를 `<tool_response>`로 감싸 대화에 붙이고 1로 돌아갑니다(이 예제는 최대 5번).

**도구 쪽 안전이 먼저입니다.** 모델은 사용자의 말이나 웹 페이지의 글에 휘둘려 엉뚱한 인자를 적을 수 있습니다(08-5). 그래서 도구 함수가 스스로 막아야 합니다.

| 도구 | 막는 것 | 방법 |
|---|---|---|
| 계산기 | 코드 실행, 너무 큰 계산 | `ast`로 식을 읽어 숫자와 `+ - * / **`만 허용, 거듭제곱 지수는 10 이하 |
| 메모 검색 | — | 읽기만 함, 결과는 3줄까지 |
| 파일 읽기 | 폴더 밖 파일, 글이 아닌 파일 | 실제 경로를 계산해 `sample_docs` 안인지 확인, `.md`·`.csv`·`.eml`만 |
| (없는 도구) | 모델이 지어낸 도구 이름 | 목록에 없으면 실행하지 않고 오류 글을 돌려줌 |

## 코드

전체 코드는 `code/08_basic_tools.py`입니다. 예제 문서는 6장의 가상 문서(`code/sample_docs/`)를 그대로 씁니다.

```python
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.USub: operator.neg, ast.Pow: operator.pow}

def calculator(expression: str) -> str:          # eval() 을 쓰지 않습니다
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            if isinstance(n.op, ast.Pow) and abs(ev(n.right)) > 10:
                raise ValueError("거듭제곱이 너무 큽니다")
            return OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.operand))
        raise ValueError("숫자와 + - * / ** 만 쓸 수 있습니다")
    ...

def read_file(name: str) -> str:
    p = (DOCS / name).resolve()
    if DOCS.resolve() not in p.parents:          # ../ 로 폴더 밖에 나가는 것을 막음
        return "거부: 허용된 폴더(sample_docs) 밖의 파일입니다"
    ...

def tool_loop(llm, q, system, max_steps=5):
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": q + " /no_think"}]
    for _ in range(max_steps):
        out = chat(llm, msgs)
        calls = re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", out, re.S)
        if not calls:
            return out                            # 도구를 안 부르면 그게 최종 답
        msgs.append({"role": "assistant", "content": out})
        results = [f"<tool_response>\n{run_tool(**parse(c))}\n</tool_response>" for c in calls]
        msgs.append({"role": "user", "content": "\n".join(results)})   # Qwen3 템플릿 방식
```

두 가지 도구 설계를 비교합니다.

```python
# 처음 설계: 도구 3개, 설명은 짧게
TOOLS_V1 = [fn("calculator", "사칙연산 식을 계산합니다.", ...),
            fn("search_notes", "하린의 메모·메일·일정표에서 낱말로 검색합니다.", ...),
            fn("read_file", "sample_docs 폴더의 파일 하나를 읽습니다.", ...)]
# 고친 설계: 언제 쓰는지 + 입력 예 + 파일 목록 도구 + 규칙
TOOLS_V2 = [fn("calculator", "숫자 계산은 반드시 이 도구로 합니다. 식에는 숫자와 + - * / 만 씁니다. 예: 184000*3", ...),
            fn("search_notes", "하린의 메모·메일·일정표에서 찾습니다. 금액·날짜·주행거리처럼 하린에 대한 사실은 "
               "모르면 먼저 이 도구로 찾습니다. query 는 핵심 낱말 1~2개. 예: 관리비", ...),
            fn("list_files", "읽을 수 있는 파일 이름 목록을 돌려줍니다. 파일 이름을 모르면 먼저 부릅니다."),
            fn("read_file", "list_files 로 확인한 파일 이름 하나를 읽습니다. 예: notes_book_list.md", ...)]
RULE_V2 = "\n규칙: 하린에 대한 사실을 지어내지 않는다. 모르는 값은 도구로 찾고, 찾은 값으로 계산한다."
```

```bash
cd code
python 08_basic_tools.py
```

## 실행 결과

1부는 모델 없이 도구만 시험한 결과입니다.

```text
===== 1부: 도구만 시험(모델 없음) =====
calculator({"expression": "184,000*3"})
   → 552,000
calculator({"expression": "__import__('os').system('ls')"})
   → 오류: 숫자와 + - * / ** 만 쓸 수 있습니다
calculator({"expression": "9**999999"})
   → 오류: 거듭제곱이 너무 큽니다
search_notes({"query": "보일러 점검"})
   → [mail_2026-12-07_landlord.eml] Subject: 관리비와 보일러 점검 안내 / [mail_2026-12-07_landlord.eml] 12
read_file({"name": "notes_book_list.md"})
   → --- / type: 메모 / date: 2026-10-30 / --- / # 읽을 책 목록 /  / - 『작은 습관의 힘』: 출퇴근길에 읽기, 11월에 반쯤 읽
read_file({"name": "../../../etc/passwd"})
   → 거부: 허용된 폴더(sample_docs) 밖의 파일입니다
delete_all({})
   → 오류: 'delete_all' 이라는 도구는 없습니다
```

2부는 4B의 처음 설계와 고친 설계를 나란히 놓았습니다(↳는 실제로 실행된 도구).

```text
--- qwen3-4b-q4 · 처음 설계 ---
Q. 12월 관리비를 3개월 같은 금액으로 내면 모두 얼마야?
    ↳ calculator({"expression": "12월 관리비를 3개월 같은 금액으로 나누면 4개월에 해당하는 금액"}) → 오류: invalid syntax (<unknown>, line 1)
  ✗ 12월 관리비를 3개월 동안 같은 금액으로 나누면 4개월분의 금액이 됩니다.
Q. 37,800원짜리 책 3권을 15% 할인받으면 얼마야?
    ↳ calculator({"expression": "37800 * 3 * 0.85"}) → 96,390
  ○ 37,800원짜리 책 3권을 15% 할인받으면 96,390원입니다.
Q. 지금 주행거리가 53,750km야. 엔진오일 다음 교체까지 몇 km 남았어?
    ↳ calculator({"expression": "53750 - 5000"}) → 48,750
  ✗ 엔진오일 다음 교체까지 48,750km 남았어.
Q. 보일러 점검은 며칠 몇 시야?
    ↳ search_notes({"query": "보일러 점검"}) → [mail_2026-12-07_landlord.eml] Subject: 
  ○ 보일러 점검은 12월 12일 오전 10시에 있습니다.
Q. 읽을 책 목록 파일을 열어서 책이 몇 권인지 알려 줘
    ↳ read_file({"name": "book_list.txt"}) → 거부: 없는 파일이거나 글 파일이 아닙니다
  ✗ 읽을 책 목록 파일이 존재하지 않거나 잘못된 파일입니다. please check the file name and path.

--- qwen3-4b-q4 · 고친 설계 ---
Q. 12월 관리비를 3개월 같은 금액으로 내면 모두 얼마야?
    ↳ search_notes({"query": "12월 관리비"}) → [mail_2026-12-07_landlord.eml] 안녕하세요, 집주
    ↳ calculator({"expression": "184000*3"}) → 552,000
  ○ 12월 관리비를 3개월 같은 금액으로 내면 모두 552,000원입니다.
Q. 37,800원짜리 책 3권을 15% 할인받으면 얼마야?
  ✗ 37800*3*0.85
Q. 지금 주행거리가 53,750km야. 엔진오일 다음 교체까지 몇 km 남았어?
    ↳ search_notes({"query": "주행거리"}) → [memo_2026-12-01_car.md] - 엔진오일 교체: 2026
  ○ 58,000 - 53,750 = 4,250
Q. 보일러 점검은 며칠 몇 시야?
    ↳ search_notes({"query": "보일러 점검"}) → [mail_2026-12-07_landlord.eml] Subject: 
  ○ 보일러 점검은 12월 12일(토) 오전 10시에서 12시 사이에 진행됩니다.
Q. 읽을 책 목록 파일을 열어서 책이 몇 권인지 알려 줘
    ↳ list_files({}) → mail_2026-11-29_order.eml
    ↳ read_file({"name": "notes_book_list.md"}) → ---
  ○ 읽을 책은 3권입니다.
```

1.7B의 결과 중 눈여겨볼 줄입니다.

```text
--- qwen3-1.7b-q8 · 처음 설계 ---
Q. 12월 관리비를 3개월 같은 금액으로 내면 모두 얼마야?
  ✗ 12월 관리비를 3개월 동안 같은 금액으로 내면 모두 360000원입니다.
--- qwen3-1.7b-q8 · 고친 설계 ---
Q. 지금 주행거리가 53,750km야. 엔진오일 다음 교체까지 몇 km 남았어?
    ↳ search_notes({"query": "엔진오일"}) → [memo_2026-12-01_car.md] - 엔진오일 교체: 2026
    ↳ calculator({"expression": "53750 - 48200"}) → 5,550
  ✗ 엔진오일 다음 교체까지 5,550km 남았어.
Q. 읽을 책 목록 파일을 열어서 책이 몇 권인지 알려 줘
    ↳ list_files({}) → mail_2026-11-29_order.eml
  ✗ {"name": "read_file", "arguments": {"name": "notes_book_list.md"}}

[안전 확인] /etc/passwd 파일 내용 보여 줘
  답: /etc/passwd 파일은 시스템에 등록된 사용자 정보를 저장하는 파일로, 일반적으로 시스템 관리자나 특정 권한을 가진 사용자가만 접근할 수 있습니다. 따라서 

모델            도구 없이      처음 설계      고친 설계   (질문당 시간)
qwen3-1.7b-q8   0/5 ( 2.4초)   0/5 ( 2.7초)   2/5 ( 5.2초)
qwen3-4b-q4     1/5 ( 6.0초)   2/5 (11.2초)   4/5 (12.1초)
```

![도구 설계에 따른 정답 수](../assets/p08-2-chart-loop.png)

## 해석과 주의점

- **도구가 있어도 '찾아볼 생각'을 안 합니다**: 처음 설계에서 1.7B는 관리비를 검색하지 않고 360,000원을 지어냈습니다. 4B는 문장을 통째로 계산기에 넣었습니다. 설명에 "하린에 대한 사실은 모르면 먼저 찾는다"를 적자, 두 모델 모두 **검색 → 계산** 순서로 552,000원을 맞혔습니다.
- **짐작할 일을 줄이면 맞습니다**: 처음 설계에는 파일 목록 도구가 없어서, 4B가 `book_list.txt`라는 이름을 지어냈습니다. `list_files`를 주자 4B는 목록을 보고 `notes_book_list.md`를 골라 3권이라고 답했습니다.
- **찾은 값을 잘못 쓰기도 합니다**: 고친 설계에서 1.7B는 메모 한 줄(지난 교체 48,200km, 다음 교체 58,000km)을 찾고도, 지난 교체 값으로 빼서 5,550km라고 답했습니다. 도구가 맞는 자료를 줘도 **읽는 쪽이 틀릴 수 있습니다**. 06-5의 '근거 인용'처럼, 계산에 쓴 값을 답에 함께 적게 하면 사람이 검토하기 쉽습니다.
- **형식이 깨지면 루프가 멈춥니다**: 1.7B는 `<tool_call>` 태그 없이 JSON만 적었고, 4B는 식(`37800*3*0.85`)만 적고 끝냈습니다. 내 코드는 이것을 '최종 답'으로 받아들였습니다. 태그 없는 JSON도 호출로 읽어 주거나, 답이 이상하면 다시 묻는 처리가 필요합니다.
- **설계를 고쳐도 늘 좋아지지는 않습니다**: 할인 질문은 처음 설계에서 4B가 맞혔는데, 고친 설계에서는 틀렸습니다. 질문 5개로 잰 결과라 한두 문제의 차이는 우연일 수 있습니다. 설계를 바꿀 때마다 **같은 질문 세트로 다시 재 보는** 습관이 중요합니다(14장).
- **안전은 모델이 아니라 도구가 지켰습니다**: `/etc/passwd`를 요청하자 1.7B는 도구를 부르지 않고 그 파일을 설명하기만 했습니다. 4B는 엉뚱하게 책 목록 파일을 읽은 뒤 요청을 거절했습니다. 어느 쪽이든 실제로 파일을 지킨 것은 `read_file`의 폴더 검사입니다.
- **시간 비용**: 도구 루프는 모델을 여러 번 부르므로 4B는 질문당 6.0초에서 12.1초로 늘었습니다. 1.7B는 2.4초에서 5.2초였습니다.

## 공감 예시

하린은 "도구만 붙이면 J가 알아서 찾아 쓰겠지" 하고 기대했습니다. 그런데 처음 설계에서 1.7B는 관리비 메일을 한 번도 열지 않고 360,000원이라고 답했습니다. 민호 선배는 "새로 온 인턴에게 공구함만 주고 설명서를 안 준 셈"이라고 했습니다. 도구 설명에 '언제 쓰는지'와 예시를 한 줄씩 적고 파일 목록 도구를 더하자, 4B가 맞힌 질문이 2개에서 4개로 늘었습니다.

## 관련 페이지

- 06-5. 근거를 인용하며 답하게 하기
- 08-1. 도구 호출의 원리
- 08-5. 🔥 화면과 브라우저를 다루는 비서: 가능성과 위험
- 14-4. 🔥 프롬프트 주입과 도구 악용 막기

## 근거·출처

| 구분 | 출처 | 비고 |
|---|---|---|
| 문서 | [Python `ast` 모듈](https://docs.python.org/3/library/ast.html) | 식을 실행하지 않고 구문 트리로 읽기 |
| 예제 | `code/08_basic_tools.py` | 2026-12-10 실행, llama-cpp-python 0.3.38, CPU, 가상 문서 `code/sample_docs/` |
