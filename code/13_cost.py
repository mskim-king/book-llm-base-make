"""13-5. 비용 계산 — 내 PC 로 돌릴 때(전기·장비)와 API 를 쓸 때를 같은 사용량으로 비교 (표준 라이브러리만)

아래 '가정' 값은 예시입니다. 실제 값으로 바꿔서 쓰세요.
- 전기 요금: 한국전력 요금표(주택용·누진 구간)를 확인해 kWh 당 단가를 넣습니다.
- API 가격: 쓰려는 서비스의 공식 가격 페이지에서 100만 토큰당 입력·출력 가격을 확인해 넣습니다.
- 처리 속도: 13-2·13-3 에서 잰 내 PC 의 초당 토큰을 넣습니다.
"""

# ── 가정(바꿔서 쓰는 값) ─────────────────────────────────────────
REQ_PER_DAY = 200          # 하루 요청 수 (J 에게 묻는 횟수)
IN_TOK, OUT_TOK = 1500, 200  # 요청 하나당 입력·출력 토큰 (시스템 프롬프트·검색 문서 포함)
DAYS = 30                  # 한 달

PC_PRICE = 900_000         # 장비 값(원) — 이미 있는 PC 라면 0
PC_YEARS = 3               # 몇 년 쓸지
EXTRA_WATT = 65            # 추론할 때 늘어나는 소비전력(W) — 멀티탭 전력계로 재 보기
IDLE_WATT = 15             # 켜 두기만 할 때 소비전력(W), 24시간 켜 둘 때만 계산
ALWAYS_ON = True           # 집 서버처럼 24시간 켜 둘 것인가
KWH_PRICE = 150            # kWh 당 전기 요금(원) — 가정
PREFILL_TPS = 200          # 입력을 읽는 속도(토큰/초) — 13-3 에서 잰 값(1.7B Q8, 1056토큰 5.2초)
DECODE_TPS = 23            # 답을 쓰는 속도(토큰/초) — 13-4 에서 잰 값(1.7B Q8, 4코어)

API_IN_PER_M = 1_000       # API 입력 100만 토큰당 가격(원) — 가정
API_OUT_PER_M = 4_000      # API 출력 100만 토큰당 가격(원) — 가정
CACHE_HIT = 0.0            # API 프롬프트 캐시 적중 비율(0~1) — 같은 앞부분 재사용
CACHE_DISCOUNT = 0.9       # 캐시 적중 입력의 할인율 — 가정, 서비스마다 다름


def local_month():
    sec_per_req = IN_TOK / PREFILL_TPS + OUT_TOK / DECODE_TPS
    busy_h = REQ_PER_DAY * sec_per_req / 3600 * DAYS
    kwh = busy_h * EXTRA_WATT / 1000 + (24 * DAYS * IDLE_WATT / 1000 if ALWAYS_ON else 0)
    power = kwh * KWH_PRICE
    equip = PC_PRICE / (PC_YEARS * 12)
    return sec_per_req, busy_h, kwh, power, equip


def api_month():
    tin = REQ_PER_DAY * IN_TOK * DAYS
    tout = REQ_PER_DAY * OUT_TOK * DAYS
    cost_in = tin / 1e6 * API_IN_PER_M * (1 - CACHE_HIT * CACHE_DISCOUNT)
    cost_out = tout / 1e6 * API_OUT_PER_M
    return tin, tout, cost_in, cost_out


if __name__ == "__main__":
    sec, busy_h, kwh, power, equip = local_month()
    print(f"[사용량] 하루 {REQ_PER_DAY}번 × (입력 {IN_TOK} + 출력 {OUT_TOK}토큰) × {DAYS}일")
    print(f"\n[내 PC] 요청 하나 {sec:.0f}초 → 한 달 계산 시간 {busy_h:.1f}시간")
    print(f"  전기 {kwh:.1f}kWh × {KWH_PRICE}원 = {power:,.0f}원  (24시간 켜 둠: {ALWAYS_ON})")
    print(f"  장비 {PC_PRICE:,}원 ÷ {PC_YEARS * 12}개월 = {equip:,.0f}원")
    print(f"  합계 {power + equip:,.0f}원/월")

    tin, tout, cin, cout = api_month()
    print(f"\n[API] 입력 {tin / 1e6:.1f}M 토큰 {cin:,.0f}원 + 출력 {tout / 1e6:.1f}M 토큰 {cout:,.0f}원 = {cin + cout:,.0f}원/월")

    print("\n[하루 요청 수에 따라]")
    print("  요청/일   내 PC(원/월)   API(원/월)   싼 쪽    하루 계산 시간")
    base = REQ_PER_DAY
    for n in [20, 100, 200, 500, 1000, 3000]:
        REQ_PER_DAY = n
        _, bh, _, pw, eq = local_month()
        _, _, ci, co = api_month()
        cheap = "내 PC" if pw + eq < ci + co else "API"
        warn = "  ← 하루 계산 시간이 24시간을 넘음" if bh / DAYS > 24 else ""
        print(f"  {n:>6}   {pw + eq:>11,.0f}   {ci + co:>10,.0f}   {cheap:<6}  {bh / DAYS:.1f}시간{warn}")
    REQ_PER_DAY = base

    # 손익분기: 장비 값을 몇 달이면 API 요금 차이로 돌려받나
    _, _, _, pw, _ = local_month()
    _, _, ci, co = api_month()
    gap = (ci + co) - pw
    if gap > 0:
        print(f"\n[손익분기] 장비 {PC_PRICE:,}원 ÷ (API {ci + co:,.0f} − 전기 {pw:,.0f}) = {PC_PRICE / gap:.0f}개월")
    else:
        print("\n[손익분기] 이 사용량에서는 전기 요금만으로도 API 보다 비쌉니다")
