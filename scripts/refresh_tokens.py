"""인스타그램·스레드 장기 액세스 토큰 갱신 → GitHub Secrets 업데이트 (토큰은 로그에 찍지 않음)."""
from __future__ import annotations

import os
import subprocess
import sys

import requests

JOBS = [
    # Unified login 시스템 사용자 토큰은 만료가 없어서 갱신 불필요.
    # 예전 Instagram 로그인 방식(60일 토큰)을 쓰면 IG_TOKEN_KIND=instagram_login 으로 설정.
    *([("IG_ACCESS_TOKEN", "https://graph.instagram.com/refresh_access_token", "ig_refresh_token")]
      if os.getenv("IG_TOKEN_KIND") == "instagram_login" else []),
    ("THREADS_ACCESS_TOKEN", "https://graph.threads.net/refresh_access_token", "th_refresh_token"),
]

failed = False
for secret, url, grant in JOBS:
    tok = os.getenv(secret)
    if not tok:
        print(f"{secret}: 없음, 건너뜀")
        continue
    r = requests.get(url, params={"grant_type": grant, "access_token": tok}, timeout=30)
    data = r.json()
    if "access_token" not in data:
        print(f"{secret}: 갱신 실패 ({r.status_code}) {data.get('error', {}).get('message', '')}")
        failed = True
        continue
    subprocess.run(["gh", "secret", "set", secret], input=data["access_token"], text=True, check=True)
    days = int(data.get("expires_in", 0)) // 86400
    print(f"{secret}: 갱신 완료 (만료까지 약 {days}일)")

sys.exit(1 if failed else 0)
