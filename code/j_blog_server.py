"""15-6. 가짜 블로그 서버 — 실제 블로그에 글을 올리지 않고 발행 흐름을 시험하기 위한 이 책의 연습용 서버

WordPress REST API(POST /wp-json/wp/v2/posts)의 모양을 흉내 냈습니다. 실제 서비스와 다른 점(이 책이 정한 규칙):
  - 인증은 'Basic 사용자:앱비밀번호' 한 쌍만 받습니다(값은 가상).
  - status 는 publish · future · draft 세 가지. future 는 date(미래)가 있어야 합니다. 과거 날짜면 400 으로 거절합니다.
  - slug 가 같은 글이 이미 있으면 새로 만들지 않고 409 를 돌려줍니다(중복 발행 방지는 서버가 아니라 호출하는 쪽의 몫이라는 점을 보이려는 규칙).
  - 태그는 이름 문자열로 받습니다(실제 API 의 태그 필드 형식은 공식 문서에서 확인).
"""
import base64
import json
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

USER, SECRET = "haerin", "xxxx-demo-app-password"   # 가상의 값
NOW = datetime(2026, 12, 11, 10, 0)                  # 서버의 '지금'(예제를 같은 결과로 재현하려고 고정)


class Blog:
    def __init__(self):
        self.posts, self.log = [], []

    def handle(self, auth, body):
        want = "Basic " + base64.b64encode(f"{USER}:{SECRET}".encode()).decode()
        if auth != want:
            return 401, {"code": "rest_forbidden", "message": "인증이 필요합니다"}
        title, status, slug = body.get("title"), body.get("status", "draft"), body.get("slug")
        if not title or not body.get("content"):
            return 400, {"code": "rest_invalid_param", "message": "title·content 가 필요합니다"}
        if status not in ("publish", "future", "draft"):
            return 400, {"code": "rest_invalid_param", "message": f"status={status}"}
        if any(p["slug"] == slug for p in self.posts):
            return 409, {"code": "duplicate_slug", "message": f"slug '{slug}' 글이 이미 있습니다"}
        date = None
        if status == "future":
            date = body.get("date")
            if not date or datetime.fromisoformat(date) <= NOW:
                return 400, {"code": "rest_invalid_param", "message": "future 는 미래 date 가 필요합니다"}
        post = {"id": len(self.posts) + 101, "slug": slug, "title": title, "content": body["content"], "status": status,
                "date": date or (NOW.isoformat(timespec="minutes") if status == "publish" else None),
                "tags": body.get("tags", []), "link": f"https://blog.example/{slug}"}
        self.posts.append(post)
        self.log.append((status, slug, date))
        return 201, post


def serve(blog: Blog):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            code, out = blog.handle(self.headers.get("Authorization", ""), json.loads(self.rfile.read(n) or b"{}"))
            data = json.dumps(out, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}/wp-json/wp/v2/posts"
