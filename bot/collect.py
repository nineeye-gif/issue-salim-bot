"""소재 수집: 구글뉴스 RSS로 후보를 뽑고, 관련 기사 수로 '화제도'를 점수화한다.

네이버 API 키가 있으면 네이버 뉴스 검색을 쓰고, 없으면 구글뉴스 검색 RSS를 쓴다.
화제도 = 최근 24시간 안에 같은 주제로 나온 기사 수
"""
import html
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import feedparser
import requests

from . import config, store

GOOGLE_RSS = "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko"
GOOGLE_SEARCH_RSS = "https://news.google.com/rss/search"
NAVER_API = "https://naverapihub.apigw.ntruss.com/search/v1/news"
TAG = re.compile(r"<[^>]+>")


def _clean(text):
    return html.unescape(TAG.sub("", text or "")).strip()


def clean_title(title):
    """'제목 - 언론사' 에서 언론사 꼬리표 제거"""
    title = html.unescape(title or "")
    return re.sub(r"\s+-\s+[^-]+$", "", title).strip()


def make_query(title, n=4):
    words = [w for w in re.findall(r"[0-9A-Za-z가-힣]+", title) if len(w) >= 2]
    return " ".join(words[:n])


def _get_rss(url, params=None):
    last_error = None
    for attempt in range(3):
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, params=params, timeout=15)
        if resp.status_code not in (429, 500, 502, 503, 504):
            resp.raise_for_status()
            return resp
        last_error = requests.HTTPError(f"{resp.status_code} {resp.reason}", response=resp)
        if attempt < 2:
            time.sleep(3 * (attempt + 1))
    raise last_error


def google_candidates(limit):
    try:
        resp = _get_rss(GOOGLE_RSS)
    except Exception:
        # 구글뉴스 메인 RSS가 막히면 생활경제 검색 RSS로 후보를 대체한다.
        resp = _get_rss(
            GOOGLE_SEARCH_RSS,
            params={"q": "생활경제 OR 물가 OR 지원금 OR 부동산 when:1d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"},
        )
    feed = feedparser.parse(resp.content)
    seen, out = set(), []
    for e in feed.entries:
        title = clean_title(e.get("title"))
        if not title or title in seen:
            continue
        seen.add(title)
        out.append({"title": title, "link": e.get("link", "")})
        if len(out) >= limit:
            break
    return out


def naver_recent_articles(query):
    headers = {
        "X-NCP-APIGW-API-KEY-ID": config.NAVER_ID,
        "X-NCP-APIGW-API-KEY": config.NAVER_SECRET,
    }
    r = requests.get(
        NAVER_API,
        headers=headers,
        params={"query": query, "display": 100, "sort": "date"},
        timeout=15,
    )
    r.raise_for_status()
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    articles = []
    for it in r.json().get("items", []):
        try:
            published = parsedate_to_datetime(it["pubDate"])
        except Exception:
            continue
        if published < since:
            continue
        link = it.get("originallink") or it.get("link", "")
        articles.append({
            "title": _clean(it.get("title")),
            "summary": _clean(it.get("description")),
            "link": link,
            "source": urlparse(link).netloc.replace("www.", ""),
        })
    return articles

def google_recent_articles(query):
    """네이버 API 키가 없을 때 구글뉴스 검색 RSS로 최근 기사를 모은다."""
    resp = _get_rss(
        GOOGLE_SEARCH_RSS,
        params={"q": f"{query} when:1d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"},
    )
    feed = feedparser.parse(resp.content)
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    seen, articles = set(), []
    for e in feed.entries:
        raw_title = e.get("title", "")
        title = clean_title(raw_title)
        if not title or title in seen:
            continue
        published_raw = e.get("published") or e.get("updated")
        try:
            published = parsedate_to_datetime(published_raw)
        except Exception:
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        if published < since:
            continue
        seen.add(title)
        source = ""
        if getattr(e, "source", None):
            source = e.source.get("title", "")
        if not source and " - " in raw_title:
            source = raw_title.rsplit(" - ", 1)[-1].strip()
        articles.append({
            "title": title,
            "summary": _clean(e.get("summary") or e.get("description")),
            "link": e.get("link", ""),
            "source": source or "구글뉴스",
        })
    return articles


def recent_articles(query):
    if config.NAVER_ID and config.NAVER_SECRET:
        try:
            return naver_recent_articles(query)
        except Exception as e:
            print(f"  (네이버 조회 실패, 구글뉴스로 대체: {e})")
    return google_recent_articles(query)


def is_blocked(text):
    return any(w in text for w in config.BLOCK_WORDS)


def pick_topics():
    history = store.load()
    using_naver = bool(config.NAVER_ID and config.NAVER_SECRET)
    min_score = config.MIN_SCORE if using_naver else min(config.MIN_SCORE, 3)
    source_name = "네이버" if using_naver else "구글뉴스"
    print(f"후보 점수 (최근 24시간 {source_name} 기사 수, 우선 기준 {min_score}건):")

    scored = []
    for c in google_candidates(config.CANDIDATES):
        title = c["title"]
        if is_blocked(title) or store.is_dup(history, title):
            continue
        query = make_query(title)
        if not query:
            continue
        try:
            articles = recent_articles(query)
        except Exception as e:
            print(f"  (기사 조회 실패: {title[:20]}... {e})")
            articles = []
        time.sleep(0.5)
        if any(is_blocked(a["title"]) for a in articles[:5]):
            continue
        if not articles:
            articles = [{
                "title": title,
                "summary": "",
                "link": c.get("link", ""),
                "source": "구글뉴스",
            }]
            score = 0
        else:
            score = len(articles)
        print(f"  [{score:3d}] {title}")
        scored.append({**c, "query": query, "score": score, "articles": articles[:6]})

    scored.sort(key=lambda t: t["score"], reverse=True)
    picked = []
    # 1순위: 기준 점수 이상. 2순위: 하루 목표 수량을 채우기 위해 점수 높은 순으로 보충.
    for require_score in (True, False):
        for topic in scored:
            if len(picked) >= config.POSTS_PER_RUN:
                break
            if require_score and topic["score"] < min_score:
                continue
            if any(store.similar(topic["title"], p["title"]) for p in picked):
                continue
            picked.append(topic)
    if len(picked) < config.POSTS_PER_RUN:
        print(f"  (후보가 부족해 {len(picked)}개만 선정됐습니다)")
    return picked
