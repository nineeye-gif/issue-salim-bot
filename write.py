"""Gemini로 카드뉴스 문구를 만든다."""
import json
import re

import requests

from . import config

SYSTEM = """너는 한국 인스타그램 '이슈 카드뉴스' 계정의 에디터다.
규칙:
- 제공된 기사 자료에 있는 사실만 쓴다. 추측, 과장, 단정적 낚시 표현 금지.
- 사건 관련 일반인의 실명·신상은 쓰지 않는다. 공인이라도 의혹을 사실처럼 쓰지 않는다.
- 기사 문장을 그대로 옮기지 말고 자기 말로 다시 쓴다.
- 말투는 짧고 친근한 해요체. 한 카드에 한 가지 정보만 담는다.
- 표지 제목은 궁금증을 일으키되 사실을 왜곡하지 않는다.
- 정치 주제는 특정 진영을 편들지 않고 확인된 사실과 각 측 입장을 구분해 중립적으로 쓴다.
- 화재·사고 주제는 피해자를 자극적으로 묘사하지 않고, 확인되지 않은 원인이나 책임을 단정하지 않는다.
- 연예 주제는 사생활 의혹을 사실처럼 쓰지 않고 공개 보도된 내용만 다룬다.
- 반드시 JSON만 출력한다. 설명, 코드블록 표시 금지."""

SCHEMA = """{
  "cover": "표지 제목 (최대 30자)",
  "cards": [{"heading": "소제목 (최대 16자)", "body": "본문 2~3문장 (최대 100자)"}],
  "outro": "마무리 한 줄 정리 + 독자에게 던지는 질문 (최대 70자)",
  "caption": "게시물 캡션 2~3문장",
  "hashtags": ["#태그", "..."]
}"""


def _extract_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("모델 응답에서 JSON을 찾지 못했습니다.")
    return json.loads(m.group(0))


def write_post(topic):
    material = "\n".join(
        f"- {a['title']} | {a['summary']} ({a['source']})" for a in topic["articles"]
    )
    user = (
        f"주제 헤드라인: {topic['title']}\n\n기사 자료:\n{material}\n\n"
        f"위 자료로 인스타 카드뉴스를 만들어줘. cards는 4개, hashtags는 6~8개.\n"
        f"출력 형식(JSON):\n{SCHEMA}"
    )
    if not config.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY가 설정되지 않았습니다.")

    response = requests.post(
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{config.GEMINI_MODEL}:generateContent",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": config.GEMINI_API_KEY,
        },
        json={
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "maxOutputTokens": 1500,
                "responseMimeType": "application/json",
            },
        },
        timeout=60,
    )
    if not response.ok:
        try:
            message = response.json().get("error", {}).get("message", "")
        except ValueError:
            message = ""
        raise RuntimeError(
            f"Gemini API 오류 ({response.status_code})"
            + (f": {message}" if message else "")
        )

    payload = response.json()
    try:
        text = "".join(
            part.get("text", "")
            for part in payload["candidates"][0]["content"]["parts"]
        )
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("Gemini 응답 형식을 읽지 못했습니다.") from exc
    data = _extract_json(text)

    cards = [
        {"heading": str(c.get("heading", ""))[:20], "body": str(c.get("body", ""))[:140]}
        for c in data.get("cards", [])
        if c.get("body")
    ][:5]
    if len(cards) < 3:
        raise ValueError("본문 카드가 너무 적습니다.")

    tags = [t if t.startswith("#") else f"#{t}" for t in data.get("hashtags", []) if t]
    sources = sorted({a["source"] for a in topic["articles"] if a["source"]})[:3]
    caption = (
        f"{str(data.get('caption', '')).strip()}\n\n"
        f"출처: {', '.join(sources)}\n"
        f"※ AI의 도움을 받아 작성된 콘텐츠입니다.\n\n"
        f"{' '.join(tags[:8])}"
    )
    return {
        "cover": str(data.get("cover", topic["title"]))[:40],
        "cards": cards,
        "outro": str(data.get("outro", ""))[:80],
        "caption": caption[:2200],
        "sources": sources,
    }
