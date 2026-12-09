"""05-3. 증류의 첫걸음: 선생 모델로 학습 데이터 만들기 — 메일 12통을 선생 모델이 분류하고, 사람 정답과 맞춰 본 뒤 맞는 것만 학습 데이터로 남깁니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python
  학생: qwen3-0.6b-q4  /  선생 후보: qwen3-1.7b-q8, solar-10.7b-q4 (SOLAR-10.7B-Instruct, CC-BY-NC-4.0)
실제 미세조정(학생 모델 학습)은 12장에서 합니다. 여기서는 '선생의 답이 믿을 만한가'를 먼저 확인합니다.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

LABELS = ["일정", "결제", "광고"]
SYSTEM = "너는 메일 분류기다. 메일을 일정, 결제, 광고 중 하나로 분류해 JSON 으로만 답한다."
SCHEMA = {"type": "object", "properties": {"label": {"type": "string", "enum": LABELS}}, "required": ["label"]}
MAILS = [  # (가상의 메일, 사람이 정한 정답)
    ("금요일 오후 2시에 팀 회의가 잡혔습니다.", "일정"),
    ("이번 달 카드 대금 52만 원이 15일에 출금됩니다.", "결제"),
    ("겨울 신상품 최대 70% 할인! 지금 바로 확인하세요.", "광고"),
    ("다음 주 화요일 치과 예약이 오전 10시로 확정되었습니다.", "일정"),
    ("관리비 18만 4천 원 납부 기한은 25일입니다.", "결제"),
    ("회원님만을 위한 특별 쿠폰이 도착했어요.", "광고"),
    ("12월 20일 송년회 장소가 강남역 식당으로 바뀌었습니다.", "일정"),
    ("휴대폰 요금 자동이체가 완료되었습니다(6만 2천 원).", "결제"),
    ("무료 체험 기간이 끝나기 전에 정기 구독을 시작해 보세요.", "광고"),
    ("내일 오전 9시 본관 2층에서 안전 교육이 있습니다.", "일정"),
    ("주문하신 상품의 결제가 실패했습니다. 카드 정보를 확인해 주세요.", "결제"),
    ("오늘 단 하루, 전 품목 무료 배송 이벤트!", "광고"),
]


def child(name: str) -> None:
    from j_models import load
    llm = load(name, n_ctx=512)
    tail = " /no_think" if name.startswith("qwen") else ""
    out = []
    for mail, _ in MAILS:
        t = time.perf_counter()
        r = llm.create_chat_completion(messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": mail + tail}],
                                       temperature=0, max_tokens=20, response_format={"type": "json_object", "schema": SCHEMA})
        out.append({"label": json.loads(r["choices"][0]["message"]["content"])["label"], "sec": time.perf_counter() - t})
    print(json.dumps(out, ensure_ascii=False))


if len(sys.argv) > 1:
    child(sys.argv[1])
    sys.exit()

results = {}
for role, m in [("학생", "qwen3-0.6b-q4"), ("선생", "qwen3-1.7b-q8"), ("선생", "solar-10.7b-q4")]:
    res = subprocess.run([sys.executable, __file__, m], capture_output=True, text=True, check=True).stdout
    results[m] = json.loads(res.strip().splitlines()[-1])
    hit = sum(r["label"] == gold for r, (_, gold) in zip(results[m], MAILS))
    print(f"[{role}] {m:<15} 사람 정답과 일치 {hit:>2}/12 · 메일당 {sum(r['sec'] for r in results[m]) / 12:.2f}초")
    for r, (mail, gold) in zip(results[m], MAILS):
        if r["label"] != gold:
            print(f"      다름: '{mail[:22]}…' → {r['label']} (정답 {gold})")

# 선생 두 모델이 같은 답을 냈고, 그 답이 사람 정답과도 같은 것만 학습 데이터로 남깁니다.
a, b = results["qwen3-1.7b-q8"], results["solar-10.7b-q4"]
keep = [{"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": mail},
                      {"role": "assistant", "content": json.dumps({"label": gold}, ensure_ascii=False)}]}
        for (mail, gold), x, y in zip(MAILS, a, b) if x["label"] == y["label"] == gold]
out = Path(__file__).resolve().parent / "out" / "distill_mail.jsonl"
out.parent.mkdir(exist_ok=True)
out.write_text("".join(json.dumps(k, ensure_ascii=False) + "\n" for k in keep), encoding="utf-8")
print(f"\n두 선생이 일치하고 사람 정답과도 같은 예: {len(keep)}/12 → {out.relative_to(out.parent.parent)} 에 저장")
print("첫 줄:", out.read_text(encoding="utf-8").splitlines()[0][:150], "…")
