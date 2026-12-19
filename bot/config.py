import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "out"
DATA_DIR = ROOT / "data"


def env(name, default=""):
    # GitHub Actions에서는 등록하지 않은 Secret/Variable도 빈 값으로 들어오므로
    # 빈 값이면 기본값을 사용한다.
    return os.getenv(name, "").strip() or default


GEMINI_API_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-3.5-flash-lite")

NAVER_ID = env("NAVER_CLIENT_ID")
NAVER_SECRET = env("NAVER_CLIENT_SECRET")

IG_USER_ID = env("IG_USER_ID", "me")
IG_ACCESS_TOKEN = env("IG_ACCESS_TOKEN")
GRAPH_BASE = env("GRAPH_BASE", "https://graph.instagram.com/v25.0").rstrip("/")
IG_AI_LABEL = env("IG_AI_LABEL", "1") == "1"
PUBLIC_IMAGE_BASE = env("PUBLIC_IMAGE_BASE").rstrip("/")

ACCOUNT_HANDLE = env("ACCOUNT_HANDLE", "issue.salim")
POSTS_PER_RUN = int(env("POSTS_PER_RUN", "5"))
CANDIDATES = int(env("CANDIDATES", "30"))
MIN_SCORE = int(env("MIN_SCORE", "3"))

# 계정 안전을 위해 기본으로 거르는 주제 (BLOCK_WORDS 환경변수로 추가 가능)
_DEFAULT_BLOCK = [
    "사망", "숨진", "숨져", "자살", "극단적 선택", "살인", "시신", "성폭행", "성추행",
    "성범죄", "학대", "참사", "추모", "부고", "탄핵", "대선", "총선", "지방선거",
    "여당", "야당", "국회의원", "전쟁", "테러",
]
BLOCK_WORDS = _DEFAULT_BLOCK + [w.strip() for w in env("BLOCK_WORDS").split(",") if w.strip()]
