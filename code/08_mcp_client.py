"""08-3. MCP로 도구 연결하기 — 서버(mcp_j_server.py)를 띄우고, 도구 목록을 받아 부르고, 내 로컬 모델에게도 그 도구를 쥐여 줍니다.

필요: pip install "mcp>=2.3,<3"   (모델 부분은 llama-cpp-python 과 qwen3-4b-q4 가 있을 때만 실행)
1부(모델 없음): 연결 → 도구 목록 → 도구 호출 → 잘못된 입력 → 끝냄 표시
2부(모델 있음): MCP 도구 목록을 Qwen3 도구 안내문으로 바꿔 모델이 고르게 하고, 실제 호출은 MCP 로
"""
import asyncio
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

HERE = Path(__file__).resolve().parent
TODO_FILE = Path(tempfile.mkdtemp()) / "todos.json"  # 예제마다 새 파일
SERVER = StdioServerParameters(command=sys.executable, args=[str(HERE / "mcp_j_server.py")],
                               env={"J_TODO_FILE": str(TODO_FILE)})


def text_of(result):
    return " ".join(c.text for c in result.content if getattr(c, "type", "") == "text")


async def part1():
    print("===== 1부: MCP 서버와 대화(모델 없음) =====")
    async with Client(SERVER) as c:
        tools = (await c.list_tools()).tools
        print(f"도구 {len(tools)}개를 받았습니다")
        for t in tools:
            props = ", ".join(f"{k}:{v.get('type')}" for k, v in t.input_schema.get("properties", {}).items())
            print(f"  - {t.name}({props}) — {t.description}")
        for title, due in [("원고 8장 마감", "2026-12-20"), ("보일러 점검 집에 있기", "2026-12-12"), ("책 반납", "")]:
            print("add_todo →", text_of(await c.call_tool("add_todo", {"title": title, "due": due})))
        print("complete_todo(2) →", text_of(await c.call_tool("complete_todo", {"todo_id": 2})))
        r = await c.call_tool("complete_todo", {"todo_id": 99})
        print(f"complete_todo(99) → is_error={r.is_error} · {text_of(r)[:60]}")
        r = await c.call_tool("add_todo", {"due": "2026-12-31"})
        print(f"add_todo(title 없음) → is_error={r.is_error} · {text_of(r).splitlines()[0][:60]}")
        r = await c.call_tool("list_todos", {})
        print("list_todos →", json.dumps(r.structured_content["result"], ensure_ascii=False))
        return tools
    

def to_qwen_tools(tools):
    """MCP 도구 설명(name·description·input_schema)을 OpenAI/Qwen 식 도구 정의로 옮깁니다."""
    return [{"type": "function", "function": {"name": t.name, "description": t.description,
                                              "parameters": t.input_schema}} for t in tools]


async def part2(tools):
    sys.path.insert(0, str(HERE))
    import j_models
    if not j_models.path("qwen3-4b-q4").exists():
        print("\n(2부 건너뜀: models/ 에 qwen3-4b-q4 가 없습니다. python code/j_models.py qwen3-4b-q4)")
        return
    print("\n===== 2부: 로컬 모델 + MCP 도구 =====")
    llm = j_models.load("qwen3-4b-q4", n_ctx=4096)
    qtools = to_qwen_tools(tools)
    system = ("너는 하린의 비서 J다. 오늘은 2026-12-10이다. 합니다체로 짧게 답한다.\n\n# Tools\n\n"
              "You may call one or more functions to assist with the user query.\n\n"
              "You are provided with function signatures within <tools></tools> XML tags:\n<tools>"
              + "".join("\n" + json.dumps(t, ensure_ascii=False) for t in qtools)
              + "\n</tools>\n\nFor each function call, return a json object with function name and arguments within "
                "<tool_call></tool_call> XML tags:\n<tool_call>\n{\"name\": <function-name>, \"arguments\": <args-json-object>}\n</tool_call>")
    async with Client(SERVER) as c:
        for q in ["12월 18일까지 치과 보험 청구서 내는 거 할 일에 넣어 줘",
                  "남은 할 일 중에 기한이 제일 빠른 게 뭐야?",
                  "책 반납은 끝냈어. 표시해 줘"]:
            msgs = [{"role": "system", "content": system}, {"role": "user", "content": q + " /no_think"}]
            print(f"\nQ. {q}")
            for _ in range(4):
                out = llm.create_chat_completion(messages=msgs, temperature=0, max_tokens=300)
                out = out["choices"][0]["message"]["content"].split("</think>")[-1].strip()
                calls = re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", out, re.S)
                if not calls:
                    print("  J:", out.replace("\n", " ")[:100])
                    break
                msgs.append({"role": "assistant", "content": out})
                res = []
                for call in calls:
                    call = json.loads(call)
                    r = await c.call_tool(call["name"], call.get("arguments", {}))
                    body = json.dumps(r.structured_content, ensure_ascii=False) if r.structured_content else text_of(r)
                    print(f"    ↳ MCP {call['name']}({json.dumps(call.get('arguments', {}), ensure_ascii=False)}) → {body[:80]}")
                    res.append(f"<tool_response>\n{body}\n</tool_response>")
                msgs.append({"role": "user", "content": "\n".join(res)})


async def main():
    tools = await part1()
    if "--no-model" not in sys.argv:
        await part2(tools)
    print(f"\n할 일 파일: {TODO_FILE.name} ({len(json.loads(TODO_FILE.read_text(encoding='utf-8')))}개 저장)")


asyncio.run(main())
