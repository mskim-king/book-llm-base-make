"""09-2. 그래프형 워크플로로 에이전트 짜기 — 일의 순서는 그래프(노드·화살표)가 정하고, 모델은 필요한 노드 안에서만 씁니다.

1부(모델 없음, CI 에서 실행): 받은 메일 정리 워크플로
  메일 읽기 → 분류 → (일정이면) 날짜 뽑기 → 일정 후보 / (돈이면) 금액 뽑기 → 납부 할 일 / (그 밖) 보관
  - 조건 분기, 되묻기 반복(최대 1번), 단계 한도, 노드마다 상태 저장(체크포인트)과 이어서 실행
2부(모델 있을 때만): '분류' 노드만 규칙 대신 Qwen3-1.7B 로 바꿔도 그래프는 그대로
"""
import json
import re
import sys
import tempfile
from email import message_from_string
from pathlib import Path

from j_agent import END, Graph

DOCS = Path(__file__).resolve().parent / "sample_docs"


# ---------- 노드: state(dict)를 받아 바꿀 값만 돌려줌 ----------
def read_mail(st):
    m = message_from_string((DOCS / st["file"]).read_text(encoding="utf-8"))
    return {"subject": m["Subject"], "body": m.get_payload().strip()}


def classify_rule(st):
    t = st["subject"] + st["body"]
    if re.search(r"점검|예약|회의|일정", t):
        return {"kind": "일정"}
    if re.search(r"결제|납부|관리비|청구", t):
        return {"kind": "돈"}
    return {"kind": "보관"}


def extract_date(st):
    m = re.search(r"(\d{1,2})월 (\d{1,2})일(?:\([월화수목금토일]\))? ?(오전|오후)? ?(\d{1,2})시", st["body"])
    if not m:
        return {"date": None, "tries": st.get("tries", 0) + 1}
    h = int(m.group(4)) + (12 if m.group(3) == "오후" and int(m.group(4)) < 12 else 0)
    return {"date": f"2026-{int(m.group(1)):02d}-{int(m.group(2)):02d} {h:02d}:00"}


def ask_user(st):  # 날짜를 못 찾으면 사람에게 되묻기 (여기서는 미리 적어 둔 답)
    return {"body": st["body"] + " " + st.get("user_hint", ""), "asked": True}


def propose_event(st):
    return {"result": f"일정 후보(확인 필요): {st['date']} {st['subject'][:18]}"}


def extract_amount(st):
    amounts = [int(a.replace(",", "")) for a in re.findall(r"(\d{1,3}(?:,\d{3})+)원", st["body"])]
    due = re.search(r"(\d{1,2})일까지|(\d{1,2})월 (\d{1,2})일 결제", st["body"])
    due_s = (f"12-{int(due.group(1)):02d}" if due and due.group(1) else
             f"{int(due.group(2)):02d}-{int(due.group(3)):02d}" if due else "모름")
    return {"amount": amounts[0] if amounts else None, "due": due_s}


def add_payment_todo(st):
    return {"result": f"할 일 후보(확인 필요): {st['amount']:,}원 납부 · 기한 {st['due']}"}


def archive(st):
    return {"result": f"보관: {st['subject'][:24]}"}


def build(classify):
    g = Graph()
    for name, f in [("메일 읽기", read_mail), ("분류", classify), ("날짜 뽑기", extract_date),
                    ("되묻기", ask_user), ("일정 후보", propose_event), ("금액 뽑기", extract_amount),
                    ("납부 할 일", add_payment_todo), ("보관", archive)]:
        g.add_node(name, f)
    g.add_edge("메일 읽기", "분류")
    g.add_conditional("분류", lambda s: {"일정": "날짜 뽑기", "돈": "금액 뽑기"}.get(s["kind"], "보관"))
    g.add_conditional("날짜 뽑기", lambda s: "일정 후보" if s.get("date") else ("되묻기" if s["tries"] <= 1 else "보관"))
    g.add_edge("되묻기", "날짜 뽑기")
    g.add_edge("금액 뽑기", "납부 할 일")
    for leaf in ("일정 후보", "납부 할 일", "보관"):
        g.add_edge(leaf, END)
    return g


MAILS = sorted(p.name for p in DOCS.glob("*.eml"))

if __name__ == "__main__":
    print("===== 1부: 규칙 분류 워크플로(모델 없음) =====")
    g = build(classify_rule)
    for f in MAILS:
        trace = []
        st = g.run({"file": f}, "메일 읽기", trace=trace)
        print(f"\n{f}")
        print("  경로:", " → ".join(n for n, _, _ in trace))
        print("  결과:", st["result"])

    print("\n[되묻기 반복] 날짜가 '다음 주'로만 적힌 메일")
    tmp = DOCS / "_tmp_mail.eml"
    tmp.write_text("Subject: 회의 일정 안내\n\n다음 주에 KX-200 점검 회의를 하려고 합니다. 시간 괜찮으세요?", encoding="utf-8")
    try:
        for hint in ["12월 16일 오후 2시", ""]:
            trace = []
            st = g.run({"file": tmp.name, "user_hint": hint}, "메일 읽기", trace=trace)
            print(f"  사용자 답 '{hint or '(답 없음)'}' → 경로: {' → '.join(n for n, _, _ in trace)}")
            print(f"     결과: {st['result']}")
    finally:
        tmp.unlink()

    print("\n[체크포인트] 카드 메일 처리 중 '금액 뽑기' 다음에 프로그램이 멈췄다면")
    ck = Path(tempfile.mkdtemp()) / "state.json"
    g2 = build(classify_rule)
    original = g2.nodes["납부 할 일"]

    def crash(st):
        raise RuntimeError("전원이 꺼졌습니다(흉내)")
    g2.nodes["납부 할 일"] = crash
    try:
        g2.run({"file": "mail_2026-12-02_card.eml"}, "메일 읽기", checkpoint=ck)
    except RuntimeError as e:
        saved = json.loads(ck.read_text(encoding="utf-8"))
        print(f"  멈춤: {e} · 저장된 상태: 다음 노드='{saved['_next']}', 금액={saved['amount']:,}, 기한={saved['due']}")
    g2.nodes["납부 할 일"] = original
    trace = []
    st = g2.run(json.loads(ck.read_text(encoding="utf-8")), "메일 읽기", checkpoint=ck, trace=trace)
    print(f"  이어서 실행: {' → '.join(n for n, _, _ in trace)} · 결과: {st['result']}")

    print("\n[단계 한도] 화살표를 잘못 이어 끝없이 도는 그래프")
    bad = build(classify_rule)
    bad.add_edge("보관", "메일 읽기")  # 실수: 보관 뒤에 다시 처음으로
    try:
        bad.run({"file": "mail_2026-12-05_order.eml"}, "메일 읽기", max_steps=12)
    except RuntimeError as e:
        print(" ", e)

    # ---------- 2부: 분류 노드만 모델로 ----------
    import j_models
    if "--no-model" in sys.argv or not j_models.path("qwen3-1.7b-q8").exists():
        print("\n(2부 건너뜀: models/ 에 qwen3-1.7b-q8 가 없습니다)")
        sys.exit()
    from j_agent import json_chat
    llm = j_models.load("qwen3-1.7b-q8", n_ctx=2048)
    SCHEMA = {"type": "object", "properties": {"kind": {"type": "string", "enum": ["일정", "돈", "보관"]}}, "required": ["kind"]}

    def classify_llm(st):
        r = json_chat(llm, "메일을 분류한다. 일정: 날짜·시간에 맞춰 가야 하거나 집에 있어야 하는 일. "
                           "돈: 내야 할 금액. 보관: 그 밖(주문 확인·취소 안내 등).",
                      f"제목: {st['subject']}\n본문: {st['body']}", SCHEMA)
        return {"kind": r["kind"] if r else "보관"}

    print("\n===== 2부: 분류 노드만 Qwen3-1.7B 로 =====")
    g3 = build(classify_llm)
    same = 0
    for f in MAILS:
        a = g.run({"file": f}, "메일 읽기")
        b = g3.run({"file": f}, "메일 읽기")
        same += a["kind"] == b["kind"]
        print(f"  {f:<32} 규칙 {a['kind']:<3} · 모델 {b['kind']:<3} → {b['result']}")
    print(f"규칙과 같은 분류 {same}/{len(MAILS)}")
