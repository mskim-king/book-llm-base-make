"""9장 에이전트 예제가 함께 쓰는 도우미 (표준 라이브러리만, 모델 호출은 llama-cpp-python 객체를 받아서)

- 도구: 메모 검색·파일 목록·파일 읽기·계산기 (08-2에서 만든 것과 같은 방식, 고친 설계의 설명)
- Qwen3 도구 안내문 만들기, <tool_call> 읽기, 도구 루프
- Graph: 노드와 화살표(조건 분기 포함)로 일의 순서를 정하는 아주 작은 워크플로 엔진 (09-2)
"""
from __future__ import annotations

import ast
import json
import operator
import re
import time
from pathlib import Path

DOCS = Path(__file__).resolve().parent / "sample_docs"
TEXT_EXT = {".md", ".csv", ".eml"}
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.USub: operator.neg}


# ---------------- 도구 ----------------
def calculator(expression: str) -> str:
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.operand))
        raise ValueError("숫자와 + - * / 만 쓸 수 있습니다")
    v = ev(ast.parse(expression.replace(",", ""), mode="eval").body)
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"


def _files():
    return [f for f in sorted(DOCS.iterdir()) if f.suffix in TEXT_EXT and f.name != "README.md"]


def search_notes(query: str) -> str:
    words = [w for w in re.split(r"\s+", query) if len(w) >= 2]
    hits = []
    for f in _files():
        for line in f.read_text(encoding="utf-8").splitlines():
            score = sum(w in line for w in words)
            if score:
                hits.append((score, f.name, line.strip()))
    hits.sort(key=lambda h: -h[0])
    return "\n".join(f"[{n}] {l}" for _, n, l in hits[:4]) or "검색 결과 없음"


def list_files() -> str:
    return "\n".join(f.name for f in _files())


def read_file(name: str) -> str:
    p = (DOCS / name).resolve()
    if DOCS.resolve() not in p.parents or p.suffix not in TEXT_EXT or not p.exists():
        return "거부: 없는 파일이거나 허용된 폴더 밖의 파일입니다"
    return p.read_text(encoding="utf-8")[:1200]


FUNCS = {"calculator": calculator, "search_notes": search_notes, "list_files": list_files, "read_file": read_file}


def fn(name, desc, props=None, req=None):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props or {}, "required": req or []}}}


S = {"type": "string"}
TOOL_DEFS = [
    fn("search_notes", "하린의 메모·메일·일정표·회의록에서 찾습니다. 하린에 대한 사실(금액·날짜·장소)은 모르면 먼저 "
       "이 도구로 찾습니다. query 는 핵심 낱말 1~2개. 예: 관리비", {"query": S}, ["query"]),
    fn("calculator", "숫자 계산은 반드시 이 도구로 합니다. 식에는 숫자와 + - * / 만 씁니다. 예: 184000*3",
       {"expression": S}, ["expression"]),
    fn("list_files", "읽을 수 있는 파일 이름 목록을 돌려줍니다. 파일 이름을 모르면 먼저 부릅니다."),
    fn("read_file", "list_files 로 확인한 파일 하나를 통째로 읽습니다. 예: meeting_2026-12-08_weekly.md",
       {"name": S}, ["name"]),
]


def run_tool(name, args):
    if name not in FUNCS:
        return f"오류: '{name}' 이라는 도구는 없습니다"
    try:
        return FUNCS[name](**(args or {}))
    except Exception as e:
        return f"오류: {e}"


# ---------------- 모델 호출 ----------------
def tool_system(base: str, tools=TOOL_DEFS) -> str:
    """Qwen3 채팅 템플릿과 같은 도구 안내문"""
    return (base + "\n\n# Tools\n\nYou may call one or more functions to assist with the user query.\n\n"
            "You are provided with function signatures within <tools></tools> XML tags:\n<tools>"
            + "".join("\n" + json.dumps(t, ensure_ascii=False) for t in tools)
            + "\n</tools>\n\nFor each function call, return a json object with function name and arguments within "
              "<tool_call></tool_call> XML tags:\n<tool_call>\n{\"name\": <function-name>, \"arguments\": <args-json-object>}\n</tool_call>")


def chat(llm, messages, max_tokens=400):
    r = llm.create_chat_completion(messages=messages, temperature=0, max_tokens=max_tokens)
    return r["choices"][0]["message"]["content"].split("</think>")[-1].strip()


def json_chat(llm, system, user, schema, max_tokens=500):
    r = llm.create_chat_completion(messages=[{"role": "system", "content": system},
                                             {"role": "user", "content": user + " /no_think"}],
                                   temperature=0, max_tokens=max_tokens,
                                   response_format={"type": "json_object", "schema": schema})
    try:
        return json.loads(r["choices"][0]["message"]["content"])
    except json.JSONDecodeError:  # 한도에 걸려 잘린 JSON 등 — 부른 쪽에서 대신할 값을 정함
        return None


def parse_calls(text):
    out = []
    for c in re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, re.S):
        try:
            out.append(json.loads(c))
        except json.JSONDecodeError:
            out.append({"name": "(JSON 오류)", "arguments": {}})
    return out


def tool_loop(llm, question, system, max_steps=5, log=None):
    """08-2의 도구 루프. log 목록에 실행한 도구를 적어 둡니다."""
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": question + " /no_think"}]
    for _ in range(max_steps):
        out = chat(llm, msgs)
        calls = parse_calls(out)
        if not calls:
            return out
        msgs.append({"role": "assistant", "content": out})
        res = []
        for c in calls:
            r = run_tool(c.get("name"), c.get("arguments", {}))
            if log is not None:
                log.append(f"{c.get('name')}({json.dumps(c.get('arguments', {}), ensure_ascii=False)})")
            res.append(f"<tool_response>\n{r}\n</tool_response>")
        msgs.append({"role": "user", "content": "\n".join(res)})
    return "(단계 한도 초과)"


def has_all(text, golds):
    """golds 의 각 항목('a|b' 는 a 또는 b)이 모두 들어 있는지와 빠진 항목"""
    t = text.replace(" ", "").replace(",", "")
    miss = [g for g in golds if not any(x.replace(" ", "").replace(",", "") in t for x in g.split("|"))]
    return not miss, miss


# ---------------- 아주 작은 그래프 워크플로 엔진 (09-2) ----------------
END = "__끝__"


class Graph:
    """노드(함수)와 화살표로 일의 순서를 정합니다. 노드는 state(dict)를 받아 바꿀 값을 dict 로 돌려줍니다."""

    def __init__(self):
        self.nodes, self.edges, self.cond = {}, {}, {}

    def add_node(self, name, func):
        self.nodes[name] = func

    def add_edge(self, a, b):
        self.edges[a] = b

    def add_conditional(self, a, router):
        """router(state) 가 다음 노드 이름을 돌려줍니다"""
        self.cond[a] = router

    def run(self, state, start, max_steps=20, checkpoint=None, trace=None):
        node = state.get("_next", start)
        steps = 0
        while node != END:
            steps += 1
            if steps > max_steps:
                raise RuntimeError(f"단계 한도({max_steps}) 초과 — 무한 반복을 막았습니다")
            t0 = time.perf_counter()
            update = self.nodes[node](state) or {}
            state.update(update)
            nxt = self.cond[node](state) if node in self.cond else self.edges.get(node, END)
            if trace is not None:
                trace.append((node, nxt, round(time.perf_counter() - t0, 2)))
            state["_next"] = nxt
            if checkpoint:  # 노드가 끝날 때마다 상태를 파일에 저장 → 중간에 멈춰도 이어서 실행
                Path(checkpoint).write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
            node = nxt
        return state
