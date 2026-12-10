"""10장 예제가 함께 쓰는 음성 도우미 — 받아쓰기(faster-whisper)·음성 합성(Supertonic 3)·채점(CER)

필요: pip install faster-whisper supertonic soundfile
모델 파일은 저장소의 models/ 폴더에 받습니다(처음 한 번, 인터넷 필요).
  - 받아쓰기: Systran/faster-whisper-{tiny,base,small} → models/whisper/
  - 음성 합성: Supertone/supertonic-3 → models/supertonic-3/
"""
import re
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
OUT = Path(__file__).resolve().parent / "out"
SR = 16000  # 받아쓰기 모델이 받는 표본 추출률(1초에 16,000개)


# ---------- 소리 다루기 ----------
def resample(x: np.ndarray, sr_from: int, sr_to: int = SR) -> np.ndarray:
    """FFT 로 표본 추출률 바꾸기 (numpy 만 사용)"""
    if sr_from == sr_to:
        return x.astype(np.float32)
    n = int(round(len(x) * sr_to / sr_from))
    X = np.fft.rfft(x)
    return (np.fft.irfft(X[: n // 2 + 1], n) * n / len(x)).astype(np.float32)


def add_noise(x: np.ndarray, snr_db: float, seed: int = 0) -> np.ndarray:
    """신호 대 잡음비(SNR)가 snr_db 가 되도록 흰 잡음을 섞기"""
    rng = np.random.default_rng(seed)
    p_sig = float(np.mean(x ** 2))
    noise = rng.standard_normal(len(x)).astype(np.float32)
    noise *= np.sqrt(p_sig / (10 ** (snr_db / 10)) / float(np.mean(noise ** 2)))
    return (x + noise).astype(np.float32)


def silence(sec: float) -> np.ndarray:
    return np.zeros(int(SR * sec), dtype=np.float32)


def save_wav(path, x: np.ndarray, sr: int = SR):
    import soundfile as sf
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), x, sr)


# ---------- 읽는 말로 다듬기 ----------
def speakable(text: str) -> str:
    """숫자·기호를 읽는 말로 바꾸는 아주 작은 규칙 모음 (이 예제에 필요한 것만)"""
    days = {"월": "월요일", "화": "화요일", "수": "수요일", "목": "목요일", "금": "금요일", "토": "토요일", "일": "일요일"}
    text = re.sub(r"(\d{1,2})/(\d{1,2})\((.)\)", lambda m: f"{m[1]}월 {m[2]}일 {days[m[3]]}", text)
    text = re.sub(r"\s?\(([월화수목금토일])\)", lambda m: f" {days[m[1]]}", text)
    text = re.sub(r"(\d{1,2}):00", lambda m: f"{'오전' if int(m[1]) < 12 else '오후'} {int(m[1]) if int(m[1]) <= 12 else int(m[1]) - 12}시", text)
    text = re.sub(r"(\d{4})-(\d{2})-(\d{2})", lambda m: f"{int(m[1])}년 {int(m[2])}월 {int(m[3])}일", text)
    digits = "공일이삼사오육칠팔구"
    text = re.sub(r"010-(\d{4})-(\d{4})", lambda m: "공일공 " + " ".join("".join(digits[int(d)] for d in g) for g in m.groups()), text)
    text = re.sub(r"(\d+)\.(\d+)%", lambda m: f"{m[1]} 점 {m[2]} 퍼센트", text)
    text = text.replace("KX-200", "케이엑스 이백")
    return text


# ---------- 음성 합성 (Supertonic 3) ----------
class Voice:
    def __init__(self, threads=None):
        from supertonic import TTS
        self.tts = TTS(model="supertonic-3", model_dir=MODELS / "supertonic-3", intra_op_num_threads=threads)
        self.sr = self.tts.sample_rate  # 44,100
        self._styles = {}

    def say(self, text, voice="F1", steps=8, speed=1.05, sr=SR, seed=0):
        """글 → 소리. (소리, 걸린 초) 를 돌려줍니다. 소리는 sr 로 바꿔서 돌려줌
        Supertonic 은 잡음에서 출발해 소리를 다듬으므로 seed 를 고정해야 같은 소리가 나옵니다"""
        np.random.seed(seed)
        if voice not in self._styles:
            self._styles[voice] = self.tts.get_voice_style(voice)
        t0 = time.perf_counter()
        wav, _ = self.tts.synthesize(text, voice_style=self._styles[voice], total_steps=steps, speed=speed, lang="ko")
        took = time.perf_counter() - t0
        x = wav.reshape(-1).astype(np.float32)
        return (resample(x, self.sr, sr) if sr else x), took


# ---------- 받아쓰기 (faster-whisper) ----------
def load_stt(size="base", threads=0):
    from faster_whisper import WhisperModel
    return WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=threads,
                        download_root=str(MODELS / "whisper"))


def transcribe(model, audio: np.ndarray, **kw):
    """소리(16kHz numpy) → 글. (글, 걸린 초)"""
    t0 = time.perf_counter()
    kw.setdefault("beam_size", 1)
    kw.setdefault("temperature", 0.0)  # 기본값은 실패하면 무작위 뽑기로 다시 시도 → 실행마다 결과가 달라짐. 0 으로 고정
    segs, _ = model.transcribe(audio, language="ko", **kw)
    text = "".join(s.text for s in segs).strip()  # segs 는 꺼내 쓸 때 실제로 계산됩니다
    return text, time.perf_counter() - t0


# ---------- 채점 ----------
def norm(s: str) -> str:
    """띄어쓰기·문장부호를 빼고 비교 (받아쓰기 채점에서 흔히 쓰는 정규화)"""
    return re.sub(r"[\s.,!?·'\"~]", "", s)


def edit_distance(a: str, b: str) -> int:
    """a 를 b 로 바꾸는 최소 횟수(바꾸기·지우기·넣기)"""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(ref: str, hyp: str) -> float:
    """글자 오류율 = 편집 거리 / 정답 글자 수"""
    r, h = norm(ref), norm(hyp)
    return edit_distance(r, h) / max(1, len(r))
