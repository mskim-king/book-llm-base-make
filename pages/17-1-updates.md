<!--
**상태**: 🔵 검토 중
**분류**: 17. 최신 동향
**태그**: #동향
**작성일**: 2026-12-09
-->
> 📅 **최종 확인**: 2026-12-10

모델·도구·플랫폼 정보는 몇 달만 지나도 바뀝니다. 이 페이지는 책 본문에 담기 어려운 **빠르게 바뀌는 정보**를 확인한 날짜와 함께 모아 두는 노트입니다. 새 정보가 나오면 이 페이지를 고치고, 맨 아래 '갱신 기록'에 한 줄을 더합니다. 첫 주제는 이 책의 클라우드 쪽(5장)에서 쓰는 **업스테이지 Solar 계열의 성능**입니다.

[TOC]

## 요약

- 2026-12-10 기준 Solar 계열은 **API 모델 2개**(Solar Pro 4, Solar Mini 4.5)와 **공개 가중치 모델 2개**(Solar Open 100B, Solar Open 2)입니다. 공개 모델은 GPU 여러 장이 필요해 이 책의 CPU 실습 범위를 넘습니다.
- 업스테이지 발표 자료 기준으로 한국어 전문 벤치마크(KMMLU-Pro, KBL 법률, KorMedMCQA 의료)는 Solar Open 100B → Open 2·Pro 4·Mini 4.5로 오면서 **8~15점** 올랐습니다. 다만 대부분 **업스테이지가 직접 잰 값**입니다.
- 제3자 측정(Artificial Analysis Intelligence Index)에서는 **Mini 4.5가 24점, Pro 4가 14점**으로 작은 모델이 더 높게 나왔습니다. 측정 기관·시기·지수 버전에 따라 순위가 달라지므로, 숫자는 **출처와 날짜를 함께** 읽어야 합니다.

![벤치마크 숫자를 읽는 하린과 민호 — 대화](../assets/p17-1-chat-bench.png)

## 기록 원칙

| 원칙 | 내용 |
|---|---|
| 1차 출처 우선 | 만든 곳의 모델 카드·기술 보고서·공식 블로그·공식 문서를 먼저 씁니다 |
| 제3자 비교는 따로 | 독립 기관의 측정값은 '제3자 비교'로 나눠 적고, 측정 날짜를 남깁니다 |
| 직접 잰 값과 구분 | 이 책이 직접 실행한 결과가 아니면 실행 결과처럼 쓰지 않습니다. Solar API는 이 책에서 키 없이 실행해 **직접 측정한 값이 아직 없습니다** |
| 바뀌면 덮어쓰지 않고 기록 | 값이 바뀌면 표를 고치고, '갱신 기록'에 무엇이 왜 바뀌었는지 남깁니다 |

## Solar 성능 노트

### 계보와 현재 모델

![Solar 계열 계보](../assets/p17-1-timeline-solar.png)

| 모델 | 공개 | 형태 | 크기(전체/활성) | 문맥 길이 | 라이선스·이용 |
|---|---|---|---|---|---|
| SOLAR 10.7B | 2023-12 논문 | 공개 가중치 | 10.7B (dense) | 4K | Instruct 판은 CC-BY-NC-4.0(비상업) |
| Solar Open 100B | 2026-01 기술 보고서 | 공개 가중치 | 102.6B / 12B (MoE) | 128K | Upstage Solar License, 최소 A100 80GB × 4 |
| Solar Open 2 | 2026-07-22 | 공개 가중치 | 250B / 15B (MoE) | 1M | Upstage Solar License, 최소 H200 × 4 |
| Solar Pro 4 | 2026-08-06 | API | 공개 안 함 | 512K (출력 128K) | 유료 API, 입력을 학습에 쓰지 않음 |
| Solar Mini 4.5 | 2026-12-03 | API | 34B / 3B (MoE) | 512K (출력 128K) | 유료 API, 입력을 학습에 쓰지 않음 |

업스테이지는 블로그에서 두 주력 모델의 쓰임을 이렇게 나눕니다. **Solar Open 2는 내 장비에 직접 올리는 범용 공개 모델**, **Solar Pro 4는 여러 문서·도구 호출을 오가는 긴 에이전트 작업을 API로 맡기는 모델**입니다. Solar Mini 4.5는 속도와 비용이 중요한 에이전트 작업용 작은 모델로 소개됩니다.

### 한국어 벤치마크 (업스테이지 발표)

| 벤치마크 | 무엇을 보나 | Open 100B | Open 2 | Pro 4 | Mini 4.5 |
|---|---|---|---|---|---|
| KMMLU-Pro | 한국어 전문 지식 | 64.0 | 78.4 | 79.2 | 75.8 |
| KBL | 한국 법률 | 65.5 | 75.5 | 77.5 | 78.5 |
| KorMedMCQA | 한국 의료 | 84.4 | 93.0 | 93.2 | 92.3 |
| KBank-MMLU† | 금융(업스테이지 자체) | 65.5 | 80.8 | – | 78.5 |
| Ko-GDPval† | 한국어 사무 업무(업스테이지 자체) | 3.4 | 86.8 | 87.3 | 94.0 |

출처: Open 100B·Open 2 열은 Solar Open 2 모델 카드, Pro 4 열은 Solar Pro 4 발표 블로그, Mini 4.5 열은 Solar Mini 4.5 기술 블로그(2026-12-08)입니다. † 업스테이지 자체(in-house) 벤치마크입니다. Pro 4 블로그는 별표(*) 붙은 항목을 "같은 내부 평가 환경에서 잰 값"이라고 밝혔습니다.

![한국어 벤치마크 비교](../assets/p17-1-chart-korean.png)

### 에이전트·긴 문서 벤치마크 (업스테이지 발표)

| 벤치마크 | 무엇을 보나 | Open 2 | Pro 4 | 차이 |
|---|---|---|---|---|
| Terminal-Bench v2.1 | 터미널에서 여러 단계 작업 끝내기 | 43.2 | 57.0 | +13.8 |
| BrowseComp* | 웹 조사 | 37.3 | 49.2 | +11.9 |
| GDPval-AA v2 | 업무 결과물 | 31.4 | 38.8 | +7.4 |
| τ³-Banking | 여러 차례 도구 호출 대화 | 18.1 | 23.0 | +4.9 |
| AA-LCR | 약 10만 토큰 문서들을 함께 읽고 추론 | 62.7 | 71.0 | +8.3 |
| GPQA Diamond | 대학원 수준 과학 | 85.6 | 89.0 | +3.4 |
| MMLU-Pro* | 영어 전문 지식 | 86.2 | 86.3 | +0.1 |

출처: Solar Pro 4 발표 블로그의 비교표. 블로그는 Terminal-Bench·τ³-Banking·AA-LCR 값을 "2026년 8월 기준 Artificial Analysis 점수"라고 적었습니다. 업스테이지는 이 표를 두고 "에이전트 작업에서 차이가 크고, 지식·수학·코딩은 비슷하다"고 정리합니다.

Solar Mini 4.5 기술 블로그는 비슷한 크기의 모델(Qwen4 35B-A3B, Inkling 2 Mini 등)과 26개 벤치마크를 비교해 **18개에서 가장 높았다**고 밝혔습니다. 예를 들어 Terminal-Bench 2.1 82.4, OfficeQA Pro 69.9, GPQA-Diamond 88.1입니다. 같은 표에서 SWE Bench V2 Pro hard(80.4 vs 84.3)나 Terminal-Bench 4.1(11.6 vs 21.2)은 비교 모델보다 낮았습니다. Terminal-Bench는 버전마다 문제가 달라서, 같은 이름이라도 버전이 다르면 점수를 비교할 수 없습니다.

### 제3자 비교 (Artificial Analysis, 2026-12-10 확인)

| 모델 | Intelligence Index | 출력 속도 | 첫 답 토큰까지 | 정가(입력/출력, 1M 토큰) |
|---|---|---|---|---|
| Solar Pro 4 | 14 (가격대 중앙값 23보다 낮음) | 155 tok/s | 22.38초 | $0.30 / $1.20 |
| Solar Mini 4.5 | 24 (가격대 중앙값 23보다 높음) | 284 tok/s | 16.39초 | $0.10 / $0.40 |

Artificial Analysis는 여러 회사 모델을 같은 방법으로 재는 독립 기관입니다. Intelligence Index v5.0.2는 에이전트·도구 사용 중심의 평가 9개를 묶은 지수입니다. 속도는 최근 며칠 측정값이라 **들어갈 때마다 바뀝니다**. Mini 4.5 블로그가 밝힌 이 지수(24.45)와 Artificial Analysis 페이지의 값(24)은 맞았습니다. Pro 4 블로그의 AA-LCR 71은 위 표의 지수와 다른 개별 항목입니다.

### 숫자를 읽을 때 주의할 점

- **같은 모델도 출처마다 점수가 다릅니다**: Solar Open 100B의 GPQA-Diamond는 자기 모델 카드에서 68.1, Solar Open 2 모델 카드에서 66.2입니다. Solar Open 2의 LiveCodeBench는 모델 카드(v6)에서 92.4, Pro 4 블로그에서 87.0입니다. 평가 버전·설정이 다르기 때문으로 보입니다(추정). 비교할 때는 **같은 표 안의 숫자끼리만** 비교합니다.
- **자체 벤치마크는 참고용**: Ko-GDPval·KBank-MMLU처럼 만든 회사가 직접 만든 시험은 그 회사 모델의 강점을 잘 보여 주지만, 다른 회사가 다시 재 보기 어렵습니다. Solar Open 100B의 Ko-GDPval 3.4처럼 극단적인 값도 있습니다.
- **에이전트 점수 ≠ 내 일의 점수**: 벤치마크는 시험 문제입니다. 하린의 일(회의 메모, 일정, 영수증)에 맞는지는 14장처럼 **내 평가 세트**로 확인해야 합니다.
- **가격은 할인 중일 수 있음**: 2026-12-10 기준 Upstage 콘솔은 Pro 4에 할인가($0.15/$0.60), Mini 4.5에 90% 할인(12월 15일 UTC까지)을 표시합니다. 할인이 끝나면 정가로 돌아가므로 비용 계산(13-5)에는 정가를 씁니다.
- **기여 모드(contributor) 버전은 데이터 정책이 다름**: `solar-pro-4-contributor`는 70% 싼 대신 요청·응답을 1년 동안 저장하고 학습에 씁니다. 일반 `solar-pro-4`는 입력을 저장·학습에 쓰지 않는다고 안내합니다. 개인 비서에 쓸 때는 **어느 버전인지** 먼저 확인합니다.

[[TIP("이 노트를 갱신하는 방법")]]

1. 새 모델이나 새 발표가 나오면 1차 출처(모델 카드·기술 보고서·공식 블로그·콘솔 문서)를 먼저 확인합니다.
2. 위 표에 새 열이나 새 줄을 더하고, 표 아래 '출처' 문장과 맨 아래 '근거·출처' 표에 링크와 확인 날짜를 남깁니다.
3. 이전 값은 지우기 전에 '갱신 기록'에 "무엇이 바뀌었는지"를 적습니다.
4. 차트 숫자는 `tools/diagrams.yaml` 의 `p17-1-chart-korean.png` 항목을 고친 뒤 `python tools/build_diagrams.py p17-1` 로 다시 만듭니다.
5. 이 책에서 API 키로 직접 재 본 결과가 생기면 '이 책의 측정'으로 따로 표를 만들고, 실행한 코드와 날짜를 함께 남깁니다.

[[/TIP]]

## 갱신 기록

| 날짜 | 주제 | 바뀐 것 |
|---|---|---|
| 2026-12-10 | Solar 성능 | 첫 기록: 계보 5개 모델, 업스테이지 발표 한국어·에이전트 벤치마크, Artificial Analysis 지수·속도, 가격·기여 모드 |

## 관련 페이지

- 05-2. 🔥 하이브리드 라우팅: 로컬과 클라우드 나누기
- 13-5. 비용 계산: 전기·장비·API 비용 비교
- 14-1. 평가 세트 만들기: 정답·근거·'모름' 질문
- 03-1. 오픈 모델 지도: 크기·라이선스·한국어·문맥 길이

## 근거·출처

| 구분 | 출처 | 비고 |
|---|---|---|
| 공식 문서 | [Upstage — Solar Pro 4](https://console.upstage.ai/docs/models/solar-pro-4) | 2026-08-06 출시, 512K·출력 128K, 파라미터 비공개, 정가 $0.30/$1.20, 기여 모드 1년 저장 (2026-12-10 확인) |
| 공식 문서 | [Upstage — Solar Mini 4.5](https://console.upstage.ai/docs/models/solar-mini-4-5) | 2026-12-03 출시, 34B/3B 활성, 512K, 정가 $0.10/$0.40, 90% 할인 표시 (2026-12-10 확인) |
| 공식 블로그 | [Solar Pro 4](https://www.upstage.ai/blog/en/solar-pro-4) | Open 2 vs Pro 4 비교표, "Scores from Artificial Analysis … as of August 2026" (2026-12-10 확인) |
| 공식 블로그 | [Inside Solar Mini 4.5](https://www.upstage.ai/blog/en/solar-mini-4-5-tech-blog) | 2026-12-08, 26개 벤치마크 비교표, "18 of 26", AAII v5.0.2 24.45 (2026-12-10 확인) |
| 공식 블로그 | [Solar Open 2](https://www.upstage.ai/blog/en/solar-open-2) | 2026-07-22 공개, 양자화하면 H200 2장에서 실행 (2026-12-10 확인) |
| 모델 카드 | [upstage/Solar-Open2-250B](https://huggingface.co/upstage/Solar-Open2-250B) | 250B/15B, 1M 문맥, 영어·한국어 벤치마크 표, 최소 H200 × 4 (2026-12-10 확인) |
| 모델 카드 | [upstage/Solar-Open-100B](https://huggingface.co/upstage/Solar-Open-100B) | 102.6B/12B, 128K, 19.7T 토큰, 한국어·영어 벤치마크 표, 최소 A100 80GB × 4 (2026-12-10 확인) |
| 기술 보고서 | [Solar Open 2 Technical Report (arXiv 2607.20062)](https://arxiv.org/abs/2607.20062) | 2026-07-22 제출 |
| 기술 보고서 | [Solar Open Technical Report (arXiv 2601.07022)](https://arxiv.org/abs/2601.07022) | 2026-01-11 제출 |
| 논문 | [SOLAR 10.7B (arXiv 2312.15166)](https://arxiv.org/abs/2312.15166) | 2023-12-23 제출, 깊이 확장(Depth Up-Scaling) |
| 모델 카드 | [upstage/SOLAR-10.7B-Instruct-v1.0](https://huggingface.co/upstage/SOLAR-10.7B-Instruct-v1.0) | license: cc-by-nc-4.0 (2026-12-10 확인) |
| 제3자 비교 | [Artificial Analysis — Solar Pro 4](https://artificialanalysis.ai/models/solar-pro-4) · [Solar Mini 4.5](https://artificialanalysis.ai/models/solar-mini-4-5) | Intelligence Index 14·24, 출력 속도 155·284 tok/s, 첫 답 토큰 22.38·16.39초 (2026-12-10 확인, 수시로 바뀜) |
