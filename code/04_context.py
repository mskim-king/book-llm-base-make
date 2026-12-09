"""04-2. 대화 기록과 맥락 창 — 대화가 길어져 맥락 창(n_ctx)을 넘으면 어떻게 되는지 보고, 네 가지 방법을 비교합니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   (qwen3-1.7b-q8, 약 1.8GB)
A. 기록을 전부 보내기  B. 최근 대화만 남기기  C. 최근 대화 + 메모(설명 없이)  D. 최근 대화 + 메모(출처를 밝혀서)
"""
from j_models import load

N_CTX = 1024          # 일부러 작게 잡아 넘치는 상황을 빨리 만듭니다
MAX_TOKENS = 120      # 답을 쓸 자리로 남겨 둘 토큰 수
SYSTEM = "너는 하린의 개인 비서 J다. 합니다체로 짧게 답한다. 대화에서 들은 적 없는 사실은 지어내지 말고 모른다고 말한다."

llm = load("qwen3-1.7b-q8", n_ctx=N_CTX)


def n_tokens(messages) -> int:
    """Qwen3 대화 템플릿(<|im_start|>역할 … <|im_end|>) 모양으로 이어 붙인 뒤 토큰 수를 셉니다."""
    text = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages) + "<|im_start|>assistant\n"
    return len(llm.tokenize(text.encode("utf-8"), add_bos=False, special=True))


def trim(messages, budget: int):
    """시스템 메시지는 지키고, 오래된 대화부터 한 쌍(질문+답)씩 버립니다."""
    system, rest = messages[:1], messages[1:]
    while rest and n_tokens(system + rest) > budget:
        rest = rest[2:]
    return system + rest


def ask(messages):
    r = llm.create_chat_completion(messages=messages, temperature=0, max_tokens=MAX_TOKENS)
    return " ".join(r["choices"][0]["message"]["content"].split("</think>")[-1].split())


# 1) 첫 대화에서 기억해야 할 사실을 말하고, 이어서 다른 이야기를 여러 번 나눕니다(답은 미리 적어 둔 문장).
history = [{"role": "system", "content": SYSTEM},
           {"role": "user", "content": "기억해 둬. 내 차 번호는 12가 3456이고, 주차는 지하 2층 B구역에 했어. /no_think"},
           {"role": "assistant", "content": "네, 차 번호 12가 3456, 지하 2층 B구역으로 기억하겠습니다."}]
topics = ["점심 메뉴", "주말 날씨", "운동 계획", "읽을 책", "회의 준비", "여행지", "저녁 장보기", "공부 방법", "보고서 제목", "선물 고르기"]
for t in topics:
    history.append({"role": "user", "content": f"{t}에 대해 생각나는 대로 세 가지만 말해 줘. /no_think"})
    history.append({"role": "assistant", "content": f"{t}에 대해 말씀드리겠습니다. 첫째, 상황에 맞게 고르는 것이 좋습니다. "
                                                     f"둘째, 시간과 비용을 함께 따져 보시면 좋습니다. 셋째, 지난번 경험을 떠올려 보시면 도움이 됩니다."})
question = {"role": "user", "content": "내 차 번호랑 주차 위치가 뭐였지? /no_think"}

budget = N_CTX - MAX_TOKENS
print(f"맥락 창 {N_CTX}토큰 = 기록에 쓸 예산 {budget} + 답 자리 {MAX_TOKENS}")
print(f"지금까지 대화: {len(history) - 1}개 메시지, {n_tokens(history + [question])}토큰\n")

# A. 전부 보내기
print("A. 기록을 전부 보내기")
try:
    print("   →", ask(history + [question]))
except ValueError as e:
    print("   → 오류:", e)

# B. 최근 대화만 남기기
msgs = trim(history + [question], budget)
print(f"\nB. 최근 대화만 남기기 ({len(msgs) - 1}개 메시지, {n_tokens(msgs)}토큰)")
print("   첫 사실이 남아 있나?", any("3456" in m["content"] for m in msgs))
print("   →", ask(msgs))

# C. 최근 대화 + 메모: 시스템 메시지 끝에 사실만 붙임
def with_memo(system: str, label: str):
    msgs = trim([{"role": "system", "content": system}] + history[1:] + [question], budget)
    print(f"\n{label} ({len(msgs) - 1}개 메시지, {n_tokens(msgs)}토큰)")
    print("   →", ask(msgs))


with_memo(SYSTEM + "\n[기억 메모] 차 번호: 12가 3456 / 주차: 지하 2층 B구역", "C. 최근 대화 + 메모(설명 없이)")

# D. 메모가 어디서 온 사실인지, 언제 쓰는지 밝힘
with_memo(SYSTEM + "\n\n[기억 메모] 아래는 하린이 예전 대화에서 직접 알려 준 사실이다. 질문을 받으면 이 메모를 근거로 답한다.\n"
                   "- 차 번호: 12가 3456\n- 주차 위치: 지하 2층 B구역", "D. 최근 대화 + 메모(출처를 밝혀서)")
