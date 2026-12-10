"""08-4. 일정·할 일·메모 도구 만들기 (발행 일정 관리 포함)

1부(모델 없음, CI 에서 실행): SQLite 에 일정·할 일·메모를 저장하는 도구
  - '다음 주 화요일' 같은 말은 모델이 아니라 코드(resolve_date)가 날짜로 바꿉니다
  - 바꾸는 도구(추가·삭제)는 먼저 '미리보기'를 돌려주고, 사용자가 확인해야 실행합니다
  - 겹치는 일정을 알려 주고, 연재 원고의 발행 일정을 만들어 기존 일정과 부딪히는지 봅니다
2부(모델 있을 때만): 모델이 날짜를 '직접 계산'할 때와 resolve_date 도구를 쓸 때 비교 (qwen3-1.7b-q8)
"""
import datetime as dt
import json
import re
import sqlite3
import sys
from pathlib import Path

TODAY = dt.date(2026, 12, 10)  # 예제 재현을 위해 '오늘'을 고정(목요일)
WEEKDAYS = "월화수목금토일"


# ---------- 상대 날짜 → 날짜 (규칙 기반) ----------
def resolve_date(text: str, today: dt.date = TODAY, strict: bool = True) -> str:
    """strict=True: 날짜 말만 정확히 받음.  strict=False: '내일 오후 3시에'처럼 다른 말이 붙어도 날짜 부분을 찾아냄."""
    t = text.replace(" ", "")
    match = re.fullmatch if strict else re.search
    fixed = {"오늘": 0, "내일": 1, "모레": 2, "글피": 3}
    if strict and t in fixed:
        return (today + dt.timedelta(days=fixed[t])).isoformat()
    if not strict and (m := re.search(r"(다다음주|다음주|이번주)?(오늘|내일|모레|글피)", t)) and not m.group(1):
        return (today + dt.timedelta(days=fixed[m.group(2)])).isoformat()
    if m := match(r"(\d+)일(뒤|후)", t):
        return (today + dt.timedelta(days=int(m.group(1)))).isoformat()
    if m := match(r"(이번주|다음주|다다음주)([월화수목금토일])요일", t):
        week = {"이번주": 0, "다음주": 1, "다다음주": 2}[m.group(1)]
        monday = today - dt.timedelta(days=today.weekday()) + dt.timedelta(weeks=week)
        return (monday + dt.timedelta(days=WEEKDAYS.index(m.group(2)))).isoformat()
    if m := match(r"(?:(\d{4})년)?(\d{1,2})월(\d{1,2})일", t):
        y = int(m.group(1) or today.year)
        d = dt.date(y, int(m.group(2)), int(m.group(3)))
        if not m.group(1) and d < today:  # 연도 없이 지난 날짜면 내년으로
            d = d.replace(year=y + 1)
        return d.isoformat()
    raise ValueError(f"'{text}' 를 날짜로 바꾸지 못했습니다. 'M월 D일' 처럼 다시 말해 주세요")


# ---------- 저장소 ----------
db = sqlite3.connect(":memory:")
db.executescript("""
CREATE TABLE event(id INTEGER PRIMARY KEY, title TEXT, date TEXT, start TEXT, minutes INTEGER, kind TEXT DEFAULT '일정');
CREATE TABLE todo(id INTEGER PRIMARY KEY, title TEXT, due TEXT, done INTEGER DEFAULT 0);
CREATE TABLE memo(id INTEGER PRIMARY KEY, body TEXT, created TEXT);
""")
for row in [("주간 회의", "2026-12-15", "10:00", 60), ("치과 신경 치료", "2026-12-18", "16:00", 60),
            ("보일러 정기 점검", "2026-12-12", "10:00", 120), ("송년회", "2026-12-24", "19:00", 180),
            ("데이터 스터디", "2026-12-17", "19:00", 90)]:
    db.execute("INSERT INTO event(title,date,start,minutes) VALUES(?,?,?,?)", row)

WRITE_TOOLS = {"add_event", "delete_event", "add_todo"}  # 확인이 필요한 도구
PENDING = {}  # 확인 번호 → (도구, 인자)
COUNTER = iter(range(1, 10_000))


def _overlaps(date, start, minutes):
    s = dt.datetime.fromisoformat(f"{date}T{start}")
    e = s + dt.timedelta(minutes=minutes)
    out = []
    for i, title, d, st, mi in db.execute("SELECT id,title,date,start,minutes FROM event WHERE date=?", (date,)):
        s2 = dt.datetime.fromisoformat(f"{d}T{st}")
        if s < s2 + dt.timedelta(minutes=mi) and s2 < e:
            out.append(f"#{i} {title} {st}")
    return out


def add_event(title, date, start, minutes=60, kind="일정"):
    db.execute("INSERT INTO event(title,date,start,minutes,kind) VALUES(?,?,?,?,?)", (title, date, start, minutes, kind))
    return f"일정 추가: {date} {start} {title}"


def delete_event(event_id):
    row = db.execute("SELECT title,date FROM event WHERE id=?", (event_id,)).fetchone()
    db.execute("DELETE FROM event WHERE id=?", (event_id,))
    return f"일정 삭제: #{event_id} {row[1]} {row[0]}"


def add_todo(title, due=""):
    db.execute("INSERT INTO todo(title,due) VALUES(?,?)", (title, due))
    return f"할 일 추가: {title} (기한 {due or '없음'})"


def add_memo(body):  # 메모는 덮어쓰지 않고 쌓기만 하므로 확인 없이 실행
    db.execute("INSERT INTO memo(body,created) VALUES(?,?)", (body, TODAY.isoformat()))
    return f"메모 저장: {body[:20]}"


def agenda(start, days=7):
    s = dt.date.fromisoformat(start)
    rows = db.execute("SELECT id,date,start,title,kind FROM event WHERE date BETWEEN ? AND ? ORDER BY date,start",
                      (s.isoformat(), (s + dt.timedelta(days=days - 1)).isoformat())).fetchall()
    return [f"{d}({WEEKDAYS[dt.date.fromisoformat(d).weekday()]}) {st} {t}" + (" [발행]" if k == "발행" else "")
            for _, d, st, t, k in rows]


FUNCS = {"add_event": add_event, "delete_event": delete_event, "add_todo": add_todo, "add_memo": add_memo,
         "agenda": agenda, "resolve_date": resolve_date}


def call(name, args):
    """모델(또는 사람)이 부르는 입구. 바꾸는 도구는 미리보기만 하고 확인 번호를 돌려줍니다."""
    if name in WRITE_TOOLS:
        key = f"C{next(COUNTER)}"
        PENDING[key] = (name, args)
        warn = ""
        if name == "add_event":
            hit = _overlaps(args["date"], args["start"], args.get("minutes", 60))
            warn = f" ⚠ 겹침: {', '.join(hit)}" if hit else ""
        if name == "delete_event":
            row = db.execute("SELECT title,date FROM event WHERE id=?", (args["event_id"],)).fetchone()
            if not row:
                PENDING.pop(key)
                return f"오류: #{args['event_id']} 일정이 없습니다"
            warn = f" (대상: {row[1]} {row[0]})"
        return f"확인 필요[{key}] {name} {json.dumps(args, ensure_ascii=False)}{warn}"
    return FUNCS[name](**args)


def confirm(key, yes=True):
    name, args = PENDING.pop(key)
    return FUNCS[name](**args) if yes else f"취소: {name}"


def publish_plan(first, count, weekdays="화금", start="10:00", minutes=30, skip=()):
    """연재 원고 발행 일정: 정해 둔 요일마다 한 편씩 count 편. 쉬는 날(skip)과 시간이 겹치는 날은 건너뜀."""
    d, plan, skipped = dt.date.fromisoformat(first), [], []
    while len(plan) < count:
        if WEEKDAYS[d.weekday()] in weekdays:
            iso = d.isoformat()
            if iso in skip:
                skipped.append(f"{iso} 휴일")
            elif hit := _overlaps(iso, start, minutes):
                skipped.append(f"{iso} 겹침({', '.join(hit)})")
            else:
                plan.append(iso)
        d += dt.timedelta(days=1)
    return plan, skipped


if __name__ == "__main__":
    print(f"===== 1부: 도구 시험(모델 없음) · 오늘 {TODAY}({WEEKDAYS[TODAY.weekday()]}) =====")
    print("\n[상대 날짜 → 날짜]")
    for t in ["내일", "모레", "3일 뒤", "이번 주 토요일", "다음 주 화요일", "다다음 주 월요일", "12월 24일", "1월 5일", "다음 달 초"]:
        try:
            print(f"  {t:<10} → {resolve_date(t)}")
        except ValueError as e:
            print(f"  {t:<10} → 오류: {e}")

    print("\n[바꾸는 도구는 확인 후 실행]")
    r = call("add_event", {"title": "민호 선배와 KX-200 점검", "date": resolve_date("다음 주 화요일"), "start": "10:30", "minutes": 60})
    print(" ", r)
    print("  → 사용자: 아니, 오후 2시로 →", confirm("C1", yes=False))
    r = call("add_event", {"title": "민호 선배와 KX-200 점검", "date": resolve_date("다음 주 화요일"), "start": "14:00", "minutes": 60})
    print(" ", r)
    print("  → 사용자: 좋아 →", confirm("C2"))
    print(" ", call("delete_event", {"event_id": 99}))
    print(" ", call("delete_event", {"event_id": 4}))
    print("  → 사용자: 좋아 →", confirm("C4"))
    print(" ", call("add_memo", {"body": "송년회 취소됨. 대신 1월 첫 주에 신년회 하자고 함"}))

    print("\n[연재 발행 일정: 화·금 오전 10시, 6편, 12/25·1/1 휴일 제외]")
    plan, skipped = publish_plan("2026-12-11", 6, skip={"2026-12-25", "2027-01-01"})
    for d in skipped:
        print(f"  건너뜀 {d}")
    for d in plan:
        print(" ", add_event("원고 발행", d, "10:00", 30, kind="발행"))

    print("\n[다음 주 일정표]")
    for line in agenda(resolve_date("다음 주 월요일")):
        print(" ", line)
    n_e = db.execute("SELECT COUNT(*) FROM event").fetchone()[0]
    n_p = db.execute("SELECT COUNT(*) FROM event WHERE kind='발행'").fetchone()[0]
    print(f"\n저장된 일정 {n_e}개(발행 {n_p}개) · 확인 대기 {len(PENDING)}개")
    assert not PENDING and n_p == 6

    # ---------- 2부: 모델이 날짜를 계산할 때 vs 도구를 쓸 때 ----------
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import j_models
    if "--no-model" in sys.argv or not j_models.path("qwen3-1.7b-q8").exists():
        print("\n(2부 건너뜀: models/ 에 qwen3-1.7b-q8 가 없습니다)")
        sys.exit()
    print("\n===== 2부: 날짜를 모델이 직접 vs resolve_date 도구 (qwen3-1.7b-q8) =====")
    llm = j_models.load("qwen3-1.7b-q8", n_ctx=2048)
    SCHEMA_DIRECT = {"type": "object", "properties": {"date": {"type": "string"}}, "required": ["date"]}
    SCHEMA_TOOL = {"type": "object", "properties": {"when": {"type": "string"}}, "required": ["when"]}
    REQS = ["내일 오후 3시에 은행 가기", "모레 아침에 택배 보내기", "이번 주 토요일 대청소",
            "다음 주 화요일 오전 10시 치과", "다음 주 금요일 원고 발행", "다다음 주 월요일 회의", "3일 뒤 엄마 생신"]
    sys_d = f"오늘은 {TODAY}({WEEKDAYS[TODAY.weekday()]}요일)이다. 요청의 날짜를 YYYY-MM-DD 로 계산해 date 에 적는다."
    sys_t = "요청에서 날짜를 가리키는 말만 그대로 when 에 옮겨 적는다. 계산하지 않는다. 예: '다음 주 화요일', '내일'"
    a = b = c = 0
    for q in REQS:
        gold = resolve_date(re.match(r"(내일|모레|이번 주 .요일|다음 주 .요일|다다음 주 .요일|\d+일 뒤)", q).group(1))
        r1 = llm.create_chat_completion(messages=[{"role": "system", "content": sys_d}, {"role": "user", "content": q + " /no_think"}],
                                        temperature=0, max_tokens=60, response_format={"type": "json_object", "schema": SCHEMA_DIRECT})
        d1 = json.loads(r1["choices"][0]["message"]["content"])["date"]
        r2 = llm.create_chat_completion(messages=[{"role": "system", "content": sys_t}, {"role": "user", "content": q + " /no_think"}],
                                        temperature=0, max_tokens=60, response_format={"type": "json_object", "schema": SCHEMA_TOOL})
        when = json.loads(r2["choices"][0]["message"]["content"])["when"]
        res = []
        for strict in (True, False):
            try:
                res.append(resolve_date(when, strict=strict))
            except ValueError:
                res.append("못 바꿈")
        a += d1 == gold
        b += res[0] == gold
        c += res[1] == gold
        mk = lambda x: "○" if x == gold else "✗"
        print(f"  {q}\n     정답 {gold} | 직접 {d1} {mk(d1)} | 옮긴 말 '{when}' → 엄격 {res[0]} {mk(res[0])} · 너그럽게 {res[1]} {mk(res[1])}")
    print(f"\n모델이 직접 계산 {a}/{len(REQS)} · 말만 옮기고 코드가 계산: 엄격한 해석기 {b}/{len(REQS)}, 너그러운 해석기 {c}/{len(REQS)}")
