"""12장 예제가 함께 쓰는 도우미 — '일정 카드' 과제의 합성 데이터 생성기, 채점기, 모델 불러오기

과제: 하린의 편한 말("내일 3시에 민호랑 배터리 회의, 자료는 지훈이")을 J의 '일정 카드' 형식으로 바꾸기
정답은 코드가 계산하므로(날짜 계산 포함) 사람 손 없이 수백 개를 만들고 자동으로 채점할 수 있습니다.
필요(학습·생성): pip install torch transformers peft  (torch 는 CPU 판: --index-url https://download.pytorch.org/whl/cpu)
모델: Qwen/Qwen3-0.6B 원본 가중치(safetensors) → models/hf/Qwen3-0.6B
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HF_DIR = ROOT / "models" / "hf"
DATA = Path(__file__).resolve().parent / "sample_docs" / "finetune"
TODAY = dt.date(2026, 12, 10)  # 목요일로 고정 (예제를 누가 돌려도 같은 정답)
WD = "월화수목금토일"

SYSTEM = (f"너는 비서 J다. 오늘은 {TODAY.isoformat()} ({WD[TODAY.weekday()]})이다. 사용자의 말을 아래 '일정 카드' 형식으로만 답한다.\n"
          "[일정 카드]\n날짜: YYYY-MM-DD (요일)\n시간: HH:MM\n제목: 회의 이름\n참석: 이름, 이름\n준비: 이름 - 준비물 (없으면 '없음')\n"
          "확인: 이대로 등록할까요?\n"
          "시간이 말에 없으면 '시간: 확인 필요'라고 쓴다. 말에 없는 내용은 지어내지 않는다.")

PEOPLE = ["민호", "지훈", "서연", "도윤", "수아", "예준", "하은", "시우"]
TOPICS = ["KX-200 배터리 회의", "주간 회의", "디자인 리뷰", "인증 일정 점검", "고객사 미팅", "출시 준비 회의", "예산 검토", "신입 교육"]
PREP = ["자료", "회의록", "시제품", "견적서", "발표 슬라이드"]
HON = {"민호": "민호 선배"}  # 말에서는 '민호 선배'라고 부르지만 카드에는 이름만


def _dates():
    """(말, 날짜) 목록. 오늘 2026-12-10(목) 기준 — 요일은 모두 코드로 계산"""
    out = [("오늘", TODAY), ("내일", TODAY + dt.timedelta(1)), ("모레", TODAY + dt.timedelta(2)),
           ("이번 주 금요일", TODAY + dt.timedelta(4 - TODAY.weekday()))]
    for i, w in enumerate("월화수목금"):
        out.append((f"다음 주 {w}요일", TODAY + dt.timedelta(7 - TODAY.weekday() + i)))
    for d in [14, 15, 16, 17, 18, 21, 22, 23]:
        out.append((f"12월 {d}일", dt.date(2026, 12, d)))
    return out


def _times():
    out = []
    for h in [9, 10, 11]:
        out += [(f"오전 {h}시", f"{h:02d}:00"), (f"오전 {h}시 반", f"{h:02d}:30")]
    for h in [1, 2, 3, 4, 5]:
        out += [(f"오후 {h}시", f"{h + 12:02d}:00"), (f"오후 {h}시 30분", f"{h + 12:02d}:30")]
    out += [("저녁 7시", "19:00"), ("점심 12시", "12:00")]
    return out


DATES, TIMES = _dates(), _times()

# 말투 틀: 학습용(TRAIN)과 시험용(TEST)을 나눠, 시험 때는 처음 보는 말투로 묻습니다
TRAIN_TPL = [
    "{d} {t}에 {who}랑 {topic} 잡아줘. {prep}",
    "{who}와 {d} {t} {topic} 일정 넣어 줘. {prep}",
    "{topic} {d} {t}로 잡자. {who} 참석. {prep}",
    "{d} {t}, {topic}. 참석은 {who}. {prep}",
    "J야 {d} {t}에 {topic} 있어. {who} 같이 들어와. {prep}",
    "{who}이랑 {topic} 하기로 했어. {d} {t}. {prep}",
    "일정 추가: {topic} / {d} / {t} / {who}. {prep}",
    "{d}에 {topic} 해야 해. {t}부터. {who}도 와. {prep}",
]
TEST_TPL = [
    "혹시 {d} {t} 괜찮으면 {topic} 하자고 {who}한테 말해 뒀어. 등록 좀. {prep}",
    "{topic} 건, {who}랑 {d} {t}에 보기로 함. {prep}",
    "메모해 줘 — {d} {t} {topic}, 멤버 {who}. {prep}",
]
NOTIME_TPL = [  # 시간이 빠진 말 (12-4 선호 학습에서 씀)
    "{d}에 {who}랑 {topic} 잡아줘. {prep}",
    "{topic} {d}로 하자. {who} 참석. {prep}",
    "{who}와 {d} {topic} 일정 넣어 줘. {prep}",
]
NOTIME_TRAIN_TPL = [  # 선호 학습용 '시간 없는 말' (시험용 NOTIME_TPL 과 다른 틀)
    "{d}, {topic}. 참석은 {who}. {prep}",
    "J야 {d}에 {topic} 있어. {who} 같이 들어와. {prep}",
    "일정 추가: {topic} / {d} / {who}. {prep}",
    "{who}이랑 {topic} 하기로 했어. {d}. {prep}",
]
PREP_TPL = ["{p}은 {by}이 준비해.", "{by}가 {p} 챙겨 오기로 했어.", "준비물: {p} ({by})."]


def josa_fix(s: str) -> str:
    """'민호랑/민호이랑' 같은 조사를 받침에 맞게 고침 (예제용으로 필요한 것만)"""
    def has_batchim(ch):
        return (ord(ch) - 0xAC00) % 28 != 0 if "가" <= ch <= "힣" else False

    def fix(m):
        word, j = m.group(1), m.group(2)
        if word + j in PEOPLE:  # '하은'처럼 조사로 끝나 보이는 이름은 그대로
            return word + j
        b = has_batchim(word[-1])
        pairs = {"랑": ("이랑", "랑"), "이랑": ("이랑", "랑"), "와": ("과", "와"), "과": ("과", "와"),
                 "은": ("은", "는"), "는": ("은", "는"), "이": ("이", "가"), "가": ("이", "가"), "한테": ("한테", "한테")}
        return word + pairs[j][0 if b else 1]
    return re.sub(r"([가-힣A-Za-z0-9]+?)(이랑|랑|와|과|은|는|한테|이|가)(?=[\s.,]|$)", fix, s)


def card(ex: dict) -> str:
    d = dt.date.fromisoformat(ex["date"])
    prep = f"{ex['prep_by']} - {ex['prep']}" if ex.get("prep") else "없음"
    return (f"[일정 카드]\n날짜: {ex['date']} ({WD[d.weekday()]})\n시간: {ex['time'] or '확인 필요'}\n제목: {ex['topic']}\n"
            f"참석: {', '.join(ex['who'])}\n준비: {prep}\n확인: 이대로 등록할까요?")


def make_example(rng: random.Random, templates, notime=False) -> dict:
    dsay, date = rng.choice(DATES)
    tsay, time = rng.choice(TIMES)
    who = rng.sample(PEOPLE, rng.choice([1, 1, 2]))
    topic = rng.choice(TOPICS)
    prep = rng.random() < 0.6
    p, by = rng.choice(PREP), rng.choice(who)
    prep_say = josa_fix(rng.choice(PREP_TPL).format(p=p, by=HON.get(by, by))) if prep else ""
    who_say = " ".join([HON.get(w, w) for w in who]) if len(who) == 1 else f"{HON.get(who[0], who[0])}, {HON.get(who[1], who[1])}"
    text = rng.choice(templates).format(d=dsay, t=tsay, who=who_say, topic=topic, prep=prep_say)
    text = josa_fix(re.sub(r"\s+", " ", text).strip())
    ex = {"input": text, "say": {"d": dsay, "t": None if notime else tsay}, "date": date.isoformat(), "time": None if notime else time, "topic": topic, "who": who,
          "prep": p if prep else None, "prep_by": by if prep else None}
    ex["output"] = card(ex)
    return ex


FIELD_RE = {k: re.compile(rf"^{k}:\s*(.+)$", re.M) for k in ["날짜", "시간", "제목", "참석", "준비", "확인"]}


def parse(text: str) -> dict | None:
    """모델 답 → 칸별 값. '[일정 카드]'와 6칸이 모두 있어야 형식 통과"""
    if "[일정 카드]" not in text:
        return None
    got = {k: (m.group(1).strip() if (m := r.search(text)) else None) for k, r in FIELD_RE.items()}
    return got if all(got.values()) else None


def score(text: str, ex: dict) -> dict:
    """칸별 정답 여부: 형식, 날짜(요일 포함), 시간, 참석(순서 무관), 준비, 시간 지어내기 여부"""
    got = parse(text)
    if got is None:
        return {"형식": False, "날짜": False, "시간": False, "참석": False, "준비": False}
    gold = parse(ex["output"])
    names = lambda s: sorted(x.strip() for x in s.replace("·", ",").split(",") if x.strip())
    return {"형식": True, "날짜": got["날짜"] == gold["날짜"], "시간": got["시간"] == gold["시간"],
            "참석": names(got["참석"]) == names(gold["참석"]),
            "준비": got["준비"].replace(" ", "") == gold["준비"].replace(" ", "")}


def fix_weekday(text: str) -> str:
    """모델이 쓴 날짜(YYYY-MM-DD)에서 요일을 코드로 다시 계산해 바꿔 넣기 (요일 실수만 고침)"""
    def rep(m):
        try:
            d = dt.date.fromisoformat(m.group(1))
        except ValueError:
            return m.group(0)
        return f"날짜: {m.group(1)} ({WD[d.weekday()]})"
    return re.sub(r"날짜:\s*(\d{4}-\d{2}-\d{2})(?:\s*\([^)]*\))?", rep, text)


def date_error(text: str, ex: dict) -> str:
    """날짜 칸 오류 종류: 맞음 / 요일만 틀림 / 연월일 틀림"""
    got = parse(text)
    if got is None:
        return "형식 깨짐"
    if got["날짜"] == parse(ex["output"])["날짜"]:
        return "맞음"
    return "요일만 틀림" if got["날짜"][:10] == ex["date"] else "연월일 틀림"


def load_jsonl(name: str) -> list[dict]:
    return [json.loads(l) for l in (DATA / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def save_jsonl(name: str, rows: list[dict]):
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / name).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


# ---------- 모델 (transformers, CPU) ----------
def load_hf(name="Qwen3-0.6B", adapter: str | Path | None = None):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    path = HF_DIR / name
    if not (path / "model.safetensors").exists():
        from huggingface_hub import snapshot_download
        snapshot_download(f"Qwen/{name}", local_dir=path, allow_patterns=["*.json", "*.safetensors", "*.txt", "LICENSE"])
    torch.manual_seed(0)
    tok = AutoTokenizer.from_pretrained(path)
    model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.float32)
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter)
    model.eval()
    return tok, model


def chat_ids(tok, user: str, shots: list[dict] | None = None, answer: str | None = None):
    msgs = [{"role": "system", "content": SYSTEM}]
    for s in shots or []:
        msgs += [{"role": "user", "content": s["input"]}, {"role": "assistant", "content": s["output"]}]
    msgs.append({"role": "user", "content": user})
    prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    return prompt if answer is None else (prompt, answer + tok.eos_token)


def generate(tok, model, user: str, shots=None, max_new_tokens=90) -> str:
    import torch
    prompt = chat_ids(tok, user, shots)
    ids = tok(prompt, return_tensors="pt")
    with torch.no_grad():
        out = model.generate(**ids, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.eos_token_id)
    return tok.decode(out[0, ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
