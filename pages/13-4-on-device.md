<!--
**상태**: 🔵 검토 중
**분류**: 13. 띄우고 운영하기
**태그**: #운영 #동향
**작성일**: 2026-12-09
-->
> 📅 **최종 확인**: 2026-12-10

요즘 노트북과 휴대폰에는 CPU·GPU 말고도 AI 계산 전용 칩인 **NPU**가 들어갑니다. 애플 실리콘 맥은 CPU와 GPU가 메모리를 함께 씁니다. 이런 기기에서 J를 돌리면 전기를 덜 쓰고, 데이터가 기기 밖으로 나가지 않습니다. 이 페이지에서는 어떤 칩에서 어떤 도구를 쓰는지 공식 문서로 정리합니다. 이 책의 실습 컴퓨터에는 NPU·GPU가 없으므로, **코어 수를 1·2·4개로 줄여 작은 기기를 흉내 내고** 모델 크기와 양자화가 속도에 주는 영향을 직접 잽니다.

[TOC]

## 요약

- 애플 실리콘에서는 **llama.cpp(Metal)**나 애플의 **MLX**를, 윈도우·안드로이드의 NPU에서는 **ONNX Runtime의 실행 공급자(Execution Provider)**(퀄컴 QNN, 인텔 OpenVINO 등)를 씁니다. NPU는 대개 **양자화된 모델**만 받습니다.
- 코어 1개로 줄이면 0.6B Q8의 답 쓰기 속도가 51.2 → **16.8토큰/초**, 1.7B Q8은 23.4 → **7.2토큰/초**로 떨어졌습니다. 작은 기기에서는 **모델 크기가 먼저**입니다.
- 이 CPU에서는 Q4가 Q8보다 파일은 작지만 답 쓰기는 오히려 느렸습니다(4코어 34.9 vs 51.2토큰/초). '더 작게 양자화 = 더 빠름'이 늘 맞지는 않으니 **내 기기에서 재 보고** 고르세요.

![작은 기기에서 J를 돌려 보는 하린 — 만화](../assets/p13-4-comic-device.png)

## 개념: 기기별로 쓰는 도구

| 기기 | 계산 칩 | 이 책 기준으로 쓸 만한 도구 | 공식 문서에서 확인한 것 |
|---|---|---|---|
| 일반 노트북·데스크톱 | CPU(+GPU) | llama.cpp(3장) | CPU·Vulkan·CUDA 등 여러 빌드 방법 |
| 애플 실리콘 맥 | CPU·GPU(통합 메모리) | llama.cpp, MLX | llama.cpp: "On MacOS, Metal is enabled by default." / MLX: 애플 실리콘용 머신러닝 배열 프레임워크 |
| 윈도우 노트북(퀄컴 스냅드래곤) | NPU | ONNX Runtime + QNN | QNN의 HTP 백엔드가 "Offloads compute to NPU", "only supports quantized models" |
| 인텔 노트북 | CPU·GPU·NPU | OpenVINO(ONNX Runtime 또는 llama.cpp) | ONNX Runtime 실행 공급자 목록에 OpenVINO, llama.cpp 빌드 문서에 OpenVINO 항목 |
| 안드로이드·아이폰 | NPU·GPU | ONNX Runtime(NNAPI·CoreML), 기기 제조사 도구 | ONNX Runtime 문서에서 CoreML은 '미리 보기(preview)' 표시 |

- **NPU는 아직 도구마다 지원 범위가 다릅니다.** 같은 NPU라도 어떤 모델·연산을 받는지가 다르고, 대부분 양자화된 모델만 받습니다. 쓰기 전에 그 기기와 도구의 공식 문서에서 지원 모델을 확인하세요. 이 표는 2026-12-10에 공식 문서로 확인한 내용이고, 빠르게 바뀌므로 17장 업데이트 노트에서 갱신합니다.
- **이 책에서는 NPU·애플 실리콘 실습을 하지 않았습니다.** 아래 실험은 CPU 코어 수를 줄여 '느린 기기'를 흉내 낸 것이고, 실제 NPU의 속도를 보여 주지는 않습니다.

[[TIP("📐 공식 카드: 답 쓰기 속도와 메모리 읽기")]]

**① 말로** 답을 한 토큰 쓸 때마다 모델 가중치를 메모리에서 한 번씩 읽습니다. 그래서 답 쓰기 속도는 대략 '1초에 읽을 수 있는 양 ÷ 모델 파일 크기'를 넘지 못합니다. 모델이 작을수록 빠릅니다.

**② 식으로**

$$
\text{답 쓰기 속도(토큰/초)} \lesssim \frac{\text{1초에 메모리에서 읽는 양(바이트/초)}}{\text{모델 크기(바이트)}}
$$

**③ 숫자로** 4코어에서 0.6B Q8(610MB)은 51.2토큰/초, 1.7B Q8(1,749MB)은 23.4토큰/초였습니다. 크기는 $1749 / 610 \approx 2.9$배, 속도는 $51.2 / 23.4 \approx 2.2$배 차이입니다. 계산 자체에 드는 시간도 있어 정확히 비례하지는 않습니다.

**④ 코드로** `(n - 1) / (total - first)` — `code/13_on_device.py`

[[/TIP]]

## 코드

전체 코드는 `code/13_on_device.py`입니다. `n_threads` 로 쓸 코어 수를 정하고, 첫 토큰까지 시간(입력 읽기)과 그 뒤 답 쓰기 속도를 따로 잽니다.

```python
llm = Llama(model_path=str(j_models.path(name)), n_ctx=2048, n_threads=threads, n_threads_batch=threads, ...)
first = time_to(max_tokens=1)               # 첫 토큰까지 = 입력 읽기
out = llm.create_chat_completion(msgs, max_tokens=64, temperature=0)
tps = (n - 1) / (total - first)             # 첫 토큰 뒤의 답 쓰기 속도
```

## 실행 결과

```text
이 컴퓨터: CPU 4코어 (NPU·GPU 없음)

모델             파일 크기   코어  첫 토큰(초)  답 쓰기(토큰/초)
qwen3-0.6b-q4       378MB     1       0.25          12.6
qwen3-0.6b-q4       378MB     2       0.14          21.8
qwen3-0.6b-q4       378MB     4       0.11          34.9
qwen3-0.6b-q8       610MB     1       0.26          16.8
qwen3-0.6b-q8       610MB     2       0.14          29.3
qwen3-0.6b-q8       610MB     4       0.09          51.2
qwen3-1.7b-q8      1749MB     1       0.57           7.2
qwen3-1.7b-q8      1749MB     2       0.31          13.7
qwen3-1.7b-q8      1749MB     4       0.17          23.4

이 실행에서 가장 많이 쓴 메모리: 4040MB
```

![코어 수와 모델에 따른 답 쓰기 속도](../assets/p13-4-chart-threads.png)

## 해석과 주의점

- **코어 수에 거의 비례**: 0.6B Q8은 1·2·4코어에서 16.8 → 29.3 → 51.2토큰/초였습니다. 휴대폰처럼 쓸 수 있는 코어가 적거나 전력을 아껴야 하는 기기에서는 속도가 크게 떨어집니다. 코어 1개일 때 1.7B는 7.2토큰/초로, 200토큰짜리 답에 30초 가까이 걸립니다.
- **Q4가 늘 빠르지는 않습니다**: Q4는 파일이 38% 작지만, 이 CPU에서는 답 쓰기가 Q8보다 느렸습니다. 4비트 값을 계산할 수 있는 형태로 풀어내는 데 시간이 더 들기 때문으로 보입니다(추정). 메모리가 모자라면 Q4, 메모리가 넉넉하면 Q8이 나을 수 있습니다. 03-2에서 본 품질 차이와 함께 고르세요.
- **메모리**: 세 모델을 차례로 불러온 이 실행에서 가장 많이 쓴 메모리는 4,040MB였습니다. 휴대폰·작은 기기에서는 모델 파일 크기에 대화 길이만큼의 KV 캐시(13-3)가 더해진다는 점을 기억하세요.
- **온디바이스의 장점은 속도만이 아닙니다**: 데이터가 기기 밖으로 나가지 않고, 인터넷이 없어도 동작합니다. 그래서 J의 호출어(10-3)나 짧은 명령처럼 **작고 자주 쓰는 일은 기기에서**, 긴 글 작성은 PC·서버에서 하는 식으로 나누는 것이 현실적입니다(05-2).

## 공감 예시

하린은 출장 중 비행기 안에서도 J에게 메모 정리를 맡기고 싶었습니다. 노트북 배터리를 아끼려고 코어를 줄여 보니 1.7B는 답이 너무 느렸고, 0.6B는 쓸 만했습니다. 하린은 비행기 모드일 때는 0.6B, 전원을 꽂았을 때는 1.7B를 쓰도록 J의 설정을 나눴습니다.

## 관련 페이지

- 03-2. 🔥 양자화와 GGUF: 큰 모델을 작은 컴퓨터에
- 05-2. 🔥 하이브리드 라우팅: 로컬과 클라우드 나누기
- 13-3. 🔥 속도 높이기: KV 캐시·프롬프트 캐시·추측 디코딩
- 17-1. 모델·도구·플랫폼 업데이트 노트

<!-- crosslinks:start -->
[[TIP("📚 시리즈 함께 보기")]]

- 『AI 300% 활용법』 [09-6. AI를 위한 GPU와 CPU — GPU 종류별 성능 (2026년 12월)](https://wikidocs.net/507410) — GPU·CPU 종류별 성능을 비교해 장비 고르기

[[/TIP]]
<!-- crosslinks:end -->

## 근거·출처

| 구분 | 출처 | 비고 |
|---|---|---|
| 문서 | [llama.cpp — docs/build.md](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md) | "On MacOS, Metal is enabled by default.", 빌드 항목 CPU·BLAS·Metal·SYCL·CUDA·Vulkan·CANN·OpenCL·OpenVINO·Hexagon 등, 2026-12-10 확인 |
| 문서 | [MLX](https://github.com/ml-explore/mlx) | "an array framework for machine learning on Apple silicon", 2026-12-10 확인 |
| 문서 | [ONNX Runtime — Execution Providers](https://onnxruntime.ai/docs/execution-providers/) | OpenVINO·DirectML·QNN·NNAPI·CoreML(preview) 등, 2026-12-10 확인 |
| 문서 | [ONNX Runtime — QNN Execution Provider](https://onnxruntime.ai/docs/execution-providers/QNN-ExecutionProvider.html) | HTP 백엔드 "Offloads compute to NPU", "only supports quantized models", 2026-12-10 확인 |
| 예제 | `code/13_on_device.py` | 2026-12-10 실행, llama-cpp-python 0.3.38, CPU 4코어 |
