"""10-1. 음성 인식: 내 컴퓨터에서 받아쓰기 — faster-whisper tiny·base·small 을 깨끗한 소리·잡음 섞인 소리로 비교합니다.
# ci: skip (모델 내려받기와 faster-whisper·supertonic 이 필요해 CI 에서는 건너뜀)

필요: pip install faster-whisper supertonic soundfile
- 마이크 녹음 대신 Supertonic 3 으로 만든 목소리(여성 F1·남성 M1)를 씁니다 → 누구나 같은 결과를 재현
- 채점: 글자 오류율(CER), 속도: 실시간 비율(RTF = 처리 시간 / 소리 길이)
"""
from j_voice import OUT, SR, Voice, add_noise, cer, load_stt, save_wav, transcribe

SENTENCES = [
    ("일상", "내일 아침 일곱 시에 알람 맞춰 줘."),
    ("일상", "오늘 저녁에 우유랑 계란 사 오라고 알려 줘."),
    ("숫자", "12월 관리비는 184,000원이고 25일까지 내야 합니다."),
    ("숫자", "카드 결제 예정 금액은 523,400원입니다."),
    ("날짜", "주간 회의는 12월 15일 화요일 오전 10시, 5층 대회의실입니다."),
    ("날짜", "치과 예약은 12월 18일 오후 4시입니다."),
    ("이름", "하린 님, 민호 선배가 KX-200 출시일을 물어봤어요."),
    ("이름", "서연 님에게 인증 기관 일정표를 보내 달라고 해 줘."),
]

voice = Voice()
clips = {}  # (조건, 문장 번호) → 소리
for i, (_, text) in enumerate(SENTENCES):
    for v in ["F1", "M1"]:
        clips[(f"깨끗 {v}", i)], _ = voice.say(text, voice=v)
    clips[("잡음 5dB F1", i)] = add_noise(clips[("깨끗 F1", i)], snr_db=5, seed=i)
save_wav(OUT / "stt_clean_F1_0.wav", clips[("깨끗 F1", 2)])
save_wav(OUT / "stt_noise5_F1_0.wav", clips[("잡음 5dB F1", 2)])
total_sec = sum(len(clips[("깨끗 F1", i)]) for i in range(len(SENTENCES))) / SR
print(f"문장 {len(SENTENCES)}개 · 한 조건의 소리 길이 합 {total_sec:.1f}초 (16kHz)\n")

CONDS = ["깨끗 F1", "깨끗 M1", "잡음 5dB F1"]
rows, examples = [], {}
for size in ["tiny", "base", "small"]:
    model = load_stt(size)
    for cond in CONDS:
        errs, took, sec = [], 0.0, 0.0
        for i, (_, ref) in enumerate(SENTENCES):
            hyp, t = transcribe(model, clips[(cond, i)])
            errs.append(cer(ref, hyp))
            took += t
            sec += len(clips[(cond, i)]) / SR
            examples[(size, cond, i)] = hyp
        rows.append((size, cond, sum(errs) / len(errs), took / sec))

print("모델   조건          평균 CER   RTF(낮을수록 빠름)")
for size, cond, c, rtf in rows:
    print(f"{size:<6} {cond:<12} {c:7.1%}   {rtf:.3f}")

print("\n[문장별 받아쓰기 — 깨끗 F1 / 잡음 5dB F1]")
for i, (kind, ref) in enumerate(SENTENCES):
    print(f"\n({kind}) 정답 : {ref}")
    for size in ["tiny", "small"]:
        for cond in ["깨끗 F1", "잡음 5dB F1"]:
            hyp = examples[(size, cond, i)]
            print(f"  {size:<5} {cond:<10} {cer(ref, hyp):5.1%}  {hyp}")

# 이름·제품명은 '미리 알려 주기'(initial_prompt)로 고칠 수 있을까?
print("\n[이름 문장: small · 깨끗 F1 · initial_prompt 있음/없음]")
model = load_stt("small")
PROMPT = "하린, 민호, 서연, 지훈, KX-200, 관리비, 대회의실"
for i, (kind, ref) in enumerate(SENTENCES):
    if kind != "이름":
        continue
    a, _ = transcribe(model, clips[("깨끗 F1", i)])
    b, _ = transcribe(model, clips[("깨끗 F1", i)], initial_prompt=PROMPT)
    print(f"  정답       : {ref}\n  알려 주기 전: {a}  ({cer(ref, a):.1%})\n  알려 준 뒤 : {b}  ({cer(ref, b):.1%})")
