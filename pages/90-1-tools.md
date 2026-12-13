<!--
**상태**: 🔵 검토 중
**분류**: 90. 부록
**태그**: #부록 #도구 #설치
**작성일**: 2026-12-13
-->
> 📅 **최종 확인**: 2026-12-13

이 책의 예제를 따라 하려면 어떤 패키지와 모델이 필요한지 한곳에 모았습니다. 버전은 이 책의 예제를 실행한 컴퓨터(파이썬 3.13, CPU 4코어, GPU 없음)에서 `pip list`로 확인한 값입니다. 패키지와 모델은 자주 바뀌므로, 최신 정보는 각 장의 '근거·출처'와 17-1 업데이트 노트를 먼저 확인하세요.

[TOC]

## 요약

- 예제는 **CPU만으로** 돌아가도록 만들었고, 핵심 패키지는 `llama-cpp-python` 하나입니다. 나머지는 장마다 필요할 때 설치합니다.
- 모델 파일은 저장소의 `models/` 폴더에 받고(`python code/j_models.py` 로 내려받기), 저장소에는 올라가지 않습니다.
- 모델마다 **라이선스가 다릅니다.** 쓰기 전에 모델과 함께 받은 라이선스 파일을 읽어 보세요.

![도구 상자를 정리하는 하린 — 만화](../assets/p90-1-comic-tools.png)

## 주요 내용

### 패키지: 어디에 쓰고 어떻게 설치하나

| 패키지 | 이 책에서 쓰는 장 | 하는 일 | 설치 | 확인한 버전 |
|---|---|---|---|---|
| llama-cpp-python | 3~16장(모델 불러오기는 `j_models.py`) | GGUF 모델을 CPU에서 실행, OpenAI 호환 서버 | `pip install llama-cpp-python` | 0.3.38 |
| mcp | 8·15·16장 | MCP 서버·클라이언트 | `pip install "mcp>=2.3,<3"` | 2.3.0 |
| pypdf | 6장 | PDF 글자 읽기 | `pip install pypdf` | 6.17.0 |
| pillow | 11·15장 | 이미지 열기·만들기 | `pip install pillow` | 12.3.0 |
| faster-whisper | 10장 | 받아쓰기 | `pip install faster-whisper` | 1.2.1 |
| supertonic | 10장 | 음성 합성 | `pip install supertonic` | 1.3.1 |
| soundfile | 10장 | 소리 파일 읽고 쓰기 | `pip install soundfile` | 0.14.0 |
| numpy | 6·7·10·14·15장 | 배열 계산 | `pip install numpy` | 2.5.3 |
| torch (CPU) | 12·13장 | 파인튜닝, transformers 서빙 | `pip install torch --index-url https://download.pytorch.org/whl/cpu` | 2.15.0+cpu |
| transformers | 12·13장 | 모델 불러오기, `transformers serve` | `pip install transformers peft` | 5.27.0 |
| peft | 12장 | LoRA | (위와 함께) | 0.22.0 |
| playwright | 8장(브라우저 위험 시험) | 브라우저 자동화 | `pip install playwright` | (이 문서에서는 확인하지 않음) |

표의 "쓰는 장"은 `code/` 폴더의 파일이 해당 패키지를 가져오는 장을 기준으로 적었습니다. `requirements.txt`에는 CI가 필요로 하는 `pypdf`, `pillow`, `mcp`만 들어 있습니다.

### 모델: 이 책이 내려받는 것

`python code/j_models.py` 의 목록입니다(2026-12-09~10 확인). 이름은 `code/j_models.py`의 이름입니다.

| 이름 | 저장소 | 파일 | 라이선스 |
|---|---|---|---|
| `qwen3-0.6b-q8` | Qwen/Qwen3-0.6B-GGUF | Qwen3-0.6B-Q8_0.gguf | Apache-2.0 (Qwen 공식) |
| `qwen3-0.6b-bf16` / `-q4` / `-q2` | unsloth/Qwen3-0.6B-GGUF | BF16 · Q4_K_M · Q2_K | Apache-2.0 |
| `qwen3-1.7b-q8` | Qwen/Qwen3-1.7B-GGUF | Qwen3-1.7B-Q8_0.gguf | Apache-2.0 (Qwen 공식) |
| `qwen3-4b-q4` | Qwen/Qwen3-4B-GGUF | Qwen3-4B-Q4_K_M.gguf | Apache-2.0 (Qwen 공식) |
| `gemma3-1b-q4` | ggml-org/gemma-3-1b-it-GGUF | gemma-3-1b-it-Q4_K_M.gguf | Gemma 이용 약관 |
| `qwen3-embed-0.6b-q8` | Qwen/Qwen3-Embedding-0.6B-GGUF | Qwen3-Embedding-0.6B-Q8_0.gguf | Apache-2.0 (Qwen 공식) |
| `bge-reranker-m3-q8` | gpustack/bge-reranker-v2-m3-GGUF | bge-reranker-v2-m3-Q8_0.gguf | Apache-2.0 (원본 BAAI/bge-reranker-v2-m3) |
| `qwen3vl-2b-q4` + `-mmproj` | Qwen/Qwen3-VL-2B-Instruct-GGUF | 본체 + 그림 해석기 두 파일 | Apache-2.0 (Qwen 공식) |
| `qwen3vl-4b-q4` + `-mmproj` | Qwen/Qwen3-VL-4B-Instruct-GGUF | 본체 + 그림 해석기 두 파일 | Apache-2.0 (Qwen 공식) |
| 받아쓰기 (10장) | Systran/faster-whisper-{tiny,base,small} | `models/whisper/` | 이 책에서 확인하지 않음(받기 전에 모델 카드 확인) |
| 음성 합성 (10장) | Supertone/supertonic-3 | `models/supertonic-3/` | 모델 OpenRAIL-M, 예제 코드 MIT (10-2 확인) |

12장의 LoRA 학습은 Qwen3-0.6B(원본 가중치)를 씁니다. 자세한 내용은 12-3을 보세요.

### 실행기·서빙 도구: 무엇을 언제 쓰나

| 도구 | 한 줄 설명 | 이 책에서 | 더 보기 |
|---|---|---|---|
| llama-cpp-python | llama.cpp의 파이썬 바인딩, OpenAI 호환 웹 서버 | 모든 예제의 기본 실행기 | 03-3, 04-5 |
| Ollama | 설치 후 `ollama run 모델이름`으로 바로 대화 | 비교용으로 소개 | 03-3 |
| transformers serve | transformers 모델을 서버로 띄움(연속 배치) | CPU에서 실측해 비교 | 13-2 |
| vLLM · SGLang | GPU 서버용 전용 서빙 엔진 | **직접 돌리지는 않음**(논문·문서로 설명) | 13-2 |

이 표는 각 도구의 우열이 아니라 **이 책에서 어떻게 다뤘는지**입니다. 어느 도구가 낫다는 판단은 쓰는 컴퓨터와 사용자 수에 따라 달라서 13-2에서 CPU 4코어로 잰 값을 먼저 보세요.

## 근거·출처

| 구분 | 출처 | 위치 | 비고 |
|---|---|---|---|
| 확인한 버전 | 이 책의 실행 환경 `pip list` | 2026-12-13 | 파이썬 3.13.18, CPU 4코어 |
| 모델 목록·라이선스 | `code/j_models.py` | `FILES` | 각 장에서 모델 카드로 확인한 날짜는 해당 페이지에 있음 |
| 음성 모델 | 10-1, 10-2 | 근거·출처 표 | faster-whisper MIT, Supertonic OpenRAIL-M(2026-12-10 확인) |
| 설치 명령 | 각 장 페이지 | 03-2, 04-5, 06-1, 08-3, 08-5, 10, 11, 12-3, 13 | 페이지에 적힌 명령 그대로 |

## 실무 체크포인트

- [ ] 새 패키지를 설치하기 전에 해당 장의 '근거·출처'에서 확인 날짜를 본다
- [ ] 모델을 상업적으로 쓰거나 서비스에 넣기 전에 라이선스 파일을 직접 읽는다
- [ ] 버전이 달라 예제가 안 돌면 먼저 이 표의 버전과 비교한다(특히 `mcp` 2.x, `transformers` 5.x)

## 관련 페이지

- 90-2. 예제 코드 목록
- 90-3. 사양별 추천 모델·설정표
- 90-4. 용어집
- 17-1. 모델·도구·플랫폼 업데이트 노트
