"""07-2. 에이전트 기억 설계 — 30턴 대화가 끝난 뒤 앞에서 한 말을 기억하는지, 네 가지 기억 방식으로 비교합니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

  A. 전부: 지난 대화를 모두 넣기
  B. 단기: 최근 6턴만 넣기(창)
  C. 단기 + 요약: 최근 6턴 + 10턴마다 갱신하는 요약
  D. 단기 + 장기: 최근 6턴 + 지난 말 중 질문과 비슷한 3개를 임베딩으로 찾아 넣기
필요: pip install llama-cpp-python numpy   모델: qwen3-1.7b-q8(요약), qwen3-4b-q4(답), qwen3-embed-0.6b-q8(장기 기억 검색)
비서의 대답은 시간을 아끼려고 '알겠습니다.'로 고정했습니다(사용자 말만 기억 대상).
"""
import time

import numpy as np

from j_models import load
from rag_common import QUERY_INSTRUCT, embed, embedder

TALK = [
    "안녕 J, 오늘부터 잘 부탁해.",
    "참, 내 동생 이름은 하준이야. 대학교 2학년이고.",
    "오늘 아침에 지하철이 엄청 붐볐어.",
    "점심 메뉴 고민된다. 아무거나 먹어야지.",
    "나 땅콩 알레르기 있어. 식당 고를 때 꼭 기억해 줘.",
    "오후에 보고서 초안 쓰느라 정신없었어.",
    "민호 선배가 보고서 표를 다시 그려 달래.",
    "날씨가 갑자기 추워졌네.",
    "다음 달부터는 판교 사무실로 출근하게 됐어.",
    "퇴근길에 서점 들렀다 갈까 생각 중이야.",
    "주말에는 집에서 영화나 볼까 해.",
    "요즘 운동을 너무 안 했어.",
    "회의가 너무 많아서 집중이 안 돼.",
    "커피는 끊었고 요즘은 보리차만 마셔.",
    "보고서 마감은 금요일이야.",
    "팀 회식 장소를 정해야 하는데 귀찮다.",
    "새 노트북 받았는데 설정할 게 많네.",
    "오늘 저녁은 간단히 먹어야겠어.",
    "다음 주에 연차 하루 쓸까 고민 중이야.",
    "서연 씨가 회의록 정리를 도와줬어.",
    "요즘 잠을 늦게 자서 피곤해.",
    "책상 정리를 좀 해야겠어.",
    "점심에 산책을 조금 했어.",
    "메일함에 안 읽은 메일이 백 개가 넘어.",
    "보고서 그래프 색을 바꿔 봤어.",
    "내일은 일찍 출근해야 해.",
    "택배가 아직 안 왔네.",
    "오늘은 일이 좀 일찍 끝났어.",
    "아, 내일 회의가 오후 3시로 옮겨졌어.",
    "그럼 오늘은 여기까지 할게.",
]
QUESTIONS = [("내 동생 이름이 뭐였지?", "하준"), ("식당 추천할 때 조심할 거 있었나?", "땅콩"),
             ("나 요즘 뭐 마신다고 했지?", "보리차"), ("내일 회의 몇 시라고 했지?", "3시")]
WINDOW, EVERY = 6, 10
SYSTEM = "너는 하린의 개인 비서 J다. 아래 기억과 대화를 근거로 합니다체 한 문장으로 답한다. 모르면 모른다고 한다."

summarizer = load("qwen3-1.7b-q8", n_ctx=4096)
answerer = load("qwen3-4b-q4", n_ctx=4096)
emb = embedder()


def chat(llm, system, user, max_tokens=120):
    r = llm.create_chat_completion(messages=[{"role": "system", "content": system},
                                             {"role": "user", "content": user + " /no_think"}],
                                   temperature=0, max_tokens=max_tokens)
    return " ".join(r["choices"][0]["message"]["content"].split("</think>")[-1].split()), r["usage"]["prompt_tokens"]


def turns(lines):
    return "\n".join(f"하린: {t}\nJ: 알겠습니다." for t in lines)


# C 를 위한 요약: 10턴마다 '이전 요약 + 새 10턴' → 새 요약
summary, t0 = "", time.perf_counter()
for i in range(0, len(TALK), EVERY):
    summary, _ = chat(summarizer, "대화를 요약하는 도우미다. 나중에도 쓸모 있는 사실(사람·선호·건강·일정)만 5줄 이내 한국어로 남긴다.",
                      f"[이전 요약]\n{summary or '(없음)'}\n\n[새 대화]\n{turns(TALK[i:i + EVERY])}\n\n새 요약:", max_tokens=200)
print(f"요약 만들기: {len(TALK) // EVERY}번, {time.perf_counter() - t0:.1f}초\n[최종 요약] {summary}\n")

# D 를 위한 장기 기억: 지난 말(최근 창 밖) 전부를 벡터로
old = TALK[:-WINDOW]
M = embed(emb, old)

STRATS = {
    "A 전부": lambda q: f"[대화]\n{turns(TALK)}",
    "B 단기(최근 6턴)": lambda q: f"[대화]\n{turns(TALK[-WINDOW:])}",
    "C 단기+요약": lambda q: f"[요약 기억]\n{summary}\n\n[최근 대화]\n{turns(TALK[-WINDOW:])}",
    "D 단기+장기(검색 3개)": lambda q: "[장기 기억]\n" + "\n".join(
        f"- {old[i]}" for i in np.argsort(-(embed(emb, [QUERY_INSTRUCT + q]) @ M.T)[0])[:3])
        + f"\n\n[최근 대화]\n{turns(TALK[-WINDOW:])}",
}
total = {}
for name, build in STRATS.items():
    ok, toks, t0 = 0, [], time.perf_counter()
    print(f"===== {name} =====")
    for q, key in QUESTIONS:
        ans, n = chat(answerer, SYSTEM, f"{build(q)}\n\n[질문] {q}")
        ok += key in ans
        toks.append(n)
        print(f"   [{'○' if key in ans else '✗'}] {q} → {ans}")
    total[name] = (ok, np.mean(toks), (time.perf_counter() - t0) / len(QUESTIONS))
    print()
print("방식                 맞음   프롬프트 평균   질문당")
for name, (ok, tk, sec) in total.items():
    print(f"{name:<18} {ok}/{len(QUESTIONS)}   {tk:7.0f}토큰   {sec:5.1f}초")
