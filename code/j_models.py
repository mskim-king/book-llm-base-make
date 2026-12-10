"""이 책의 3장 예제가 함께 쓰는 모델 목록과 내려받기·불러오기 도우미 (표준 라이브러리 + llama-cpp-python)

모델 파일은 저장소의 models/ 폴더에 둡니다(.gitignore 로 제외).
처음 한 번:  python code/j_models.py            # 3장 예제용 모델을 내려받음 (약 5.2GB)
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
    "qwen3-4b-q4":     ("Qwen/Qwen3-4B-GGUF", "Qwen3-4B-Q4_K_M.gguf", "Apache-2.0 (Qwen 공식)"),
    "gemma3-1b-q4":    ("ggml-org/gemma-3-1b-it-GGUF", "gemma-3-1b-it-Q4_K_M.gguf", "Gemma 이용 약관"),
    # 6장: 임베딩·재정렬 모델
    "qwen3-embed-0.6b-q8": ("Qwen/Qwen3-Embedding-0.6B-GGUF", "Qwen3-Embedding-0.6B-Q8_0.gguf", "Apache-2.0 (Qwen 공식)"),
    "bge-reranker-m3-q8":  ("gpustack/bge-reranker-v2-m3-GGUF", "bge-reranker-v2-m3-Q8_0.gguf", "Apache-2.0 (원본 BAAI/bge-reranker-v2-m3)"),
    # 11장: 사진을 보는 모델(멀티모달) — 본체 + 그림 해석기(mmproj) 두 파일이 한 쌍  (2026-12-10 확인)
    "qwen3vl-2b-q4":     ("Qwen/Qwen3-VL-2B-Instruct-GGUF", "Qwen3VL-2B-Instruct-Q4_K_M.gguf", "Apache-2.0 (Qwen 공식)"),
    "qwen3vl-2b-mmproj": ("Qwen/Qwen3-VL-2B-Instruct-GGUF", "mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf", "Apache-2.0 (Qwen 공식)"),
    "qwen3vl-4b-q4":     ("Qwen/Qwen3-VL-4B-Instruct-GGUF", "Qwen3VL-4B-Instruct-Q4_K_M.gguf", "Apache-2.0 (Qwen 공식)"),
    "qwen3vl-4b-mmproj": ("Qwen/Qwen3-VL-4B-Instruct-GGUF", "mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf", "Apache-2.0 (Qwen 공식)"),
}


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
    for n in (sys.argv[1:] or FILES):
        p = download(n)
        print(f"   {n:<16} {p.stat().st_size / 1e9:5.2f} GB  {FILES[n][2]}")
