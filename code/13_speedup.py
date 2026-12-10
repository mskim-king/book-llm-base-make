"""13-3. 속도 높이기 — KV 캐시 · 프롬프트(접두) 캐시 · 추측 디코딩을 CPU 에서 직접 재 보기
# ci: skip (모델 파일이 필요하고 몇 분 걸리므로 CI 에서는 건너뜀)

1) KV 캐시     : transformers 로 같은 답을 use_cache=True/False 로 만들어 시간 비교 (Qwen3-0.6B)
2) 프롬프트 캐시: 긴 시스템 프롬프트(J 의 규칙 + 이번 주 일정)를 두고 질문만 바꿀 때 첫 토큰까지 시간 (llama.cpp, Qwen3-1.7B Q8)
3) 추측 디코딩  : 입력을 많이 베끼는 일(문서 고쳐 쓰기)에서 프롬프트 조회 방식(prompt lookup)으로 초안을 만들어 검증
"""
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def section1():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.manual_seed(0)
    path = ROOT / "models" / "hf" / "Qwen3-0.6B"
    tok = AutoTokenizer.from_pretrained(path)
    model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.float32).eval()
    msgs = [{"role": "user", "content": "회의를 짧게 끝내는 요령을 자세히 알려 줘."}]
    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, enable_thinking=False, return_tensors="pt", return_dict=True)
    print("[1] KV 캐시 (Qwen3-0.6B, transformers, 답 128토큰 고정)")
    outs = {}
    for use in (True, False):
        t = time.perf_counter()
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=128, min_new_tokens=128, do_sample=False, use_cache=use)
        took = time.perf_counter() - t
        outs[use] = out[0, ids["input_ids"].shape[1]:]
        print(f"  use_cache={str(use):<5}: {took:5.1f}초 · 초당 {128 / took:5.1f}토큰")
    print("  두 답이 같은가:", bool((outs[True] == outs[False]).all()))


SYSTEM = (
    "당신은 J입니다. 사용자의 일정을 관리하는 비서입니다. 규칙: 1) 존댓말 2) 모르면 확인 필요라고 말하기 "
    "3) 날짜는 YYYY-MM-DD (요일) 4) 답은 세 문장 이내.\n이번 주 일정:\n"
    + "\n".join(f"- 2026-12-{d:02d} {h:02d}:00 {t} (참석: {p})"
                for d in range(7, 14) for h, t, p in [(9, "팀 아침 회의", "민호, 지훈"), (11, "고객사 통화", "서연"),
                                                    (14, "기획 검토", "도윤, 수아"), (16, "보고서 마감 확인", "예준")])
    + "\n자주 쓰는 장소: 3층 큰 회의실, 5층 작은 회의실, 온라인(화상).\n" * 3
)
QS = ["목요일 오후 일정 알려 줘.", "고객사 통화는 언제야?", "금요일에 비어 있는 시간 있어?", "지훈이 들어가는 회의는?"]


def section2():
    from llama_cpp import Llama
    llm = Llama(model_path=str(ROOT / "models" / "Qwen3-1.7B-Q8_0.gguf"), n_ctx=4096, n_threads=os.cpu_count(),
                verbose=False, seed=42)
    n_sys = len(llm.tokenize(SYSTEM.encode()))
    print(f"\n[2] 프롬프트 캐시 (Qwen3-1.7B Q8, 시스템 프롬프트 {n_sys}토큰 + 질문, 첫 토큰까지 시간)")

    def first_token(q):
        t = time.perf_counter()
        llm.create_chat_completion([{"role": "system", "content": SYSTEM}, {"role": "user", "content": q + " /no_think"}],
                                   max_tokens=1, temperature=0)
        return time.perf_counter() - t

    cold = []
    for q in QS:
        llm.reset()                       # 캐시를 비우고 처음부터 계산
        cold.append(first_token(q))
    llm.reset()
    first_token("안녕")                   # 다른 질문으로 시스템 프롬프트를 한 번 계산해 둠
    warm = [first_token(q) for q in QS]   # 앞부분(시스템 프롬프트)이 같으므로 이어서 계산
    for q, c, w in zip(QS, cold, warm):
        print(f"  {q:<18} 캐시 없음 {c:5.2f}초 → 캐시 있음 {w:5.2f}초")
    print(f"  평균: {sum(cold) / len(cold):.2f}초 → {sum(warm) / len(warm):.2f}초 ({sum(cold) / sum(warm):.1f}배 빠름)")


DOC = (
    "주간 회의록\n일시: 2026-12-10 (목) 10:00\n참석: 민호, 지훈, 서연, 도윤\n"
    "1. 고객사 미팅 준비: 서연이 발표 자료 초안을 금요일까지 공유하기로 함. 도윤은 견적서를 확인함.\n"
    "2. 보고서 마감: 다음 주 화요일까지 각자 맡은 장을 정리해서 지훈에게 보내기로 함.\n"
    "3. 신입 교육: 민호가 다음 주 수요일 오후에 1시간 동안 사내 도구 사용법을 안내하기로 함.\n"
    "4. 기타: 다음 회의는 2026-12-17 (목) 10:00, 3층 큰 회의실.\n"
)
TASK = ("[회의록]\n" + DOC + "\n[할 일] 위 회의록을 다시 적되, 날짜 '2026-12-10'은 '2026년 12월 10일'로, "
        "'2026-12-17'은 '2026년 12월 17일'로 바꿔. 나머지는 그대로. /no_think")   # 지시를 문서 뒤에 둬야 1.7B 가 따랐음
EXPECT = DOC.replace("2026-12-10", "2026년 12월 10일").replace("2026-12-17", "2026년 12월 17일")


def section3():
    from llama_cpp import Llama
    from llama_cpp.llama_speculative import LlamaPromptLookupDecoding
    print("\n[3] 추측 디코딩 (Qwen3-1.7B Q8, 회의록 날짜만 고쳐 쓰기, 프롬프트 조회 방식으로 초안 10토큰)")
    res = {}
    for name, draft in [("보통 디코딩", None), ("추측 디코딩", LlamaPromptLookupDecoding(num_pred_tokens=10))]:
        # n_batch=n_ctx: llama-cpp-python 0.3.38 은 초안 토큰 기록용 버퍼를 n_batch(기본 512) 크기로 잡아서,
        # 프롬프트+답이 512토큰을 넘으면 추측 디코딩이 멈춥니다(이 책에서 겪은 문제). 두 방식 모두 같은 값으로 맞춤.
        llm = Llama(model_path=str(ROOT / "models" / "Qwen3-1.7B-Q8_0.gguf"), n_ctx=4096, n_batch=4096,
                    n_threads=os.cpu_count(), verbose=False, seed=42, draft_model=draft)
        llm.create_chat_completion([{"role": "user", "content": "안녕 /no_think"}], max_tokens=4)   # 예열
        llm.reset()
        t = time.perf_counter()
        out = llm.create_chat_completion([{"role": "user", "content": TASK}], max_tokens=400, temperature=0)
        took = time.perf_counter() - t
        n = out["usage"]["completion_tokens"]
        res[name] = out["choices"][0]["message"]["content"]
        print(f"  {name}: {n}토큰 · {took:5.1f}초 · 초당 {n / took:5.1f}토큰")
        del llm
    print("  두 답이 같은가:", res["보통 디코딩"] == res["추측 디코딩"])
    clean = res["추측 디코딩"].replace("<think>", "").replace("</think>", "").strip()
    body = clean.removeprefix("[회의록]").strip()
    print("  바르게 고쳤나(기대한 회의록과 같은가):", body.split() == EXPECT.split())
    print("  답 앞부분:", clean[:90].replace("\n", " | "))


if __name__ == "__main__":
    section1()
    section2()
    section3()
