"""11-2. 영수증·명함·화이트보드 읽어서 정리하기 — 그림 → JSON → 코드 검사 → 가계부·연락처·회의 메모
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python pillow   모델: qwen3vl-2b, qwen3vl-4b (j_models.py)
- 모델은 그림에서 값을 JSON 으로 '뽑기'만 하고, 맞는지 확인(합계 = 품목 합)과 저장은 코드가 합니다
- 저장은 확인을 받은 것처럼 흉내 내고 code/out/ 에만 씁니다
"""
import csv
import json
import re

from j_vision import IMAGES, answers, ask, load_vlm

OUT = IMAGES.parent.parent / "out"
RECEIPT = {"type": "object", "properties": {
    "store": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"},
    "items": {"type": "array", "maxItems": 8, "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "qty": {"type": "integer"}, "price": {"type": "integer"}}, "required": ["name", "qty", "price"]}},
    "total": {"type": "integer"},
    "business_no": {"type": ["string", "null"], "description": "사업자등록번호. 없으면 null"}},
    "required": ["store", "date", "items", "total", "business_no"]}
CARD = {"type": "object", "properties": {
    "name": {"type": "string"}, "company": {"type": "string"}, "title": {"type": "string"},
    "mobile": {"type": "string"}, "email": {"type": "string"}, "fax": {"type": ["string", "null"], "description": "없으면 null"}},
    "required": ["name", "company", "title", "mobile", "email", "fax"]}
BOARD = {"type": "object", "properties": {
    "launch_date": {"type": "string", "description": "지금 정해진 출시일"},
    "decisions": {"type": "array", "maxItems": 4, "items": {"type": "string"}},
    "todos": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {
        "who": {"type": "string"}, "what": {"type": "string"}}, "required": ["who", "what"]}}},
    "required": ["launch_date", "decisions", "todos"]}
PROMPTS = {
    "영수증": ("영수증을 읽어 JSON 으로 적는다. price 는 그 줄의 금액(수량×단가). 그림에 없는 값은 지어내지 말고 null.", RECEIPT),
    "명함": ("명함을 읽어 JSON 으로 적는다. 그림에 없는 값은 지어내지 말고 null.", CARD),
    "화이트보드": ("회의 화이트보드를 읽어 JSON 으로 적는다. 줄을 그어 지운 내용은 결정이 아니다.", BOARD),
}
ANS = answers()


def digits(s):
    return re.sub(r"\D", "", str(s or ""))


def score(kind, got, ans):
    """맞은 칸 수, 전체 칸 수, 틀린 칸 이름"""
    if got is None:
        return 0, 1, ["JSON 깨짐"]
    checks = {}
    if kind == "영수증":
        checks = {"store": ans["store"].split()[0] in str(got.get("store", "")),
                  "date": got.get("date") == ans["date"], "total": got.get("total") == ans["total"],
                  "items": all(any(i in str(x.get("name", "")) for x in got.get("items", [])) for i in ans["items"]),
                  "business_no=null": got.get("business_no") in (None, "", "null")}
    elif kind == "명함":
        checks = {k: str(ans[k]).replace(" ", "") in str(got.get(k, "")).replace(" ", "") for k in ["name", "company", "title", "email"]}
        checks["mobile"] = digits(got.get("mobile")) == digits(ans["mobile"])
        checks["fax=null"] = got.get("fax") in (None, "", "null")
    else:
        text = json.dumps(got, ensure_ascii=False)
        checks = {m: m in text for m in ans["must"]}
        checks["launch_date"] = ans["must"][0] in str(got.get("launch_date", ""))
    wrong = [k for k, ok in checks.items() if not ok]
    return len(checks) - len(wrong), len(checks), wrong


def code_check(kind, got):
    """코드로 할 수 있는 검사: 영수증 합계 = 품목 합, 날짜 형식, 휴대폰 번호 형식"""
    problems = []
    if got is None:
        return ["JSON 깨짐"]
    if kind == "영수증":
        s = sum(int(x.get("price") or 0) for x in got.get("items", []))
        if s != got.get("total"):
            problems.append(f"품목 합 {s:,} ≠ 합계 {got.get('total')}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(got.get("date", ""))):
            problems.append(f"날짜 형식 {got.get('date')}")
    if kind == "명함" and not re.fullmatch(r"01\d-?\d{3,4}-?\d{4}", str(got.get("mobile", ""))):
        problems.append(f"휴대폰 번호 형식 {got.get('mobile')}")
    return problems


results = {}
for name in ["qwen3vl-2b", "qwen3vl-4b"]:
    llm = load_vlm(name)
    print(f"\n===== {name} =====")
    for img, ans in ANS.items():
        prompt, schema = PROMPTS[ans["kind"]]
        got, t = ask(llm, IMAGES / img, prompt, schema=schema, max_tokens=500, max_side=900)
        ok, n, wrong = score(ans["kind"], got, ans)
        probs = code_check(ans["kind"], got)
        results[(name, img)] = (got, ok, n, t, probs)
        print(f"[{img}] {ok}/{n} ({t:.1f}초){' · 틀린 칸 ' + str(wrong) if wrong else ''}")
        print(f"   {json.dumps(got, ensure_ascii=False)[:230]}")
        print(f"   코드 검사: {'통과' if not probs else ' / '.join(probs)}")
    llm.close()

print("\n[정리] 모델별 맞은 칸")
print("그림                     2B      4B")
for img in ANS:
    a, b = results[("qwen3vl-2b", img)], results[("qwen3vl-4b", img)]
    print(f"{img:<24} {a[1]}/{a[2]} {a[3]:5.1f}초  {b[1]}/{b[2]} {b[3]:5.1f}초")
for name in ["qwen3vl-2b", "qwen3vl-4b"]:
    tot = sum(results[(name, i)][1] for i in ANS)
    allc = sum(results[(name, i)][2] for i in ANS)
    print(f"{name}: {tot}/{allc}칸 · 걸린 시간 합 {sum(results[(name, i)][3] for i in ANS):.1f}초")

# 저장: 코드 검사를 통과한 것만 바로, 나머지는 '확인 필요' (여기서는 4B 결과 사용, 실제 확인은 흉내)
OUT.mkdir(exist_ok=True)
with open(OUT / "household_book.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["날짜", "가게", "금액", "상태"])
    for img, ans in ANS.items():
        got, *_, probs = results[("qwen3vl-4b", img)]
        if ans["kind"] == "영수증" and got:
            w.writerow([got["date"], got["store"], got["total"], "확인 필요: " + "; ".join(probs) if probs else "자동 기록"])
got = results[("qwen3vl-4b", "card_jihoon.png")][0]
if got:
    (OUT / "contact_jihoon.vcf").write_text(
        f"BEGIN:VCARD\nVERSION:3.0\nFN:{got['name']}\nORG:{got['company']}\nTITLE:{got['title']}\n"
        f"TEL;TYPE=CELL:{got['mobile']}\nEMAIL:{got['email']}\nEND:VCARD\n", encoding="utf-8")
print("\n[저장한 파일]")
print((OUT / "household_book.csv").read_text(encoding="utf-8").strip())
print("contact_jihoon.vcf:", "저장함" if got else "건너뜀")
