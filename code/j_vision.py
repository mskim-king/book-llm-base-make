"""11장 예제가 함께 쓰는 '사진을 보는 모델' 도우미 (llama-cpp-python 의 MTMDChatHandler)

필요: pip install llama-cpp-python pillow   모델: python code/j_models.py qwen3vl-2b-q4 qwen3vl-2b-mmproj (4B 도 같은 방식)
사진을 보는 모델은 파일 두 개가 한 쌍입니다: 본체(LLM) + 그림 해석기(mmproj, 그림 → 토큰)
"""
import base64
import io
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from PIL import Image

import j_models

IMAGES = Path(__file__).resolve().parent / "sample_docs" / "images"


@contextmanager
def quiet():
    """그림 해석기가 C 코드에서 직접 찍는 진행 로그(stderr)를 잠시 막기"""
    fd = os.dup(2)
    with open(os.devnull, "w") as null:
        os.dup2(null.fileno(), 2)
        try:
            yield
        finally:
            os.dup2(fd, 2)
            os.close(fd)


def load_vlm(name="qwen3vl-2b", n_ctx=4096):
    from llama_cpp import Llama
    from llama_cpp.llama_chat_format import MTMDChatHandler
    with quiet():
        handler = MTMDChatHandler(clip_model_path=str(j_models.download(name + "-mmproj")), verbose=False, use_gpu=False)
        return Llama(model_path=str(j_models.download(name + "-q4")), chat_handler=handler, n_ctx=n_ctx,
                     n_threads=os.cpu_count(), verbose=False, seed=42)


def image_uri(img, max_side=None) -> str:
    """그림 → data URI. max_side 를 주면 긴 변을 그 크기로 줄임"""
    im = Image.open(img) if isinstance(img, (str, Path)) else img
    im = im.convert("RGB")
    if max_side and max(im.size) > max_side:
        r = max_side / max(im.size)
        im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def ask(llm, image, prompt, schema=None, max_tokens=400, max_side=None):
    """그림 + 질문 → (답, 걸린 초). schema 를 주면 JSON 으로 받아 dict(실패하면 None)"""
    msgs = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": image_uri(image, max_side)}},
                                         {"type": "text", "text": prompt}]}]
    kw = {"response_format": {"type": "json_object", "schema": schema}} if schema else {}
    t0 = time.perf_counter()
    with quiet():
        r = llm.create_chat_completion(msgs, max_tokens=max_tokens, temperature=0, **kw)
    took = time.perf_counter() - t0
    text = r["choices"][0]["message"]["content"].strip()
    if schema:
        try:
            return json.loads(text), took
        except json.JSONDecodeError:
            return None, took
    return text, took


def answers():
    return json.loads((IMAGES / "answers.json").read_text(encoding="utf-8"))
