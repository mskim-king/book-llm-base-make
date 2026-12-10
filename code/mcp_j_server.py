"""08-3. J의 할 일 MCP 서버 — 어떤 MCP 클라이언트(데스크톱 앱, IDE, 내 파이썬 코드)에서든 같은 도구를 쓸 수 있습니다.

실행은 클라이언트가 합니다: 08_mcp_client.py 가 이 파일을 하위 프로세스로 띄우고 표준 입출력(stdio)으로 대화합니다.
필요: pip install "mcp>=2.3,<3"   (2026-12-10 확인, mcp 2.x 에서 FastMCP 는 MCPServer 로 이름이 바뀜)
할 일은 J_TODO_FILE 환경 변수가 가리키는 JSON 파일(기본: code/out/todos.json)에 저장합니다.
"""
import json
import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

FILE = Path(os.environ.get("J_TODO_FILE", Path(__file__).resolve().parent / "out" / "todos.json"))
app = MCPServer("j-todo")


def _load() -> list[dict]:
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else []


def _save(items: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


@app.tool()
def add_todo(title: str, due: str = "") -> str:
    """할 일을 하나 추가합니다. due 는 YYYY-MM-DD 형식(없으면 빈 칸)."""
    items = _load()
    new_id = max((t["id"] for t in items), default=0) + 1
    items.append({"id": new_id, "title": title, "due": due, "done": False})
    _save(items)
    return f"#{new_id} '{title}' 추가 (기한 {due or '없음'})"


@app.tool()
def list_todos(include_done: bool = False) -> list[dict]:
    """할 일 목록을 기한 순으로 돌려줍니다. include_done=True 이면 끝낸 일도 포함."""
    items = [t for t in _load() if include_done or not t["done"]]
    return sorted(items, key=lambda t: t["due"] or "9999")


@app.tool()
def complete_todo(todo_id: int) -> str:
    """번호(todo_id)로 할 일을 끝냄 표시합니다. 지우지는 않습니다."""
    items = _load()
    for t in items:
        if t["id"] == todo_id:
            t["done"] = True
            _save(items)
            return f"#{todo_id} '{t['title']}' 끝냄"
    raise ToolError(f"#{todo_id} 번 할 일이 없습니다")  # 예상한 실패: 메시지가 모델에게 전달됨


if __name__ == "__main__":
    app.run()  # 기본 전송 방식: stdio
