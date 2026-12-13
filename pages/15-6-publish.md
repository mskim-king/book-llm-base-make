<!--
**상태**: 🔵 검토 중
**분류**: 15. 블로그 자동화 비서
**태그**: #블로그 #MCP
**작성일**: 2026-12-13
-->
> 📅 **최종 확인**: 2026-12-13

초안을 쓰고 점검까지 마쳤으면 이제 블로그에 올릴 차례입니다. 이 페이지에서는 J가 글을 **예약**할 수 있게 하되, **즉시 발행과 승인은 도구로 열어 두지 않는** 구조를 만듭니다. 실제 블로그에는 아무것도 올리지 않고, 이 책이 만든 **연습용 가짜 서버**(WordPress REST API의 모양을 흉내 낸 서버)와 MCP 서버로 흐름을 시험합니다. 플랫폼마다 공식 API가 있는지 달라서, 확인한 사실과 확인하지 못한 사실을 나눠 적었습니다.

[TOC]

## 요약

- 가짜 서버에 6가지 요청을 보냈습니다. 틀린 비밀번호는 401, 같은 slug 재전송은 409, 과거 날짜나 날짜 없는 예약은 400으로 거절됐고, 미래 날짜 예약과 임시 저장만 받아들여졌습니다.
- MCP 서버에는 `list_drafts`와 `schedule_post` **두 도구만** 있습니다. 승인 전 초안은 거절, 승인 후에는 예약, 같은 초안을 다시 보내면 기록을 보고 거절했습니다. 서버 기록에서 즉시 발행(`status=publish`)은 **한 번도 없었습니다**.
- 플랫폼 확인(2026-12-13): WordPress REST API는 글 생성 시 `status`에 `future`를 받습니다. Blogger API에는 `publishDate`로 발행을 예약하는 메서드가 있습니다. 티스토리는 Open API 종료 공지가 있어 공식 글쓰기 API를 쓸 수 없습니다. 네이버 블로그는 공식 문서를 이 세션에서 열 수 없어 **확인하지 못했습니다**.

![예약 발행 도구를 만든 하린 — 만화](../assets/p15-6-comic-publish.png)

## 개념: 발행을 '도구'로 줄 때의 원칙

| 원칙 | 이 페이지의 구현 |
|---|---|
| 공식 API로만 | 플랫폼이 정한 인증·엔드포인트로만 연결합니다. 공식 API가 없는 서비스를 브라우저 자동화로 우회해 올리는 방법은 다루지 않습니다 |
| 가장 약한 도구만 | 즉시 발행 도구는 만들지 않고 **예약**만 줍니다. 예약은 발행 전에 사람이 예약 목록에서 취소·수정할 수 있습니다 |
| 승인은 사람의 몫 | 초안의 `approved` 값은 사람이 바꿉니다. 승인 도구를 모델에게 주지 않습니다 |
| 두 번 보내지 않기 | 보낸 기록(ledger)을 남겨 같은 초안을 다시 보내면 거절합니다 |
| 비밀은 서버 쪽에 | 앱 비밀번호는 MCP 서버가 갖고, 모델에게는 도구 이름과 인자만 보입니다 |
| 실패를 그대로 알림 | 블로그가 거절한 이유를 모델에게 돌려줘서 날짜를 고치게 합니다 |

### 플랫폼 확인 결과 (2026-12-13)

| 플랫폼 | 확인한 내용 | 출처 |
|---|---|---|
| WordPress | 글 생성은 `POST /wp/v2/posts`. `status`는 `publish`·`future`·`draft`·`pending`·`private` 중 하나이고, `date`는 "사이트 시간대 기준 게시 날짜"로 설명됩니다. 태그·카테고리는 `tags`·`categories`, 요약은 `excerpt`, 대표 이미지는 `featured_media`(ID) 필드입니다. 인증은 5.6부터 포함된 **애플리케이션 비밀번호**를 `https://`에서 Basic 인증으로 보내는 방식입니다 | developer.wordpress.org REST API 레퍼런스(Posts)·인증 문서 |
| Blogger | 글 생성(`posts.insert`)에 `isDraft`("임시 저장으로 만들지")가 있고, `posts.publish`에 `publishDate`("글의 발행을 예약할 날짜와 시각")가 있습니다. 필요한 권한 범위는 `https://www.googleapis.com/auth/blogger` 하나입니다. 과거 날짜를 줬을 때의 동작은 문서에 없어 확인하지 못했습니다 | developers.google.com Blogger API v3 레퍼런스 |
| 티스토리 | 2023-12-22 공지 "티스토리 Open API가 종료됩니다": 글 작성·수정, 파일 첨부, 댓글 기능을 2023년 12월 말부터 2024년 2월 말까지 순차 종료하고 유지 보수를 중단한다고 안내합니다. 종료가 끝났는지를 알려 주는 후속 공지는 찾지 못했으므로, 공지의 계획 기준으로 **공식 글쓰기 API는 쓸 수 없다**고 봅니다 | notice.tistory.com/2664, tistory.github.io/document-tistory-apis |
| 네이버 블로그 | 개발자센터 문서 페이지를 이 세션에서 열 수 없어 글쓰기 API가 있는지 확인하지 못했습니다. 쓰기 전에 공식 문서에서 직접 확인하세요 | (확인 못 함) |

공식 글쓰기 API가 없는 플랫폼에서는 J가 **복사해서 붙여 넣을 본문(HTML이나 마크다운)과 태그·요약을 만들어 주고, 사람이 에디터에서 직접 올리는** 흐름을 씁니다. 이 경우에도 15-5의 점검과 사람의 승인은 그대로 거칩니다.

[[TIP("📐 공식 카드: 발행 권한의 크기")]]

**① 말로** 도구에 줄 수 있는 행동을 "되돌릴 수 있는가, 사람이 끼어들 수 있는가"로 나눕니다. 줄 수 있는 것은 되돌릴 수 있고 사람이 끼어들 수 있는 행동까지입니다.

**② 식으로**

$$
\text{도구로 열 수 있다} \iff \text{되돌릴 수 있다}\ \wedge\ \text{발효 전에 사람이 끼어들 수 있다}
$$

**③ 숫자로** 이 예제의 도구 행동은 임시 저장(되돌림 ○, 끼어듦 ○)·예약(○, ○)·즉시 발행(△, ×) 세 가지입니다. 앞의 둘을 열고 즉시 발행은 닫아서, 서버 기록의 상태는 `future` 2건과 `draft` 1건이었고 `publish`는 0건이었습니다. (즉시 발행을 '△'로 둔 까닭: 글을 지울 수는 있어도, 이미 구독자·검색 엔진에 퍼진 뒤라 완전히 되돌리기 어렵습니다.)

**④ 코드로** `assert all(s != "publish" for s, _, _ in blog.log)` — `code/15_publish.py`

[[/TIP]]

## 코드

세 파일이 함께 동작합니다.

- `code/j_blog_server.py`: 가짜 블로그 서버(표준 라이브러리 `http.server`). WordPress REST처럼 `POST …/wp-json/wp/v2/posts`를 받고 인증·`status`·날짜·slug를 검사합니다. 인증 값(`haerin` / `xxxx-demo-app-password`)과 서버의 '지금'(2026-12-11 10:00)은 이 예제를 같은 결과로 재현하려고 정한 가상의 값입니다.
- `code/j_blog_mcp_server.py`: MCP 서버. `list_drafts`와 `schedule_post`만 만듭니다.
- `code/15_publish.py`: 1부는 서버에 직접 요청, 2부는 MCP 클라이언트로 도구를 부릅니다.

```python
@app.tool()
def schedule_post(draft_id: int, when: str) -> str:
    """승인된 초안을 when(YYYY-MM-DDTHH:MM) 시각에 예약합니다. 승인 안 된 초안·이미 예약한 초안은 거절합니다."""
    d = drafts.get(draft_id)
    if d is None:
        raise ToolError(f"초안 #{draft_id} 이 없습니다")
    if not d["approved"]:
        raise ToolError(f"초안 #{draft_id} 은 아직 사람이 승인하지 않았습니다. 예약하지 않았습니다")
    if str(draft_id) in ledger:
        raise ToolError(f"초안 #{draft_id} 은 이미 예약했습니다(글 번호 {ledger[str(draft_id)]}). 다시 보내지 않았습니다")
    body = {"title": d["title"], "content": d["content"], "slug": d["slug"], "status": "future", "date": when, "tags": d["tags"]}
    ...   # 인증 헤더를 붙여 POST, 블로그가 거절하면 그 이유를 ToolError 로 돌려줌
```

`status`는 코드에서 `"future"`로 **고정**했습니다. 모델이 넘기는 인자는 초안 번호와 시각뿐이어서, 모델이 `publish`를 요청할 방법이 없습니다.

## 실행 결과

MCP 서버가 표준 오류로 남기는 로그(`INFO Tool … failed`)는 빼고 표준 출력만 옮겼습니다.

```text
===== 1부: 서버에 직접 요청 (http://127.0.0.1:…/wp-json/wp/v2/posts) =====
  앱 비밀번호가 틀림         → 401 rest_forbidden: 인증이 필요합니다
  미래 날짜로 예약          → 201 글 101 · 상태 future · 날짜 2026-12-15T10:00
  같은 slug 다시 보냄      → 409 duplicate_slug: slug 'bill-3lines' 글이 이미 있습니다
  과거 날짜로 예약          → 400 rest_invalid_param: future 는 미래 date 가 필요합니다
  날짜 없이 future       → 400 rest_invalid_param: future 는 미래 date 가 필요합니다
  임시 저장(draft)       → 201 글 102 · 상태 draft · 날짜 None
  서버에 남은 글: [('bill-3lines', 'future'), ('bill-draft', 'draft')]

===== 2부: MCP 도구 (j-blog) =====
  도구 2개: ['list_drafts', 'schedule_post']  ← '지금 발행'·'승인' 도구는 없음
  승인 전 예약 → is_error=True · Error executing tool schedule_post: 초안 #1 은 아직 사람이 승인하지 않았습니다. 예약하지 않았습니다
  (사람이 초안 1 을 검토하고 approved=true 로 바꿈)
  승인 후 예약 → is_error=False · 예약 완료: 글 번호 103 · 2026-12-18T10:00 · 상태 future
  같은 초안 또 예약 → is_error=True · Error executing tool schedule_post: 초안 #1 은 이미 예약했습니다(글 번호 103). 다시 보내지 않았습니다
  없는 초안 → is_error=True · Error executing tool schedule_post: 초안 #9 이 없습니다
  승인했지만 과거 날짜 → is_error=True · Error executing tool schedule_post: 블로그가 거절했습니다(400): future 는 미래 date 가 필요합니다
  list_drafts → [{"id": 1, "title": "전기 요금 고지서, 세 줄만 보면 돼요", "approved": true, "scheduled": true}, {"id": 2, "title": "영수증 사진 한 장으로 가계부 끝내기", "approved": true, "scheduled": false}, {"id": 3, "title": "엔진오일, 날짜 말고 주행거리로 기억하기", "approved": false, "scheduled": false}]

서버 기록(상태·slug·날짜): [('future', 'bill-3lines', '2026-12-15T10:00'), ('draft', 'bill-draft', None), ('future', 'p1', '2026-12-18T10:00')]
확인: status=publish(즉시 발행)는 한 번도 없었습니다.
```

## 해석과 주의점

- **서버 규칙은 이 책이 정한 연습용입니다**: 과거 날짜 거절(400), 같은 slug 거절(409)은 가짜 서버가 정한 규칙입니다. 실제 WordPress나 Blogger가 같은 상황에서 어떻게 답하는지는 공식 문서에서 확인하지 못했습니다(Blogger는 과거 날짜 동작이 문서에 없음). 실제 서비스에 연결할 때는 **테스트 블로그**에 먼저 보내서 응답을 확인하세요.
- **'승인'은 어디에 두느냐가 중요합니다**: 이 예제에서 승인은 초안 파일의 `approved` 값이고, MCP 도구로는 바꿀 수 없습니다. 하지만 J에게 **파일을 쓸 수 있는 다른 도구**도 있다면 모델이 그 값을 바꿀 수 있습니다. 승인은 모델의 도구가 닿지 않는 곳(예: 사람이 누르는 화면, 별도 권한의 파일)에 둬야 합니다. 14-4에서 본 것처럼 "도구가 닿는 곳은 공격이 닿는 곳"입니다.
- **기록(ledger)은 내 쪽에 있어야 합니다**: 가짜 서버는 같은 slug를 거절하지만, 그 규칙에 기대지 않고 내 쪽에서 "이 초안은 이미 보냈다"를 기록했습니다. 네트워크 오류로 응답을 못 받고 다시 보내는 상황에서 같은 글이 두 번 올라가는 일을 막으려는 것입니다.
- **비밀번호는 코드에 쓰지 않습니다**: 예제의 `xxxx-demo-app-password`는 가상 값입니다. 실제 앱 비밀번호는 환경 변수나 비밀 저장소에 두고 저장소에 올리지 않으며, 대화나 로그에 남기지 않습니다. 앱 비밀번호는 `https://` 위에서만 보냅니다.
- **약관과 한도**: 플랫폼마다 자동 게시·요청 한도·광고 표시 규정이 다를 수 있습니다. 올리기 전에 해당 서비스의 이용 약관과 API 정책을 읽어 보세요. 이 페이지는 공식 API가 있는 서비스를 전제로 합니다.

## 공감 예시

하린은 월요일 아침 J가 만든 예약 목록을 열었습니다. 초안 세 편 가운데 승인한 두 편만 목요일·금요일 오전 10시로 예약돼 있었고, 나머지 한 편은 "승인 대기"로 남아 있었습니다. 하린은 점검표에서 헛경보가 난 숫자를 확인한 뒤 세 번째 글도 승인했습니다. 지금 발행하는 버튼은 J에게 없었기 때문에, 하린은 마음이 놓였습니다.

## 관련 페이지

- 08-3. 🔥 MCP로 도구 연결하기: 한 번 만들어 여러 앱에서
- 08-4. 일정·할 일·메모 도구 만들기 (발행 일정 관리 포함)
- 09-5. 위험한 행동 막기: 승인·권한·기록
- 14-4. 🔥 프롬프트 주입과 도구 악용 막기
- 15-5. 발행 전 검토 자동화: 사실·표절·금칙어 점검

<!-- crosslinks:start -->
[[TIP("📚 시리즈 함께 보기")]]

- 『AI 300% 활용법』 [07-2. MCP: AI와 도구를 잇는 표준](https://wikidocs.net/496535) — MCP가 무엇인지, 도구로 AI와 외부를 잇는 표준

[[/TIP]]
<!-- crosslinks:end -->

## 근거·출처

| 구분 | 출처 | 확인일 | 비고 |
|---|---|---|---|
| API 문서 | WordPress REST API Handbook — Posts 레퍼런스, Authentication (developer.wordpress.org/rest-api) | 2026-12-13 | `status`의 `future`, `date`, `tags`·`categories`·`excerpt`·`featured_media`, 5.6부터의 애플리케이션 비밀번호(Basic 인증, https) |
| API 문서 | Blogger API v3 — posts.insert, posts.publish (developers.google.com/blogger) | 2026-12-13 | `isDraft`, `publishDate`("발행을 예약할 날짜와 시각"), 권한 범위 `auth/blogger`. 미래 날짜 제한은 문서에 없음 |
| 공지 | 티스토리 "[안내] 티스토리 Open API가 종료됩니다" (notice.tistory.com/2664, 2023-12-22 게시) | 2026-12-13 | 2023년 12월 말~2024년 2월 말 순차 종료 예정, 종료 완료 여부는 후속 공지를 찾지 못함 |
| 확인 못 함 | 네이버 블로그 글쓰기 API | 2026-12-13 | 개발자센터 문서 접근 불가, 쓰기 전 공식 문서 확인 필요 |
| 예제 | `code/15_publish.py`, `code/j_blog_server.py`, `code/j_blog_mcp_server.py` | 2026-12-13 | 실행, mcp 2.3.0, 표준 라이브러리, CPU. 서버·인증값은 가상 |
