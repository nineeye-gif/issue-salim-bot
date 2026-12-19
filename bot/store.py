"""이미 올린 주제 기록 (중복 방지)."""
import json
import re
from datetime import datetime, timedelta

from . import config

FILE = config.DATA_DIR / "posted.json"


def _tokens(text):
    return {w for w in re.findall(r"[0-9A-Za-z가-힣]+", text) if len(w) >= 2}


def similar(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= 0.3


def load():
    if not FILE.exists():
        return []
    return json.loads(FILE.read_text(encoding="utf-8"))


def is_dup(history, title, days=7):
    limit = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    return any(h["date"] >= limit and similar(h["title"], title) for h in history)


def add(title):
    config.DATA_DIR.mkdir(exist_ok=True)
    history = load()[-300:]
    history.append({"date": datetime.now().strftime("%Y-%m-%d"), "title": title})
    FILE.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")
