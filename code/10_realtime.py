"""10-4. 실시간 음성 대화: 지연 시간 줄이기 — 말이 끝난 뒤 J의 첫 소리가 나오기까지 어디서 시간이 드는지 잽니다.
# ci: skip (모델 내려받기와 faster-whisper·supertonic·llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install faster-whisper supertonic soundfile llama-cpp-python   모델: whisper base, qwen3-1.7b-q8, supertonic-3
흐름: 말 끝 감지(VAD) → 받아쓰기(STT) → 답 만들기(LLM) → 목소리(TTS)
- 통째로: 답이 다 만들어진 뒤 전체를 TTS
- 문장 단위: 답을 흘려 받다가(stream) 첫 문장이 끝나는 즉시 그 문장부터 TTS
"""
import re
import time

import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps

from j_models import load
from j_voice import OUT, SR, Voice, load_stt, save_wav, silence, speakable, transcribe

SYSTEM = ("너는 하린의 음성 비서 J다. 오늘은 2026-12-10(목)이다. 소리로 들려줄 답이므로 두세 문장, 합니다체, "
          "목록·기호·이모지 없이 말하듯 쓴다. 숫자는 읽기 쉽게 쓴다.\n"
          "하린의 일정: 12월 12일(토) 오전 10시 보일러 점검, 12월 15일(화) 오전 10시 주간 회의(5층 대회의실), "
          "12월 18일(금) 오후 4시 치과. 12월 관리비 184,000원은 25일까지.")
QUESTIONS = ["제이야, 이번 주말에 할 일 있어?", "제이야, 다음 주 회의는 언제야?", "제이야, 관리비 얼마고 언제까지 내?"]

voice = Voice()
stt = load_stt("base")
llm = load("qwen3-1.7b-q8", n_ctx=2048)
voice.say("준비")
transcribe(stt, silence(1.0))
llm.create_chat_completion([{"role": "user", "content": "/no_think 안녕"}], max_tokens=4)


def end_of_speech(audio, wait_ms):
    """VAD 가 '말이 끝났다'고 판단하는 시각(초). 말 뒤에 wait_ms 만큼 조용해야 끝으로 봄"""
    spans = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=wait_ms, speech_pad_ms=0))
    return spans[-1]["end"] / SR + wait_ms / 1000


def answer_stream(question):
    """LLM 답을 조각조각 받으며 (조각, 받은 시각) 을 내보냄"""
    in_think = False
    for chunk in llm.create_chat_completion(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "/no_think " + question}],
            max_tokens=160, temperature=0.3, stream=True):
        piece = chunk["choices"][0]["delta"].get("content") or ""
        if "<think>" in piece:
            in_think = True
        if in_think:
            in_think = "</think>" not in piece
            continue
        yield piece, time.perf_counter()


rows = []
for qi, q in enumerate(QUESTIONS):
    speech, _ = voice.say(q, voice="M1")
    audio = np.concatenate([silence(0.5), speech, silence(1.5)])
    loud = np.nonzero(np.abs(speech) > 0.02)[0]
    talk_end = 0.5 + (loud[-1] + 1) / SR  # 실제 소리가 끝난 시각 (합성 음성 뒤에 붙은 조용한 부분은 뺌)
    print(f"\n===== 질문 {qi + 1}: {q} (말 길이 {len(speech) / SR:.1f}초) =====")

    # 1) 말 끝 감지: 얼마나 조용히 기다려야 '끝'으로 볼까
    waits = {w: end_of_speech(audio, w) - talk_end for w in (300, 800)}
    # 2) 받아쓰기 (말 부분만)
    text, t_stt = transcribe(stt, audio[: int((talk_end + 0.1) * SR)])
    print(f"받아쓰기({t_stt:.2f}초): {text}")

    # 3) 답 만들기 — 흘려 받으며 첫 문장이 끝나는 시각 기록
    t0 = time.perf_counter()
    buf, first_sent, t_first_token, t_first_sent = "", None, None, None
    for piece, t in answer_stream(text):
        if t_first_token is None and piece.strip():
            t_first_token = t - t0
        buf += piece
        if first_sent is None:
            m = re.search(r"^(.+?[.?!])(\s|$)", buf.strip())
            if m:
                first_sent, t_first_sent = m.group(1), t - t0
    t_llm = time.perf_counter() - t0
    reply = buf.strip()
    first_sent = first_sent or reply
    t_first_sent = t_first_sent or t_llm
    print(f"J의 답({t_llm:.2f}초): {reply}")

    # 4) 목소리 — 첫 문장만 vs 전체
    first_audio, t_tts_first = voice.say(speakable(first_sent), voice="F1")  # 10-2 의 '읽는 말로 다듬기'
    all_audio, t_tts_all = voice.say(speakable(reply), voice="F1")
    save_wav(OUT / f"realtime_reply_{qi + 1}.wav", all_audio)

    for wait in (800, 300):
        whole = waits[wait] + t_stt + t_llm + t_tts_all
        stream = waits[wait] + t_stt + t_first_sent + t_tts_first
        rows.append((qi + 1, wait, waits[wait], t_stt, t_first_token, t_first_sent, t_llm, t_tts_first, t_tts_all, whole, stream))
    print(f"첫 문장: {first_sent} (LLM 첫 글자 {t_first_token:.2f}초 · 첫 문장 {t_first_sent:.2f}초 · "
          f"TTS 첫 문장 {t_tts_first:.2f}초 / 전체 {t_tts_all:.2f}초 · 답 소리 {len(all_audio) / SR:.1f}초)")

print("\n[말이 끝난 뒤 J의 첫 소리까지 — 초]")
print("질문 끝감지대기  끝감지  STT   LLM첫문장 LLM전체  TTS첫문장 TTS전체 | 통째로  문장 단위")
for r in rows:
    q, wait, w, s, ft, fs, la, tf, ta, whole, stream = r
    print(f" {q}    {wait:>4}ms     {w:4.2f}  {s:4.2f}   {fs:5.2f}    {la:5.2f}    {tf:5.2f}    {ta:5.2f}  | {whole:5.2f}  {stream:5.2f}")
for wait in (800, 300):
    sel = [r for r in rows if r[1] == wait]
    print(f"평균(끝감지 {wait}ms): 통째로 {np.mean([r[9] for r in sel]):.2f}초 → 문장 단위 {np.mean([r[10] for r in sel]):.2f}초")
