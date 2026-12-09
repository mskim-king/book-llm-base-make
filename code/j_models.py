"""이 책의 3장 예제가 함께 쓰는 모델 목록과 내려받기·불러오기 도우미 (표준 라이브러리 + llama-cpp-python)

모델 파일은 저장소의 models/ 폴더에 둡니다(.gitignore 로 제외).
처음 한 번:  python code/j_models.py            # 3장 예제용 모델을 내려받음 (약 5.2GB)
5장 솔라:    python code/j_models.py solar-10.7b-q4   # 약 6.5GB, CC-BY-NC-4.0
"""
from __future__ import annotations

import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"

# 이름 → (Hugging Face 저장소, 파일, 라이선스)  — 2026-12-09 확인
FILES = {
    "qwen3-0.6b-q8":   ("Qwen/Qwen3-0.6B-GGUF", "Qwen3-0.6B-Q8_0.gguf", "Apache-2.0 (Qwen 공식)"),
    "qwen3-0.6b-bf16": ("unsloth/Qwen3-0.6B-GGUF", "Qwen3-0.6B-BF16.gguf", "Apache-2.0"),
    "qwen3-0.6b-q4":   ("unsloth/Qwen3-0.6B-GGUF", "Qwen3-0.6B-Q4_K_M.gguf", "Apache-2.0"),
    "qwen3-0.6b-q2":   ("unsloth/Qwen3-0.6B-GGUF", "Qwen3-0.6B-Q2_K.gguf", "Apache-2.0"),
    "qwen3-1.7b-q8":   ("Qwen/Qwen3-1.7B-GGUF", "Qwen3-1.7B-Q8_0.gguf", "Apache-2.0 (Qwen 공식)"),
    "gemma3-1b-q4":    ("ggml-org/gemma-3-1b-it-GGUF", "gemma-3-1b-it-Q4_K_M.gguf", "Gemma 이용 약관"),
    # 5장: 업스테이지 SOLAR-10.7B-Instruct (원본 upstage/SOLAR-10.7B-Instruct-v1.0, TheBloke 가 GGUF 로 변환, 약 6.5GB)
    "solar-10.7b-q4":  ("TheBloke/SOLAR-10.7B-Instruct-v1.0-GGUF", "solar-10.7b-instruct-v1.0.Q4_K_M.gguf", "CC-BY-NC-4.0 (비상업적 이용만)"),
}
CHAPTER3 = ["qwen3-0.6b-q8", "qwen3-0.6b-bf16", "qwen3-0.6b-q4", "qwen3-0.6b-q2", "qwen3-1.7b-q8", "gemma3-1b-q4"]


def path(name: str) -> Path:
    return MODELS / FILES[name][1]


def download(name: str) -> Path:
    repo, fname, _ = FILES[name]
    dst = path(name)
    if dst.exists():
        return dst
    MODELS.mkdir(exist_ok=True)
    url = f"https://huggingface.co/{repo}/resolve/main/{fname}"
    print(f"내려받는 중: {url}")
    tmp = dst.with_suffix(".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.rename(dst)
    return dst


def load(name: str, n_ctx: int = 4096):
    """llama-cpp-python 으로 모델을 CPU에서 불러옵니다."""
    from llama_cpp import Llama
    return Llama(model_path=str(download(name)), n_ctx=n_ctx, n_threads=os.cpu_count(), verbose=False, seed=42)


if __name__ == "__main__":
    for n in (sys.argv[1:] or CHAPTER3):
        p = download(n)
        print(f"   {n:<16} {p.stat().st_size / 1e9:5.2f} GB  {FILES[n][2]}")
