"""05-2. 하이브리드 라우팅 — 질문의 민감도와 난이도를 보고 '내 컴퓨터(로컬)'와 '클라우드(업스테이지 Solar API)'로 나눕니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python openai
- 민감도: 정규식과 낱말로 개인정보를 찾습니다(모델을 쓰지 않음 → 빠르고 설명 가능).
- 난이도: Qwen3-0.6B + 예시 프롬프트 라우터(05-1)가 '추론'으로 분류하면 어려운 질문으로 봅니다.
- 클라우드: 업스테이지 Solar API(OpenAI 호환, https://api.upstage.ai/v1). 환경 변수 UPSTAGE_API_KEY 가 없으면
  실제 호출은 건너뛰고 '밖으로 나갈 글'만 보여 줍니다. 클라우드로는 가명처리(마스킹)한 글만 보냅니다.
"""
import json
import os
import re
import time

from j_models import load

# ── 1) 민감도: 개인정보 찾기와 가명처리 ───────────────────────────────
PATTERNS = [  # (이름, 정규식) — 예제용 단순 규칙입니다. 실제로는 더 넓게 점검해야 합니다(14장).
    ("주민번호", r"\d{6}-[1-4]\d{6}"),
    ("전화번호", r"01[016789]-?\d{3,4}-?\d{4}"),
    ("이메일", r"[\w.+-]+@[\w-]+\.[\w.]+"),
    ("계좌번호", r"(?<![\d-])(?!01[016789]-)\d{3,6}-\d{2,6}-\d{3,8}(?![\d-])"),   # 휴대전화 번호는 제외
]
KEYWORDS = ["비밀번호", "연봉", "급여", "진단", "병원"]   # 값이 아니라 '주제'가 민감한 낱말 → 가릴 수 없음


def sensitivity(text: str):
    """(가릴 수 있는 값, 가릴 수 없는 주제) 두 목록을 돌려줍니다."""
    values = [name for name, p in PATTERNS if re.search(p, text)]
    topics = [k for k in KEYWORDS if k in text]
    return values, topics


def mask(text: str):
    """정규식으로 찾은 값을 [이름1] 같은 표시로 바꾸고, 되돌릴 표를 함께 돌려줍니다."""
    table = {}
    for name, p in PATTERNS:
        for i, v in enumerate(dict.fromkeys(re.findall(p, text)), 1):
            key = f"[{name}{i}]"
            table[key] = v
            text = text.replace(v, key)
    return text, table


def unmask(text: str, table: dict) -> str:
    for k, v in table.items():
        text = text.replace(k, v)
    return text


# ── 2) 난이도: 작은 모델 라우터(05-1의 Qwen3-0.6B + 예시) ──────────────
ROUTER_SYSTEM = ("너는 질문 분류기다. 질문을 다음 중 하나로 분류해 JSON 으로만 답한다.\n"
                 "간단: 인사·잡담·짧은 사실 질문\n문서: 주어진 글의 요약·추출·번역·고쳐 쓰기\n"
                 "추론: 계산·날짜 계산·여러 단계 판단·비교 분석\n\n예시:\n'점심 뭐 먹을까?' → 간단\n"
                 "'다음 글을 한 문장으로 줄여 줘: ...' → 문서\n'이 문장에서 사람 이름만 뽑아 줘: ...' → 문서\n"
                 "'3시간 40분 뒤는 몇 시야? 지금은 오후 9시 30분' → 추론\n'A 요금제와 B 요금제 중 1년에 어느 쪽이 싸?' → 추론")
ROUTER_SCHEMA = {"type": "object", "properties": {"lane": {"type": "string", "enum": ["간단", "문서", "추론"]}}, "required": ["lane"]}

# ── 3) 답하는 쪽 ─────────────────────────────────────────────────────
SYSTEM = "너는 하린의 개인 비서 J다. 합니다체로 세 문장 이내로 답한다."
CLOUD_MODEL = "solar-pro-4"   # 업스테이지 문서의 별칭(2026-12-09 확인). 가벼운 일은 "solar-mini-4-5"


def decide(values: list, topics: list, hard: bool) -> str:
    """쉬운 질문과 가릴 수 없는 민감 주제는 로컬, 어려운 질문만 클라우드(값이 있으면 가명처리 후)."""
    if not hard or topics:
        return "로컬"
    return "클라우드(가명처리)" if values else "클라우드"


QUESTIONS = [
    "안녕! 오늘 하루도 잘 부탁해.",
    "김민수 팀장 연락처 010-1234-5678 을 메모에 저장했다고 확인해 줘.",
    "다음 메일을 한 줄로 요약해 줘: '금요일 오후 3시 회의가 월요일 오전 10시로 옮겨졌습니다.'",
    "월세 70만 원 집과 전세 대출 이자 월 55만 원 집 중 2년 동안 어느 쪽이 얼마나 싼지 비교해 줘.",
    "내 연봉 5200만 원에서 매달 저축을 30% 하면 3년 뒤 모이는 돈은? 이 계산 결과를 hana@example.com 으로 보낼 거야.",
    "병원 진단서 제출 마감이 금요일인데, 오늘이 수요일이면 며칠 남았어?",
    "거래처 담당자 이영희(010-9876-5432)에게 받을 돈이 1월 120만 원, 2월 85만 원, 3월 140만 원이야. 석 달 합계와 월평균을 계산해 줘.",
]

router = load("qwen3-0.6b-q4", n_ctx=1024)
local = load("qwen3-1.7b-q8", n_ctx=2048)
cloud = None
if os.environ.get("UPSTAGE_API_KEY"):
    from openai import OpenAI
    cloud = OpenAI(base_url="https://api.upstage.ai/v1", api_key=os.environ["UPSTAGE_API_KEY"])
print("클라우드:", f"업스테이지 {CLOUD_MODEL}" if cloud else "UPSTAGE_API_KEY 없음 → 클라우드 호출은 건너뛰고 보낼 글만 표시")

counts = {"로컬": 0, "클라우드": 0, "클라우드(가명처리)": 0}
for q in QUESTIONS:
    values, topics = sensitivity(q)
    r = router.create_chat_completion(messages=[{"role": "system", "content": ROUTER_SYSTEM}, {"role": "user", "content": q + " /no_think"}],
                                      temperature=0, max_tokens=30, response_format={"type": "json_object", "schema": ROUTER_SCHEMA})
    lane = json.loads(r["choices"][0]["message"]["content"])["lane"]
    route = decide(values, topics, lane == "추론")
    counts[route] += 1
    print(f"\n🧑‍💻 {q}")
    print(f"   민감 값: {', '.join(values) or '없음'} · 민감 주제: {', '.join(topics) or '없음'} · 난이도: {lane} → 경로: {route}")
    if route == "로컬":
        t = time.perf_counter()
        a = local.create_chat_completion(messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": q + " /no_think"}],
                                         temperature=0, max_tokens=150)["choices"][0]["message"]["content"]
        print(f"   🤖(로컬 Qwen3-1.7B, {time.perf_counter() - t:.1f}초) {' '.join(a.split('</think>')[-1].split())}")
        continue
    outgoing, table = mask(q) if route == "클라우드(가명처리)" else (q, {})
    print(f"   📤 밖으로 나갈 글: {outgoing}")
    if table:
        print(f"   🔒 컴퓨터에 남는 되돌림 표: {table}")
    if cloud is None:
        print("   (클라우드 호출 건너뜀)")
        continue
    t = time.perf_counter()
    a = cloud.chat.completions.create(model=CLOUD_MODEL, temperature=0, max_tokens=300,
                                      messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": outgoing}]).choices[0].message.content
    print(f"   🤖(클라우드 {CLOUD_MODEL}, {time.perf_counter() - t:.1f}초) {' '.join(unmask(a, table).split())}")

print("\n경로 집계:", "  ".join(f"{k} {v}" for k, v in counts.items()))
