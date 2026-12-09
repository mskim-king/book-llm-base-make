<!--
**상태**: 🔵 검토 중
**분류**: 04. 비서와 대화하기
**태그**: #대화 #동향
**작성일**: 2026-12-09
-->
> 📅 **최종 확인**: 2026-12-09

지금까지 J의 코드는 `Llama(model_path=...)`로 모델 파일을 직접 불러왔습니다. 이렇게 하면 모델이나 실행기를 바꿀 때마다 비서 코드도 고쳐야 합니다. 이 페이지에서는 모델을 **OpenAI 호환 API 서버**로 띄웁니다. 비서 코드는 OpenAI 파이썬 클라이언트로 한 번만 쓰고, **주소(`base_url`)와 모델 이름만 바꿔** 작은 모델과 큰 모델을 오갑니다.

[TOC]

## 요약

- 많은 로컬 실행기가 OpenAI API와 **같은 모양의 HTTP API**를 제공합니다. llama-cpp-python 문서는 자기 서버를 "OpenAI API를 그대로 대신하는(drop-in replacement) 것을 목표로 한다"고 소개합니다. Ollama와 vLLM도 OpenAI 호환 API를 제공합니다.
- 서버 두 개(0.6B는 포트 8001, 1.7B는 8002)를 띄우고 **같은 함수**로 물었습니다. 바뀐 것은 주소와 모델 이름뿐이었고, 04-3의 JSON 스키마도 같은 방식으로 전달됐습니다.
- 감싸 두면 5장의 **모델 나눠 쓰기**, 13장의 **서버 이전**이 쉬워집니다. 단, 모델마다 실력이 다르므로 바꿀 때마다 **다시 채점**합니다(03-5).

![모델을 바꿀 때마다 코드를 고쳐야 할까 — 채팅](../assets/p04-5-chat-swap.png)

## 직접 부르기와 API로 감싸기

![모델을 직접 부르기 vs API로 감싸기](../assets/p04-5-compare-api.png)

| 실행기 | OpenAI 호환 API를 여는 방법 | 확인한 문서 |
|---|---|---|
| llama-cpp-python | `python -m llama_cpp.server --model 파일.gguf` | 공식 문서(서버) |
| Ollama | OpenAI 클라이언트의 `base_url`을 Ollama 로컬 주소로 지정 | 공식 문서(OpenAI compatibility) |
| vLLM | OpenAI 호환 서버 제공(GPU 서버용, 13장) | 공식 문서(Structured Outputs) |

## 코드

먼저 터미널 두 개에서 서버를 띄웁니다. `--model_alias`는 API에서 부를 모델 이름이고, `--host 127.0.0.1`은 이 컴퓨터에서만 열겠다는 뜻입니다.

```bash
pip install "llama-cpp-python[server]" openai
cd code
python -m llama_cpp.server --model ../models/Qwen3-0.6B-Q4_K_M.gguf --model_alias j-small --host 127.0.0.1 --port 8001
python -m llama_cpp.server --model ../models/Qwen3-1.7B-Q8_0.gguf  --model_alias j-base  --host 127.0.0.1 --port 8002
```

비서 코드(`code/04_compatible_api.py`)는 **주소와 모델 이름이 적힌 표**만 압니다. 나중에 Ollama나 사내 vLLM 서버로 옮길 때도 이 표만 고칩니다.

```python
from openai import OpenAI

BACKENDS = {
    "j-small": {"base_url": "http://127.0.0.1:8001/v1", "model": "j-small"},
    "j-base":  {"base_url": "http://127.0.0.1:8002/v1", "model": "j-base"},
}

def ask(backend, question, **extra):
    cfg = BACKENDS[backend]
    client = OpenAI(base_url=cfg["base_url"], api_key="local-no-key")   # 로컬 서버는 키를 검사하지 않음
    r = client.chat.completions.create(model=cfg["model"], temperature=0, max_tokens=120,
                                       messages=[{"role": "system", "content": SYSTEM},
                                                 {"role": "user", "content": question + " /no_think"}], **extra)
    return r.choices[0].message.content.split("</think>")[-1].strip()

ask("j-base", "다음 메일을 분류해: ...", response_format={"type": "json_object", "schema": SCHEMA})
```

```bash
python 04_compatible_api.py
```

## 실행 결과

```text
j-small: http://127.0.0.1:8001/v1 → 서버가 알려 준 모델 ['j-small']
j-base: http://127.0.0.1:8002/v1 → 서버가 알려 준 모델 ['j-base']

[j-small] 회의록을 요약해 달라고 할 때 무엇을 함께 알려 주면 좋을까?
   → 회의록을 요약해 달라고 할 때, 중요한 내용과 핵심 정보를 함께 알려면 더 효과적으로 요약할 수 있습니다.  (2.6초)
[j-small] 메일 분류(JSON 스키마)
   → {'category': '결제'}  (0.9초)

[j-base] 회의록을 요약해 달라고 할 때 무엇을 함께 알려 주면 좋을까?
   → 회의록을 요약할 때는 **주요 논점**, **결정 내용**, **시간 및 장소**, **참석자 명단** 등을 함께 알려 주면 좋습니다.  (5.2초)
[j-base] 메일 분류(JSON 스키마)
   → {'category': '결제'}  (1.4초)
```

## 해석

- **코드는 하나, 모델은 둘**: 같은 `ask()` 함수로 두 서버에 물었습니다. 서버가 알려 준 모델 이름(`/v1/models`)도 확인할 수 있어, 엉뚱한 서버에 붙지 않았는지 점검하기 좋습니다.
- **실력 차이는 그대로**: 0.6B는 "알려면"처럼 문장이 어색하고 내용도 막연했습니다. 1.7B는 논점·결정·참석자처럼 구체적으로 답했지만 두 배쯤 느렸습니다. API로 감싸도 **모델의 실력은 바뀌지 않습니다**.
- **형식 강제도 같은 길로**: `response_format`에 스키마를 넣는 방식이 서버를 거쳐서도 동작해, 두 모델 모두 `{'category': '결제'}`를 돌려줬습니다. 다만 실행기마다 지원하는 옵션 이름이 조금씩 다를 수 있으므로, 옮길 때는 그 실행기의 문서를 확인합니다.

[[TIP("api_key 에 진짜 키를 넣지 마세요")]]

로컬 서버는 키를 검사하지 않으므로 `"local-no-key"`처럼 아무 글자나 넣었습니다. 클라우드 API 키를 코드에 적어 두면 저장소에 올라가 새어 나갈 수 있습니다. 진짜 키가 필요할 때는 **환경 변수**로 넘기고, 로컬 서버에 키를 걸고 싶다면 llama-cpp-python 서버의 `--api_key` 옵션을 씁니다(14장).

[[/TIP]]

## 공감 예시

하린은 0.6B 모델로 만든 비서 코드를 1.7B로 바꾸면서 여기저기 고치느라 반나절을 보냈습니다. 서버로 감싼 뒤에는 **주소 한 줄**만 바꾸면 됐습니다. 민호 선배는 "회사에서 GPU 서버를 받으면 그때도 이 표만 바꾸면 돼. 대신 바꿀 때마다 03-5 평가표부터 다시 돌려 봐"라고 덧붙였습니다.

## 실무 체크포인트

- [ ] 비서 코드가 모델 파일 경로 대신 **base_url과 모델 이름**만 알도록 했는가
- [ ] 서버를 **127.0.0.1**에 열었는가, 키가 필요하면 `--api_key`를 걸었는가
- [ ] 코드에 **진짜 API 키를 적지 않았는가**
- [ ] 모델을 바꾼 뒤 **같은 평가표로 다시 채점**했는가

## 근거·출처

| 구분 | 출처 | 비고 |
|---|---|---|
| 공식 문서 | [llama-cpp-python — OpenAI Compatible Web Server](https://llama-cpp-python.readthedocs.io/en/latest/server/) | `pip install 'llama-cpp-python[server]'`, `model_alias`·`host`·`port`·`api_key` 설정 (2026-12-09 확인) |
| 공식 문서 | [llama-cpp-python 문서](https://llama-cpp-python.readthedocs.io/en/latest/) | "drop-in replacement for the OpenAI API" (2026-12-09 확인) |
| 공식 문서 | [Ollama — OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility) | OpenAI 클라이언트 연결 (2026-12-09 확인) |
| 공식 문서 | [vLLM — Structured Outputs](https://docs.vllm.ai/en/latest/features/structured_outputs.html) | OpenAI 호환 서버에서 구조화 출력 기본 지원 (2026-12-09 확인) |
| 예제 | `code/04_compatible_api.py` | 2026-12-09 실행, llama-cpp-python 0.3.38 서버, openai 3.66.0 |

## 관련 페이지

- 03-3. 로컬 실행기 비교와 첫 대화
- 05-2. 🔥 하이브리드 라우팅: 로컬과 클라우드 나누기
- 13-2. 🔥 고성능 서빙 엔진으로 여러 사람이 함께 쓰기
