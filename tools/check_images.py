#!/usr/bin/env python3
"""이미지·수식 표준안 점검기 (_관리/이미지_수식_표준안.md 7장).

사용법:  python tools/check_images.py            # 점검 + _관리/이미지_점검.md 갱신
         python tools/check_images.py --quiet    # 요약 한 줄만 출력
generate.py 가 마지막에 자동으로 호출합니다. 페이지 내용은 바꾸지 않습니다.
기준과 예외는 tools/image_rules.yaml 에서 책마다 조정합니다.
"""
from __future__ import annotations
import re, sys, datetime as dt
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
FUN = {"comic", "chat", "quest", "atlas"}
DEFAULT = {
    "levels": {"I1": "error", "I2": "warn", "I3": "error", "I4": "error", "I5": "warn",
               "I6": "warn", "I7": "warn", "M1": "error", "M2": "warn", "M3": "warn",
               "M4": "warn", "M5": "error", "I8": "warn"},
    "exempt": {"I1": ["appendix"], "I2": ["chapter", "appendix"]},
    "extra_allowed_images": [],
}
DESC = {
    "I1": "본문 페이지에 그림이 없음", "I2": "만화형 그림(comic·chat·quest·atlas)이 없음",
    "I3": "그림 파일이 assets/ 에 없음", "I4": "대체 텍스트(![…])가 비어 있음",
    "I5": "diagrams.yaml 에 정의되지 않은 그림", "I6": "사진 아래 출처 줄 없음",
    "I7": "파일 이름 규칙(4-1) 위반", "I8": "그림의 제목·본문에 형광펜(*핵심 키워드*)이 없음", "M1": "$$ 블록 수식의 짝이 맞지 않음",
    "M2": "인라인 수식에 공백 ($ x $)", "M3": "블록 수식 앞뒤에 설명 문장이 없음",
    "M4": "블록 수식 근처에 4단 구성(① 말로·③ 숫자로)이 없음", "M5": "④ 코드로에 적은 code/ 파일이 없음",
}
HL = re.compile(r"(?<!\*)\*[^*\s](?:[^*]*[^*\s])?\*(?!\*)")
NO_HL: set = set()
IMG = re.compile(r"!\[([^\]]*)\]\(\.\./assets/([^)\s]+)\)")
NAME_OK = re.compile(r"^(ch\d{2}-|p\d{2}(-\d+)?-|photo-|illust-|intro-comic\.|cover\.|tools/)")


def load_rules() -> dict:
    rules = {k: (dict(v) if isinstance(v, dict) else list(v)) for k, v in DEFAULT.items()}
    p = ROOT / "tools" / "image_rules.yaml"
    if p.exists():
        user = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(rules.get(k), dict):
                rules[k].update(v)
            else:
                rules[k] = v
    return rules


def load_layouts() -> dict:
    p = ROOT / "tools" / "diagrams.yaml"
    if not p.exists():
        return {}
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    items = [d for d in data.get("diagrams", []) if isinstance(d, dict) and "file" in d]
    for d in items:
        title = str(d.get("title", ""))
        body = yaml.safe_dump({k: v for k, v in d.items() if k not in ("title", "file", "kicker")}, allow_unicode=True)
        if not (HL.search(title) and HL.search(body)):
            NO_HL.add(d["file"])
    return {d["file"]: d.get("layout", "") for d in items}


def page_kind(name: str) -> str:
    if name.startswith("90-"):
        return "appendix"
    if re.match(r"^\d{2}-\d+-", name):
        return "body"
    return "chapter"


def strip_code(text: str) -> str:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def check_page(path: Path, layouts: dict, rules: dict) -> tuple[str, list[tuple[str, str]]]:
    raw = path.read_text(encoding="utf-8")
    kind = page_kind(path.name)
    issues: list[tuple[str, str]] = []
    exempt = rules["exempt"]
    def add(code, detail=""):
        if rules["levels"].get(code, "off") == "off" or kind in exempt.get(code, []):
            return
        issues.append((code, detail))
    imgs = IMG.findall(raw)
    if kind != "chapter" and not imgs:
        add("I1")
    files = [f for _, f in imgs]
    if not any(layouts.get(f) in FUN or re.search(r"-(comic|chat|quest)-|intro-comic", f) for f in files):
        add("I2")
    lines = raw.split("\n")
    for alt, f in imgs:
        if not (ROOT / "assets" / f).exists():
            add("I3", f)
        if not alt.strip():
            add("I4", f)
        generated = f.endswith(".png") and not re.match(r"^(photo-|cover\.|intro-comic\.|tools/)", f)
        if generated and f not in layouts and f not in rules.get("extra_allowed_images", []) and f != "intro-comic.png":
            add("I5", f)
        if not NAME_OK.match(f):
            add("I7", f)
        if f in NO_HL:
            add("I8", f)
    for i, ln in enumerate(lines):
        m = IMG.search(ln)
        if m and m.group(2).startswith("photo-"):
            nxt = "\n".join(lines[i + 1:i + 3])
            if "<small" not in nxt and "사진:" not in nxt:
                add("I6", m.group(2))
    body = strip_code(raw)
    if body.count("$$") % 2:
        add("M1", f"$$ {body.count('$$')}개")
    for m in re.finditer(r"(?<![\$\w])\$ [^$\n]{1,80}? \$(?!\$)", body):
        add("M2", m.group(0)[:30])
    blines = body.split("\n")
    opens = [i for i, ln in enumerate(blines) if ln.strip() == "$$"][::2]
    for i in opens:
        around = [l.strip() for l in blines[max(0, i - 4):i] if l.strip()]
        if not around or around[-1].startswith("#"):
            add("M3", f"{i + 1}행 근처")
    for i in opens:
        near = "\n".join(blines[max(0, i - 15):i + 15])
        if "① 말로" not in near or "③ 숫자로" not in near:
            add("M4", f"{i + 1}행 근처")
    for ln in lines:
        if "④ 코드로" in ln:
            for f in re.findall(r"code/[\w./-]+\.py", ln):
                if not (ROOT / f).exists():
                    add("M5", f)
    return kind, issues


def main() -> None:
    quiet = "--quiet" in sys.argv
    rules, layouts = load_rules(), load_layouts()
    rows, err, warn, checked = [], 0, 0, 0
    for p in sorted((ROOT / "pages").glob("*.md")):
        head = p.read_text(encoding="utf-8")[:400]
        if "작성 중" in head:
            continue
        checked += 1
        kind, issues = check_page(p, layouts, rules)
        for code, detail in issues:
            lvl = rules["levels"].get(code, "warn")
            err += lvl == "error"; warn += lvl == "warn"
            rows.append((p.name, kind, code, lvl, detail))
    ok = checked - len({r[0] for r in rows})
    out = [f"# 이미지·수식 점검 ({dt.date.today().isoformat()})", "",
           "> `tools/check_images.py` 가 만든 파일입니다. 기준: `_관리/이미지_수식_표준안.md` 7장, 예외: `tools/image_rules.yaml`", "",
           f"- 점검한 페이지 {checked}개 · 문제없음 {ok}개 · ❌ 오류 {err}건 · ⚠ 경고 {warn}건", ""]
    if rows:
        from collections import Counter
        out += ["## 기준별 건수", "", "| 기준 | 내용 | 건수 |", "|---|---|---|"]
        for code, n in sorted(Counter(r[2] for r in rows).items()):
            out.append(f"| {code} | {DESC[code]} | {n} |")
        out += ["", "## 페이지별", "", "| 페이지 | 기준 | 등급 | 내용 |", "|---|---|---|---|"]
        for name, kind, code, lvl, detail in rows:
            mark = "❌" if lvl == "error" else "⚠"
            out.append(f"| {name} | {code} | {mark} | {DESC[code]}{(' — `' + detail + '`') if detail else ''} |")
    else:
        out += ["모든 페이지가 기준을 지킵니다. 🎉"]
    (ROOT / "_관리").mkdir(exist_ok=True)
    (ROOT / "_관리" / "이미지_점검.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"[이미지 점검] 페이지 {checked}개 · 문제없음 {ok}개 · 오류 {err}건 · 경고 {warn}건 → _관리/이미지_점검.md")
    if not quiet:
        from collections import Counter
        for code, n in sorted(Counter(r[2] for r in rows).items()):
            print(f"  {code} {DESC[code]}: {n}")


if __name__ == "__main__":
    main()
