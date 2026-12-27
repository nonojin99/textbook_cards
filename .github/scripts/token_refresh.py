"""5개 계정 토큰 자동 갱신(2026-12-27, 사용자 요청 — 본계정 토큰 만료로 일주일 게시가 멈춘 뒤 같은 작업을 이 저장소에도).

토큰 종류에 따라:
  · Instagram Login 토큰(IG…): graph.instagram.com refresh_access_token 으로 60일 연장.
  · Facebook Login 토큰(EAA…): debug_token 으로 만료일을 본다. 만료 없음(페이지·시스템 사용자 토큰)이면 할 일 없음.
    만료가 있으면 FB_APP_ID·FB_APP_SECRET 이 있을 때 fb_exchange_token 으로 60일 장기 토큰으로 바꾼다.
    둘이 없으면 남은 날짜만 알리고(14일 이하이면 실패로 끝내 알림) 사람이 다시 발급한다.
새 값은 gh secret set 으로 IG_<KEY>_ACCESS_TOKEN 에 저장한다(SECRETS_PAT 필요). 토큰은 출력하지 않는다.
이미 만료된 토큰과 발급 24시간 안의 IG 토큰은 갱신되지 않는다.
"""
import os, subprocess, sys, time
from ig import FB, IGB, accounts, call, ApiError

pat = os.environ.get("SECRETS_PAT", "").strip()
repo = os.environ.get("GITHUB_REPOSITORY", "")
app_id, app_secret = os.environ.get("FB_APP_ID", "").strip(), os.environ.get("FB_APP_SECRET", "").strip()
WARN_DAYS = 14


def save(key, new):
    print(f"::add-mask::{new}")
    if not pat:
        raise ApiError(0, "SECRETS_PAT 이 없어 새 토큰을 저장하지 못함")
    p = subprocess.run(["gh", "secret", "set", f"IG_{key.upper()}_ACCESS_TOKEN", "--repo", repo],
                       input=new, text=True, capture_output=True, env={**os.environ, "GH_TOKEN": pat})
    if p.returncode != 0:
        raise ApiError(0, f"Secret 저장 실패(PAT 권한·만료 확인): {p.stderr.strip()[:200]}")


bad = 0
for key, acc in accounts().items():
    tok = acc["token"]
    try:
        if not tok:
            raise ApiError(0, f"secret IG_{key.upper()}_ACCESS_TOKEN 없음")
        if tok.startswith("IG"):
            r = call(IGB.rsplit("/", 1)[0], "GET", "refresh_access_token", tok, grant_type="ig_refresh_token")
            save(key, r["access_token"])
            print(f"{key}: IG 토큰 갱신 — 약 {int(r.get('expires_in', 0)) // 86400}일")
            continue
        d = call(FB, "GET", "debug_token", tok, input_token=tok).get("data", {})
        exp = int(d.get("expires_at") or 0)
        if not d.get("is_valid", True):
            raise ApiError(0, "토큰이 이미 유효하지 않음 — 다시 발급 필요")
        if exp == 0:
            print(f"{key}: 만료 없는 토큰 — 할 일 없음")
            continue
        left = (exp - time.time()) / 86400
        if app_id and app_secret:
            r = call(FB, "GET", "oauth/access_token", tok, grant_type="fb_exchange_token",
                     client_id=app_id, client_secret=app_secret, fb_exchange_token=tok)
            save(key, r["access_token"])
            print(f"{key}: Facebook 토큰 연장(이전 남은 기간 {left:.0f}일)")
        elif left <= WARN_DAYS:
            raise ApiError(0, f"만료까지 {left:.0f}일 — FB_APP_ID·FB_APP_SECRET 을 넣거나 토큰을 다시 발급하세요")
        else:
            print(f"{key}: 만료까지 {left:.0f}일(자동 연장하려면 FB_APP_ID·FB_APP_SECRET 필요)")
    except (ApiError, KeyError) as e:
        bad += 1
        print(f"::error::{key}: {e}")
sys.exit(1 if bad else 0)
