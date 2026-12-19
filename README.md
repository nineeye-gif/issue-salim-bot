# 이슈 카드뉴스 인스타 자동화

매일 정해진 시간에: 화제 주제 선정 → Gemini가 카드뉴스 문구 작성 → 이미지 6장 생성 → 인스타 자동 게시

```
구글뉴스 RSS(후보) → 관련 기사 수로 화제도 점수화(네이버 키가 없으면 구글뉴스 검색 RSS) → Gemini(문구)
→ Playwright(1080x1350 JPEG) → GitHub에 푸시(공개 주소) → Instagram Graph API 게시
```

## GUI로 실행하기 (추천)

`이슈살림-자동화-실행.bat`를 더블클릭하면 도스창 대신 관리 화면이 열립니다.

- `인스타 계정 연결 · 설정` 버튼을 누르면 입력창이 열리고, 한 번 저장하면 다음 실행부터 자동으로 불러옴
- 연결 확인 버튼으로 토큰을 검사하고 인스타 아이디·사용자 ID를 자동 입력
- GitHub 저장소 주소를 넣으면 이미지 공개 주소를 자동 계산
- 오늘 만들기 탭에서 하루 5개 카드뉴스 생성
- 미리보기·게시 탭에서 이미지와 캡션을 확인하고 선택한 것만 게시
- 설정 탭에서 매일 자동 실행 시간 등록 가능

처음 실행할 때 필요한 패키지와 Chromium을 자동으로 설치합니다.

## 1. 내 컴퓨터에서 먼저 테스트 (게시 없이)

```bash
pip install -r requirements.txt
python -m playwright install chromium
copy .env.example .env      # (맥/리눅스: cp)  → .env 에 키 입력
python main.py generate     # out/ 폴더에 카드뉴스 이미지가 생성됨
```
이미지를 열어보고 문구/디자인이 마음에 드는지 먼저 확인하세요. 이 단계에는 인스타 설정이 필요 없습니다.
(필요한 키: GEMINI_API_KEY. NAVER_CLIENT_ID/SECRET은 선택이며, 비워두면 구글뉴스 검색 RSS로 대체됩니다)

## 2. 키 발급

| 키 | 발급처 |
|---|---|
| GEMINI_API_KEY | aistudio.google.com/apikey → Create API key |
| NAVER_CLIENT_ID / SECRET (선택) | 네이버 클라우드 플랫폼 → NAVER API HUB → Subscription 이용 신청 → Application 등록(뉴스 검색 선택) → 인증 정보. 없으면 비워두세요 |
| IG_ACCESS_TOKEN / IG_USER_ID | 아래 3번 |

## 3. 인스타 연결 (가장 번거로운 부분, 30~60분)

1. 부계정을 **프로페셔널 계정(크리에이터/비즈니스)** 으로 전환 (설정 → 계정 유형)
2. developers.facebook.com → 앱 만들기 (유형: 비즈니스) → 제품에서 **Instagram** 추가
3. "Instagram 로그인을 통한 API 설정"에서 부계정을 역할(테스터)로 추가하고 **토큰 생성**
4. 생성된 토큰 → `IG_ACCESS_TOKEN`, 계정 ID → `IG_USER_ID` (모르면 `me`)
5. 토큰은 약 60일마다 갱신 필요. 만료 전에 아래 주소로 갱신:
   `https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=토큰`
   후 GitHub Secrets의 IG_ACCESS_TOKEN을 새 값으로 교체

Facebook 페이지 연결 방식을 쓰는 경우 `GRAPH_BASE=https://graph.facebook.com/v25.0` 로 바꾸세요.

## 4. GitHub Actions로 매일 자동 실행

1. GitHub에 **공개(public)** 저장소를 만들고 이 폴더를 푸시
   (인스타가 이미지를 가져가려면 공개 주소가 필요합니다. 키는 저장소에 올라가지 않으니 안전: `.env`는 .gitignore 처리됨)
2. 저장소 Settings → Secrets and variables → Actions 에 등록
   - Secrets: `GEMINI_API_KEY`, `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`, `IG_ACCESS_TOKEN`, `IG_USER_ID`
   - Variables(선택): `ACCOUNT_HANDLE` (기본 issue.salim), `GEMINI_MODEL` (기본 gemini-3.5-flash-lite)
3. Actions 탭 → daily-issue-post → **Run workflow** 로 첫 실행 확인
   - 첫 테스트는 실행 방식 `generate_only` (기본값)로 실행하세요. 카드만 만들고 인스타에 게시하지 않습니다.
   - 저장소의 `out/` 폴더에서 이미지와 캡션을 확인한 뒤, 괜찮으면 `publish_only`로 다시 실행하면 그 카드들만 게시됩니다.
   - `generate_and_publish`는 새로 만들고 바로 게시합니다.
4. 이후 매일 한국시간 18:00 자동 실행되어 생성 후 게시합니다 (시간 변경: `.github/workflows/daily.yml`의 cron)
   - 자동 게시를 시작할 준비가 안 됐다면, Secrets를 등록하기 전에는 예약 실행이 실패할 수 있으니 첫 확인을 먼저 마치는 것을 권장합니다.

## 조절하는 값 (.env 또는 환경변수)

- `POSTS_PER_RUN` 하루 게시 수 (기본 5)
- `MIN_SCORE` 우선 선정 기준 (기본 3). 기준 미달이어도 하루 목표 수량을 채우기 위해 점수 높은 후보부터 보충합니다
- `BLOCK_WORDS` 제외할 단어 추가 (기본: 사망·범죄·정치 등 민감 주제는 자동 제외)
- `IG_AI_LABEL=0` AI 표시 옵션에서 오류가 나면 끄기

## 운영 팁

- 처음 1주일은 `main.py generate`만 돌려 결과물을 확인한 뒤 자동 게시를 켜세요.
- 문구 톤은 `bot/write.py`의 SYSTEM 문장, 디자인은 `bot/render.py`의 CSS에서 수정합니다.
- 기사 문장을 그대로 쓰지 않고 사실만 재구성하며, 출처와 AI 작성 표시가 캡션에 자동으로 들어갑니다. 이 구조를 유지하세요.
