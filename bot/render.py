"""카드 문구를 HTML 템플릿에 넣고 1080x1350 JPEG로 저장한다 (인스타 피드는 JPEG만 가능)."""
import html
from pathlib import Path

from playwright.sync_api import sync_playwright

from . import config

FONT = "'Noto Sans CJK KR','Noto Sans KR','Malgun Gothic','Apple SD Gothic Neo',sans-serif"

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1350px;font-family:__FONT__;word-break:keep-all;overflow-wrap:anywhere}
.card{position:relative;width:1080px;height:1350px;padding:96px 88px;display:flex;flex-direction:column;overflow:hidden}
.foot{position:absolute;left:88px;right:88px;bottom:72px;display:flex;justify-content:space-between;
  font-size:32px;font-weight:700;padding-top:28px}
/* 표지: 방송 속보 자막 느낌의 노랑 + 검정 */
.cover{background:linear-gradient(145deg,#FFE45C 0%,#FFD400 52%,#FFB800 100%);color:#14161A;justify-content:flex-end;padding-bottom:210px}
.cover::before{content:"오늘의 이슈";position:absolute;top:88px;left:88px;background:#14161A;color:#FFD400;font-size:34px;font-weight:900;padding:16px 26px;border-radius:999px}
.cover::after{content:"";position:absolute;width:520px;height:520px;border:64px solid rgba(20,22,26,.10);border-radius:50%;right:-210px;top:-190px}
.cover h1{font-weight:900;line-height:1.2;letter-spacing:-0.02em}
.cover .foot{border-top:8px solid #14161A}
/* 본문 */
.body{background:linear-gradient(180deg,#FFFDF7 0%,#F1EDE2 100%);color:#14161A;justify-content:center;padding-bottom:180px}
.body h2{font-size:68px;font-weight:900;line-height:1.3;border-left:16px solid #0E7C86;padding-left:36px;margin-bottom:64px}
.body p{font-size:50px;font-weight:500;line-height:1.7;color:#262A31}
.body .foot{border-top:3px solid #C9CDD3;color:#6B717A}
/* 마무리 */
.outro{background:radial-gradient(circle at 85% 12%,#174A52 0,#14161A 46%);color:#fff;justify-content:center;padding-bottom:180px}
.outro::before{content:"";display:block;width:140px;height:16px;background:#FFD400;border-radius:999px;margin-bottom:56px}
.outro p{font-size:76px;font-weight:900;line-height:1.4;letter-spacing:-0.01em}
.outro .foot{border-top:3px solid #3A3F47;color:#9AA0A9}
""".replace("__FONT__", FONT)


def _t(text):
    return html.escape(text).replace("\n", "<br>")


def _page(inner):
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{inner}</body></html>"


def _foot(right=""):
    return f"<div class='foot'><span>@{html.escape(config.ACCOUNT_HANDLE)}</span><span>{right}</span></div>"


def _cover_size(title):
    n = len(title)
    return 132 if n <= 14 else 108 if n <= 22 else 90


def build_pages(post):
    cards = post["cards"]
    total = len(cards) + 2
    pages = [
        _page(
            f"<div class='card cover'><h1 style='font-size:{_cover_size(post['cover'])}px'>"
            f"{_t(post['cover'])}</h1>{_foot('옆으로 넘겨서 보기')}</div>"
        )
    ]
    for i, c in enumerate(cards, 2):
        pages.append(
            _page(
                f"<div class='card body'><h2>{_t(c['heading'])}</h2><p>{_t(c['body'])}</p>"
                f"{_foot(f'{i} / {total}')}</div>"
            )
        )
    pages.append(_page(f"<div class='card outro'><p>{_t(post['outro'])}</p>{_foot()}</div>"))
    return pages


def render_cards(post, folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        for i, page_html in enumerate(build_pages(post), 1):
            page.set_content(page_html)
            page.evaluate("document.fonts.ready.then(() => true)")
            path = folder / f"{i:02d}.jpg"
            page.screenshot(path=str(path), type="jpeg", quality=92)
            paths.append(path)
        browser.close()
    return paths
