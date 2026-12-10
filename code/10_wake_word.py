"""10-3. 'J야' 부르면 깨어나기 — 1분 30초짜리 '거실 소리'에서 호출어를 찾는 두 방법을 비교합니다.
# ci: skip (모델 내려받기와 faster-whisper·supertonic 이 필요해 CI 에서는 건너뜀)

필요: pip install faster-whisper supertonic soundfile
- A. 늘 받아쓰기: 2초마다 창을 밀며 tiny 로 받아쓰고, 글이 '제이야'로 시작하는지 봄
- B. 말소리 감지(VAD) → 말소리가 난 구간의 앞 1.6초만 받아쓰기
- 채점: 호출 10번 중 몇 번 깨어났나(놓침), 호출이 아닌 말에 몇 번 깨어났나(잘못 깨어남), CPU 사용 시간
"""
import random
import time

import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps

from j_voice import OUT, SR, Voice, add_noise, edit_distance, load_stt, norm, save_wav, silence, transcribe

WAKE = ["제이야", "j야", "제이아", "재이야"]  # 받아쓰기가 흔히 내놓는 표기들
CALLS = ["제이야, 내일 일정 알려 줘.", "제이야, 불 꺼 줘.", "제이야, 지금 몇 시야?", "제이야, 관리비 얼마야?",
         "제이야, 타이머 3분.", "제이야, 우산 필요해?", "제이야, 음악 틀어 줘.", "제이야, 알람 꺼 줘.",
         "제이야, 회의 언제야?", "제이야, 고마워."]
OTHERS = ["제일 좋아하는 노래가 뭐야?", "재미있는 영화 보자.", "데이터 정리 다 했어?", "이야기 좀 하자.",
          "아까 제이 말이 맞았어.", "제이슨이 내일 온대.", "저녁 뭐 먹을까?", "세일 언제까지야?",
          "이번 주 토요일에 이사해.", "이것 좀 들어 줄래?", "제주도 가고 싶다.", "괜찮아, 천천히 해."]

random.seed(7)
voice = Voice()
events = [("호출", t) for t in CALLS] + [("다른 말", t) for t in OTHERS]
random.shuffle(events)
voices = ["F2", "M2", "F4", "M4", "F1", "M1"]
pieces, marks, pos = [silence(1.0)], [], 1.0
for k, (kind, text) in enumerate(events):
    x, _ = voice.say(text, voice=voices[k % len(voices)])
    marks.append((pos, pos + len(x) / SR, kind, text))
    pieces += [x, silence(random.uniform(1.2, 2.5))]
    pos += len(x) / SR + len(pieces[-1]) / SR
stream = add_noise(np.concatenate(pieces), snr_db=15, seed=1)  # 냉장고·환기팬 정도의 잔잔한 잡음
save_wav(OUT / "wake_stream.wav", stream)
length = len(stream) / SR
print(f"거실 소리 {length:.0f}초 · 호출 {len(CALLS)}번 · 다른 말 {len(OTHERS)}번 · 잡음 SNR 15dB\n")


def is_wake(text: str) -> bool:
    """받아쓴 글의 앞 3글자가 호출어와 같거나 한 글자만 다르면 호출로 봄"""
    head = norm(text).lower()[:3]
    return any(edit_distance(head, w) <= 1 for w in WAKE)


def which(s0: float, e0: float):
    """받아쓴 구간과 가장 많이 겹치는 문장"""
    best, kind, text = 0.0, "조용함", ""
    for s, e, k, t in marks:
        ov = min(e, e0) - max(s, s0)
        if ov > best:
            best, kind, text = ov, k, t
    return kind, text


def score(name, heard, cpu):
    """heard: [(시작, 끝, 받아쓴 글)] — 모든 받아쓰기 결과"""
    woke, seen = {}, {}
    for s0, e0, text in heard:
        key = which(s0, e0)
        seen.setdefault(key, []).append(text)
        if is_wake(text):
            woke.setdefault(key, text)
    got = sum(1 for (k, _) in woke if k == "호출")
    false = [(t, h) for (k, t), h in woke.items() if k != "호출"]
    print(f"{name}: 호출 {got}/{len(CALLS)} 깨어남 · 잘못 깨어남 {len(false)}번 · 받아쓰기 CPU 시간 {cpu:.1f}초 "
          f"(소리 1분당 {cpu / length * 60:.1f}초)")
    for t, h in false:
        print(f"   잘못 깨어남: '{t or '(조용함)'}' → 받아쓴 글 '{h}'")
    for _, _, k, t in marks:
        if k == "호출" and ("호출", t) not in woke:
            print(f"   놓침: '{t}' → 받아쓴 글 {[x for x in seen.get(('호출', t), []) if x][:2]}")
    return got, len(false), cpu


stt = load_stt("tiny", threads=1)  # 늘 켜 두는 기능이라 CPU 코어 1개만 씀
transcribe(stt, silence(1.0))  # 준비

# A. 늘 받아쓰기: 2초 창을 1초씩 밀며
heard, cpu = [], 0.0
for start in np.arange(0, length - 2.0, 1.0):
    seg = stream[int(start * SR): int((start + 2.0) * SR)]
    text, t = transcribe(stt, seg, without_timestamps=True)
    cpu += t
    heard.append((start, start + 2.0, text))
a = score("A. 늘 받아쓰기(2초 창·1초 간격)", heard, cpu)

# B. 말소리 감지 → 말이 시작된 곳의 앞 1.6초만 받아쓰기
t0 = time.perf_counter()
spans = get_speech_timestamps(stream, VadOptions(threshold=0.5, min_silence_duration_ms=500, speech_pad_ms=100))
vad_cpu = time.perf_counter() - t0
heard, cpu = [], vad_cpu
for sp in spans:
    end = min(sp["end"], sp["start"] + int(1.6 * SR))
    text, t = transcribe(stt, stream[sp["start"]: end], without_timestamps=True)
    cpu += t
    heard.append((sp["start"] / SR, end / SR, text))
print(f"\n(말소리 구간 {len(spans)}개 찾음 · VAD 자체는 {vad_cpu:.2f}초)")
b = score("B. 말소리 감지 → 앞 1.6초만", heard, cpu)

print("\n방법                 호출 깨어남   잘못 깨어남   소리 1분당 CPU")
for name, (got, false, c) in [("A 늘 받아쓰기", a), ("B 말소리 감지", b)]:
    print(f"{name:<16} {got:>3}/{len(CALLS)}        {false:>3}번       {c / length * 60:5.1f}초")
