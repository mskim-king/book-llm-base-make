<!--
**상태**: 🔵 검토 중
**분류**: 04. 비서와 대화하기
**태그**: #대화 #실습
**작성일**: 2026-12-09
-->
> 📅 **최종 확인**: 2026-12-09

지금까지는 질문을 코드에 적고 실행해 답을 보았습니다. 이 페이지에서는 J와 **브라우저에서 말을 주고받는 채팅 화면**을 만듭니다. 따로 설치할 웹 프레임워크 없이 **파이썬 표준 라이브러리 웹 서버와 HTML 한 장**으로 만들고, 답은 만들어지는 대로 조금씩 보여 줍니다.

[TOC]

## 요약

- 파이썬 `http.server`와 HTML·자바스크립트 한 장으로 채팅 화면을 만들었습니다. llama-cpp-python 말고는 **추가 설치가 없습니다**.
- 답은 **스트리밍**(`stream=True`)으로 토큰이 만들어지는 대로 화면에 보냈습니다. 세 번의 대화에서 답이 끝나기까지 **2.1초·2.6초·1.1초**가 걸렸습니다(Qwen3-1.7B, CPU 4코어).
- 서버는 **127.0.0.1**(이 컴퓨터)에서만 열고, 대화 내용이 터미널 기록에 남지 않도록 요청 로그를 껐습니다. 파이썬 문서는 `http.server`를 실제 서비스(운영 환경)에 권하지 않으므로 **혼자 쓰는 실습용**입니다.

![터미널 말고 브라우저에서 말 걸기 — 만화](../assets/p04-4-comic-ui.png)

## 화면이 동작하는 흐름

![질문 하나가 화면에 답으로 돌아오기까지](../assets/p04-4-quest-flow.png)

1. 브라우저가 지금까지의 대화(`history`)를 JSON으로 서버에 보냅니다. 대화 기록은 **브라우저가 들고 있고**, 서버는 따로 저장하지 않습니다.
2. 서버는 시스템 프롬프트를 맨 앞에 붙이고, 04-2처럼 **최근 10개 메시지**만 골라 모델에 넘깁니다.
3. 모델이 토큰을 하나 만들 때마다 서버가 바로 브라우저로 보내고, 브라우저는 받은 글자를 말풍선에 이어 붙입니다.

## 코드

전체 코드는 `code/04_chat_ui.py`입니다. 핵심은 `/chat` 요청을 처리하는 부분입니다.

```python
HOST, PORT = "127.0.0.1", 8765          # 이 컴퓨터에서만 접속 가능
KEEP = 10                               # 최근 메시지 10개만 모델에 보냄

def do_POST(self):
    data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    messages = [{"role": "system", "content": SYSTEM}] + [
        {"role": m["role"], "content": m["content"] + (" /no_think" if m["role"] == "user" else "")}
        for m in data["messages"][-KEEP:]]
    self.send_response(200)
    self.send_header("Content-Type", "text/plain; charset=utf-8")
    self.end_headers()                  # 길이를 미리 정하지 않고, 다 보내면 연결을 닫음
    with lock:                          # 모델 하나를 여러 요청이 동시에 쓰지 않도록
        for chunk in llm.create_chat_completion(messages=messages, temperature=0.7, top_p=0.8, top_k=20,
                                                max_tokens=300, stream=True):
            piece = chunk["choices"][0]["delta"].get("content") or ""
            ...                         # 비어 있는 <think></think> 블록은 건너뜀
            self.wfile.write(piece.encode("utf-8"))
            self.wfile.flush()          # 한 토큰씩 바로 보내기
```

브라우저 쪽은 `fetch()`로 받은 응답을 `getReader()`로 조금씩 읽어 말풍선에 붙입니다.

```javascript
const reader = res.body.getReader(), dec = new TextDecoder(); let answer = '';
for (;;) { const {done, value} = await reader.read(); if (done) break;
           answer += dec.decode(value, {stream: true}); bot.textContent = answer; }
```

```bash
cd code
python 04_chat_ui.py
# 브라우저에서 http://127.0.0.1:8765 열기, 끝내려면 Ctrl+C
```

## 실행 결과

서버를 띄우고 브라우저 자동화 도구(Playwright)로 세 가지를 차례로 물은 뒤 화면을 캡처했습니다. 아래는 **실제 실행 화면**입니다. 일반 대화 모드 권장값(`temperature 0.7`)을 써서, 다시 실행하면 답이 조금 다를 수 있습니다.

```text
J 채팅 화면: http://127.0.0.1:8765  (모델 qwen3-1.7b-q8, 끝내려면 Ctrl+C)
```

![04_chat_ui.py 실제 실행 화면 — 세 번의 대화와 답 시간](../assets/p04-4-screenshot.png)

## 해석

- **기다림이 짧게 느껴집니다**: 첫 토큰부터 화면에 나타나므로, 답이 끝날 때까지 빈 화면을 보지 않습니다. 화면 아래 시간은 답이 **끝날 때까지** 걸린 시간입니다.
- **대화 기억이 동작합니다**: "방금 말한 것 중 치과는 몇 시였지?"에 "4시입니다"라고 답했습니다. 브라우저가 앞선 대화를 함께 보냈기 때문입니다.
- **말투는 아직 흔들립니다**: 시스템 프롬프트에 합니다체를 적었지만 첫 답은 "안녕! … 있어요."로 시작했습니다. 일반 모드의 무작위성(temperature 0.7) 때문에 규칙을 놓칠 때가 있습니다.
- **혼자 쓰는 도구입니다**: 요청을 한 번에 하나씩 처리하고(잠금), 로그인도 없습니다. 여러 사람이 함께 쓰려면 13장의 서빙 엔진과 14장의 인증이 필요합니다.

[[TIP("왜 127.0.0.1 일까요?")]]

서버 주소를 `0.0.0.0`으로 열면 같은 와이파이에 있는 다른 기기도 접속할 수 있습니다. 비서에는 내 메모와 일정이 들어가므로, 처음에는 **이 컴퓨터에서만** 열어 두는 것이 안전합니다. 휴대폰에서 쓰고 싶다면 13장에서 인증과 함께 다룹니다.

[[/TIP]]

## 공감 예시

하린은 채팅 화면을 처음 열었을 때 답이 한 글자씩 써지는 모습을 보고 "진짜 비서 같다"며 웃었습니다. 민호 선배는 주소창의 `127.0.0.1`을 가리키며 말했습니다. "그 숫자가 **이 대화가 네 컴퓨터 밖으로 안 나간다**는 표시야. 회사 와이파이에서도 남이 못 들어와."

## 실무 체크포인트

- [ ] 서버를 **127.0.0.1**에만 열었는가
- [ ] 대화 내용이 **로그 파일이나 터미널 기록에 남지 않게** 했는가
- [ ] 스트리밍으로 **첫 글자가 빨리** 보이는가
- [ ] 표준 라이브러리 서버는 **실습용**이며, 여러 사람이 쓰려면 다른 서버가 필요하다는 점을 알고 있는가

## 근거·출처

| 구분 | 출처 | 비고 |
|---|---|---|
| 공식 문서 | [Python — http.server](https://docs.python.org/3/library/http.server.html) | 운영 환경에 권하지 않는다는 경고, `ThreadingHTTPServer` (2026-12-09 확인) |
| 공식 문서 | [llama-cpp-python 문서](https://llama-cpp-python.readthedocs.io/en/latest/) | `create_chat_completion` (2026-12-09 확인) |
| 모델 카드 | [Qwen/Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) | `/no_think` 전환, 일반 모드 권장 샘플링 값 (2026-12-09 확인) |
| 예제 | `code/04_chat_ui.py` | 2026-12-09 실행, llama-cpp-python 0.3.38, Qwen3-1.7B Q8_0, 화면은 Playwright 로 캡처 |

## 관련 페이지

- 04-2. 대화 기록과 맥락 창: 긴 대화 이어 가기
- 04-5. 🔥 OpenAI 호환 API로 감싸기: 모델만 교체하기
- 13-1. 내 PC, 집 서버, 사내 서버: 배치 방법 비교
