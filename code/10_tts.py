"""10-2. 음성 합성: 비서의 목소리 고르기 — Supertonic 3 의 목소리 10개·단계 수·글 다듬기를 '되받아쓰기'로 비교합니다.
# ci: skip (모델 내려받기와 faster-whisper·supertonic 이 필요해 CI 에서는 건너뜀)

필요: pip install faster-whisper supertonic soundfile
- 귀로 듣는 평가는 사람마다 다르므로, 만든 소리를 faster-whisper small 로 다시 받아써서 '알아듣기 쉬운지'를 숫자로 봅니다
- 소리 파일은 code/out/tts_*.wav 로 저장되니 직접 들어 보세요
"""
import re

from j_voice import OUT, SR, Voice, cer, load_stt, save_wav, speakable, transcribe

LINES = [
    "하린 님, 내일 오전 10시에 보일러 점검이 있습니다.",
    "12월 관리비는 184,000원이고 25일까지 내야 합니다.",
    "치과 예약은 18일 오후 4시입니다. 늦지 않게 알려 드릴게요.",
    "오늘 저녁에는 비가 오니 우산을 챙기세요.",
]
voice = Voice()
stt = load_stt("small")


def roundtrip(lines, **kw):
    """합성 → 받아쓰기. (평균 CER, 합성 RTF, 소리 길이 합)"""
    errs, took, sec = [], 0.0, 0.0
    for text in lines:
        x, t = voice.say(text, **kw)
        hyp, _ = transcribe(stt, x)
        errs.append(cer(text, hyp))
        took += t
        sec += len(x) / SR
    return sum(errs) / len(errs), took / sec, sec


voice.say("준비", voice="F1")  # 첫 호출의 준비 시간은 재지 않음
print("[1] 목소리 10개 (단계 8 · 속도 1.05)")
print("목소리  되받아쓰기 CER  합성 RTF  소리 길이")
for v in ["F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5"]:
    c, rtf, sec = roundtrip(LINES, voice=v)
    print(f"{v:<6} {c:10.1%}      {rtf:.3f}    {sec:5.1f}초")
    x, _ = voice.say(LINES[0], voice=v, sr=None)
    save_wav(OUT / f"tts_{v}.wav", x, voice.sr)

print("\n[2] 단계 수(total_steps): 많을수록 다듬지만 느림 (F1)")
print("단계  되받아쓰기 CER  합성 RTF")
for steps in [2, 4, 8, 16]:
    c, rtf, _ = roundtrip(LINES, voice="F1", steps=steps)
    print(f"{steps:<4} {c:10.1%}      {rtf:.3f}")

print("\n[3] 속도(speed)")
for speed in [0.9, 1.05, 1.3]:
    c, rtf, sec = roundtrip(LINES, voice="F1", speed=speed)
    print(f"속도 {speed:<4} 소리 길이 {sec:5.1f}초 · 되받아쓰기 CER {c:.1%}")


# [4] 읽기 어려운 글 → 읽는 말로 다듬기 (speakable 은 j_voice.py)
HARD = [
    ("12/15(화) 10:00 주간 회의", ["12월15일", "화요일", "10시"]),
    ("송년회는 2026-12-24 19:00 입니다", ["12월24일", "7시"]),
    ("민호 선배 번호는 010-2345-6789 입니다", ["01023456789"]),
    ("배터리 불만은 38.5% 였습니다", ["38.5", "퍼센트|%"]),
    ("KX-200 출시일이 바뀌었습니다", ["KX|케이엑스", "200|이백"]),
]
print("\n[4] 숫자·기호가 섞인 글: 그대로 vs 읽는 말로 다듬어서 (F1 → small 로 되받아쓰기)")
for raw, keys in HARD:
    print(f"\n  원문: {raw}")
    for label, text in [("그대로", raw), ("다듬음", speakable(raw))]:
        x, _ = voice.say(text, voice="F1")
        hyp, _ = transcribe(stt, x)
        h = re.sub(r"[\s-]", "", hyp)
        ok = sum(any(k in h for k in key.split("|")) for key in keys)
        print(f"   {label}: {text}\n      → 들린 말: {hyp}  (핵심 {ok}/{len(keys)})")
        if raw == HARD[2][0]:
            save_wav(OUT / f"tts_phone_{'raw' if label == '그대로' else 'norm'}.wav", x)

print("\n[5] 같은 글·같은 목소리, 시작 잡음(seed)만 바꾸면 (F1 · 단계 2)")
for seed in range(5):
    errs = []
    for text in LINES:
        x, _ = voice.say(text, voice="F1", steps=2, seed=seed)
        hyp, _ = transcribe(stt, x)
        errs.append(cer(text, hyp))
    print(f"seed {seed}: 되받아쓰기 CER {sum(errs) / len(errs):.1%}")
