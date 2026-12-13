# 반도체·재테크 인스타/스레드 자동 게시 봇

매일 정해진 시간에 **주제 선정 → AI 대본 작성(최신 시세+웹검색) → 카드뉴스 또는 릴스(음악·내레이션 포함) 제작 → 인스타그램 + 스레드 자동 게시**까지 한 번에 돌아갑니다. 서버 없이 **GitHub Actions**(무료)에서 실행됩니다.

```
06:37 / 19:13 KST (+0~20분 랜덤)
   │
   ├─ 주제 랜덤 선택 (최근 4일 내 중복 제외, 아침=시황 / 저녁=절세 가중)
   │    SOXL·SOXS·SOXX·엔비디아·삼성전자·SK하이닉스·트럼프 정책·상승/하락장
   │    ISA 절세·청년도약계좌/청년 적금·해외주식 양도세·연령별 절세
   ├─ 시세 수집 (yfinance: SOX, SOXL/SOXS/SOXX, NVDA, 삼성전자, 하이닉스, 코스피, 환율)
   ├─ Claude가 대본 작성 (웹검색으로 최신 뉴스·제도 확인, JSON 출력)
   ├─ 포맷 랜덤: 릴스(1080×1920 mp4) 50% / 카드뉴스(1080×1350 캐러셀) 50%
   │    릴스 = 슬라이드 + 줌/전환 효과 + 한국어 내레이션 + 자동 작곡 배경음악
   ├─ 공개 URL 업로드 (GitHub Pages 또는 S3/R2)
   └─ 인스타그램 + 스레드 게시 → 기록 저장
```

## 폴더 구조

| 경로 | 역할 |
|---|---|
| `config.yaml` | 브랜드명·핸들·색상·포맷 비율·시간대별 가중치 등 **여기만 고치면 됨** |
| `src/topics.py` | 주제 풀 (추가/삭제/가중치 조절) |
| `src/writer.py` | Claude 대본 프롬프트 |
| `src/render_cards.py` | 카드 디자인 (상승=빨강 / 하락=파랑, 한국식) |
| `src/music.py` | 배경음악 (직접 넣은 음원 우선, 없으면 매번 새로 작곡) |
| `src/render_reel.py` | ffmpeg 릴스 편집 |
| `src/publish.py` | Instagram / Threads API |
| `.github/workflows/daily-post.yml` | 매일 자동 실행 |
| `.github/workflows/refresh-tokens.yml` | 토큰 자동 갱신 (매주) |

---

## 설정 순서 (처음 1번, 약 30~60분)

### 1. GitHub 저장소 만들기
1. GitHub에서 새 저장소 생성 (**Public** — 무료 GitHub Pages로 미디어를 호스팅하기 때문. Private로 하려면 아래 S3/R2 방식 사용)
2. 이 폴더 전체를 올리기
   ```bash
   cd insta-auto
   git remote add origin https://github.com/<아이디>/<저장소>.git
   git push -u origin main
   ```
3. 미디어용 `gh-pages` 브랜치 만들기
   ```bash
   git checkout --orphan gh-pages && git rm -rf --quiet . && touch .nojekyll
   git add .nojekyll && git commit -m "init pages" && git push origin gh-pages
   git checkout main
   ```
4. 저장소 **Settings → Pages → Branch: `gh-pages` / root → Save**
5. **Settings → Actions → General → Workflow permissions → Read and write** 체크

### 2. 인스타그램 API 토큰 (Unified login 방식, 만료 없음)
1. 인스타 앱 → 설정 → 계정 유형 → **프로페셔널 계정**으로 전환
2. https://developers.facebook.com → 내 앱 → 앱 만들기 → 사용 사례 **Manage messaging & content on Instagram** (Content management 필터)
3. 사용 사례 맞춤 설정 → **API setup with Unified login** → 비즈니스 포트폴리오 연결(무료)
4. 앱 역할 → 사람 추가 → **Instagram Tester**에 본인 계정 추가 → instagram.com/accounts/manage_access 에서 초대 수락
5. **1. Configure your app**: 구성 만들기 (Instagram 계정 선택, `instagram_content_publish` 포함)
6. **2. Generate access tokens**: 계정 추가 → 토큰 생성 → `IG_ACCESS_TOKEN`
7. https://developers.facebook.com/tools/debug/accesstoken/ 에 토큰 넣고 Debug →
   Expires가 `Never`, Scopes에 `instagram_content_publish` 확인.
   **Granular Scopes**의 `instagram_content_publish` 옆 숫자가 `IG_USER_ID`

### 3. 스레드 API 토큰
1. 같은 Meta 앱에 사용 사례 **"Threads API 액세스"** 추가
2. 권한: `threads_basic`, `threads_content_publish`
3. 앱 역할 → **Threads 테스터**로 본인 계정 추가 → 스레드 앱 설정 → 계정 → 웹사이트 권한에서 초대 수락
4. 대시보드 → Threads → **User Token Generator**로 토큰 발급 후 장기 토큰으로 교환:
   ```bash
   curl "https://graph.threads.net/access_token?grant_type=th_exchange_token&client_secret=<앱시크릿>&access_token=<단기토큰>"
   curl "https://graph.threads.net/v1.0/me?fields=id,username&access_token=<장기토큰>"
   ```
   → `THREADS_ACCESS_TOKEN`, `THREADS_USER_ID`

> 앱을 "개발" 모드로 두면 **본인 계정에만** 게시하는 데는 앱 검수가 필요 없습니다.

### 4. Claude API 키
https://console.anthropic.com → API Keys → 키 생성 → `ANTHROPIC_API_KEY`

### 5. GitHub Secrets 등록
저장소 **Settings → Secrets and variables → Actions → New repository secret**

| 이름 | 값 |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API 키 |
| `IG_USER_ID` / `IG_ACCESS_TOKEN` | 2번 |
| `THREADS_USER_ID` / `THREADS_ACCESS_TOKEN` | 3번 |
| `GH_PAT` | 토큰 자동 갱신용. GitHub → Settings → Developer settings → Fine-grained token → 이 저장소만, **Secrets: Read and write** |

### 6. `config.yaml` 수정
`brand.name`, `brand.handle`(본인 인스타 아이디)은 꼭 바꾸세요.

### 7. 테스트
1. **Actions → daily-post → Run workflow** → `dry_run` 체크 → 실행
2. 완료 후 실행 결과 하단 **Artifacts**에서 영상/카드/캡션 다운로드해서 확인
3. 괜찮으면 `dry_run` 해제 후 한 번 더 실행 → 실제 게시 확인
4. 이후엔 매일 자동 실행

로컬에서 미리 보기:
```bash
pip install -r requirements.txt   # + ffmpeg 설치 필요
export ANTHROPIC_API_KEY=...       # 없으면 고정 샘플 대본으로 렌더링만 테스트
python main.py --dry-run --format reel
python main.py --dry-run --format card --topic isa_basics
```

---

## 커스터마이징

- **게시 시간/횟수**: `.github/workflows/daily-post.yml`의 `cron` (UTC 기준, KST −9시간). 하루 1번만 원하면 한 줄 삭제
- **릴스/카드 비율**: `config.yaml` → `format_weights`
- **카드뉴스에도 음악**: `card_upload_mode: reel` (카드를 음악 있는 슬라이드 영상으로 게시)
- **내 음원 사용**: `assets/music/up|down|neutral/`에 mp3 넣으면 분위기별로 랜덤 사용
  (YouTube 오디오 보관함, Pixabay Music 등 **상업적 사용 가능한 저작권 프리 음원만**)
- **주제 추가**: `src/topics.py`에 항목 추가 (`brief`에 무엇을 다룰지 한 줄)
- **색/디자인**: `config.yaml` → `colors`, 폰트는 `assets/fonts/`

## S3 / Cloudflare R2로 호스팅 (Private 저장소일 때)
`config.yaml`에서 `hosting.provider: s3`로 바꾸고 Secrets에 `S3_BUCKET`, `S3_PUBLIC_BASE_URL`(공개 URL), `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, (R2면) `S3_ENDPOINT_URL` 추가.

---

## 꼭 알아두실 점

- **인스타 음원 라이브러리(유행곡)는 API로 붙일 수 없습니다.** 그래서 영상 파일 안에 음악을 직접 합성해서 넣습니다. 기본은 매번 새로 작곡되는 로파이/일렉 비트라 저작권 문제가 없습니다. 유명 가요를 넣으면 음소거·삭제될 수 있어요.
- **캐러셀(카드뉴스)에는 API로 음악을 붙일 수 없습니다.** 필요하면 `card_upload_mode: reel`.
- **내레이션**은 무료 Microsoft Edge TTS(`edge-tts`)를 씁니다. 비공식 서비스라 막히면 자동으로 음악만으로 진행됩니다.
- **투자 관련 규제**: 프롬프트에 특정 종목 매수/매도 추천·목표가 금지, 모든 게시물에 "투자 권유 아님" 문구가 들어갑니다. 나중에 유료 리딩방·유료 구독 등 **대가를 받고** 투자 조언을 하게 되면 유사투자자문업 신고 대상이 될 수 있으니 주의하세요.
- **제도 정보(ISA, 청년도약계좌 등)는 자주 바뀝니다.** 대본 작성 시 웹검색으로 최신 정보를 확인하도록 되어 있지만, 초기 몇 주는 dry-run 결과나 게시물을 직접 검토하는 것을 권장합니다.
- **비용(추정)**: Claude API 게시물당 대략 100~300원 수준(웹검색 포함), 하루 2회면 월 1만~2만 원 내외. GitHub Actions·Pages는 public 저장소면 무료.
- 인스타 API 게시 한도: 24시간 내 계정당 수십 건 → 하루 2회는 여유.
- 인스타 토큰(Unified login)은 만료가 없음. 스레드 토큰은 60일 만료 → `refresh-tokens` 워크플로가 매주 자동 갱신 (`GH_PAT` 필요).

## 문제 해결
| 증상 | 원인/해결 |
|---|---|
| `공개 URL 준비 안 됨` | GitHub Pages가 켜져 있는지(1-4단계), 저장소가 public인지 확인 |
| Instagram `(#10) ... permission` | 프로페셔널 계정 전환 / `instagram_business_content_publish` 권한 확인 |
| `컨테이너 처리 실패` (릴스) | 영상 규격 문제 — 보통 재실행으로 해결. 계속되면 Artifacts의 mp4 확인 |
| Threads `error_message` | Threads 테스터 초대 수락 여부 확인 |
| 대본에 시세 숫자가 없음 | yfinance 일시 오류 — 이 경우 숫자를 지어내지 않도록 되어 있음 |
