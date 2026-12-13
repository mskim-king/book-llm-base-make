"""code/ 의 예제를 훑어 '90-2. 예제 코드 목록' 표를 만듭니다 (표준 라이브러리만).
사용: python tools/make_code_index.py   → 마크다운 표를 출력
장 번호는 파일 이름 앞 두 자리, 한 줄 설명은 파일 맨 위 docstring 첫 줄, 'CI 실행'은 '# ci: skip' 이 없는 것입니다.
"""
import ast
import re
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent / "code"
rows, helpers = [], []
for f in sorted(CODE.glob("*.py")):
    src = f.read_text(encoding="utf-8")
    doc = ast.get_docstring(ast.parse(src)) or ""
    first = doc.strip().splitlines()[0] if doc.strip() else "(설명 없음)"
    skip = re.search(r"^# ci: skip", src, re.M) is not None
    if re.match(r"\d{2}_", f.name):
        rows.append((f.name, first, skip))
    else:
        helpers.append((f.name, first))
print("| 장 | 파일 | 하는 일 | CI |\n|---|---|---|---|")
for name, first, skip in rows:
    first = first.replace("|", "\\|")
    print(f"| {name[:2]} | `{name}` | {first} | {'건너뜀(모델 필요)' if skip else '실행'} |")
print("\n| 도우미 파일 | 하는 일 |\n|---|---|")
for name, first in helpers:
    print(f"| `{name}` | {first.replace('|', chr(92) + '|')} |")
