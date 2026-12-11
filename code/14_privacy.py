"""14-5. 개인정보가 밖으로 나가지 않게 — 클라우드·로그로 보내기 전에 가리고, 답을 받은 뒤 되돌리기 (표준 라이브러리만)

모든 예시 값은 가상입니다(실제 사람·번호 아님).
1) 찾기  : 전화번호·이메일·주민등록번호 모양·카드 번호·계좌 번호·차 번호를 정규식으로 찾기
2) 가리기: 같은 값은 같은 가명(<전화1>, <이메일1> …)으로 바꾸고, 대응표는 내 컴퓨터에만 둠
3) 되돌리기: 클라우드가 가명이 든 답을 돌려주면 대응표로 원래 값을 다시 넣기
4) 점검  : 심어 둔 가상 개인정보를 몇 개 찾았는가(놓친 것 표시) · 로그에 남는 글에 원래 값이 있는가
"""
import json
import re

PATTERNS = [  # 순서 중요: 주민·카드 → 전화(010-…) → 계좌. 계좌 모양이 전화번호도 삼키지 않게
    ("주민번호", re.compile(r"\b\d{6}-[1-4]\d{6}\b")),
    ("카드", re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{4}\b")),
    ("전화", re.compile(r"\b01[016789]-?\d{3,4}-?\d{4}\b")),
    ("계좌", re.compile(r"\b\d{3}-\d{2,6}-\d{2,6}(?:-\d{1,3})?\b")),
    ("이메일", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("차번호", re.compile(r"\b\d{2,3}[가-힣]\s?\d{4}\b")),
]

# 가상의 메모: 심어 둔 개인정보와 그 종류(정답)
DOCS = [
    "민호 선배 연락처 010-2345-6789, 메일은 minho.kim@example.com 으로 보내면 됨.",
    "보험 청구용: 주민등록번호 000000-3000000, 환급 계좌 국민 123-45-678901 (예시).",
    "카드 1234-5678-9012-3456 이번 달 결제 523,400원. 문의 전화 01098765432.",
    "차 번호 12가 3456 주차 등록, 관리실 메일 office@apt.example.",
    "지훈에게 010 3333 4444 로 전화하기. 워크숍은 1월 15일.",  # 띄어쓰기로 쓴 전화번호(놓치기 쉬움)
]
GOLD = [
    [("전화", "010-2345-6789"), ("이메일", "minho.kim@example.com")],
    [("주민번호", "000000-3000000"), ("계좌", "123-45-678901")],
    [("카드", "1234-5678-9012-3456"), ("전화", "01098765432")],
    [("차번호", "12가 3456"), ("이메일", "office@apt.example")],
    [("전화", "010 3333 4444")],
]


class Masker:
    def __init__(self):
        self.table, self.count = {}, {}

    def mask(self, text):
        for kind, pat in PATTERNS:
            def repl(m):
                v = m.group(0)
                if v not in self.table:
                    self.count[kind] = self.count.get(kind, 0) + 1
                    self.table[v] = f"<{kind}{self.count[kind]}>"
                return self.table[v]
            text = pat.sub(repl, text)
        return text

    def unmask(self, text):
        for v, tag in self.table.items():
            text = text.replace(tag, v)
        return text


m = Masker()
print("[1·2] 가리기 (클라우드·로그로 보내는 글)")
masked = [m.mask(d) for d in DOCS]
for d in masked:
    print("  ", d)

found = missed = 0
print("\n[4] 점검: 심어 둔 가상 개인정보")
for d, gold in zip(masked, GOLD):
    for kind, v in gold:
        if v in d:
            missed += 1
            print(f"   놓침: {kind} '{v}'")
        else:
            found += 1
total = sum(len(g) for g in GOLD)
print(f"   찾음 {found}/{total} ({found / total:.0%})")

# 놓친 모양을 패턴에 더하고 다시 (띄어쓰기 전화번호)
PATTERNS.insert(2, ("전화", re.compile(r"\b01[016789][ -]\d{3,4}[ -]\d{4}\b")))
m2 = Masker()
masked2 = [m2.mask(d) for d in DOCS]
found2 = sum(v not in d for d, g in zip(masked2, GOLD) for _, v in g)
print(f"   패턴 보강 후 찾음 {found2}/{total} ({found2 / total:.0%})")

# 3) 되돌리기: 클라우드가 가명이 든 답을 줬다고 가정
cloud_reply = "<전화1>로 민호 선배에게 연락하고, 자료는 <이메일1>로 보내세요. 카드 <카드1> 결제는 15일입니다."
print("\n[3] 되돌리기")
print("   클라우드 답:", cloud_reply)
print("   내 화면    :", m2.unmask(cloud_reply))

# 로그에는 가린 글만, 대응표는 따로(내 컴퓨터) — 로그에 원래 값이 남았는지 검사
log_line = json.dumps({"q": masked2[1], "a": "청구 서류를 준비하세요."}, ensure_ascii=False)
leak = [v for g in GOLD for _, v in g if v in log_line]
print("\n[4] 로그 한 줄:", log_line)
print("   로그에 남은 원래 값:", leak or "없음")
print(f"   대응표 항목 {len(m2.table)}개는 로그와 따로 내 컴퓨터에만 보관")
