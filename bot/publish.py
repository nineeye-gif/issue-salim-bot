"""Instagram Graph API로 캐러셀(여러 장) 게시."""
import time

import requests

from . import config


def _call(method, path, **params):
    params["access_token"] = config.IG_ACCESS_TOKEN
    url = f"{config.GRAPH_BASE}/{path}"
    if method == "POST":
        r = requests.post(url, data=params, timeout=60)
    else:
        r = requests.get(url, params=params, timeout=60)
    if not r.ok:
        raise RuntimeError(f"{r.status_code} {r.text}")
    return r.json()


def _wait_for_url(url, timeout=240):
    """GitHub에 푸시한 이미지가 공개 주소에서 열릴 때까지 대기"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            r = requests.get(url, timeout=15, stream=True)
            if r.status_code == 200 and "image" in r.headers.get("content-type", ""):
                return
        except requests.RequestException:
            pass
        time.sleep(10)
    raise RuntimeError(f"이미지 공개 주소가 열리지 않습니다: {url}")


def _wait_finished(container_id, timeout=180):
    end = time.time() + timeout
    while time.time() < end:
        status = _call("GET", container_id, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"컨테이너 상태 이상: {status}")
        time.sleep(5)
    raise RuntimeError("컨테이너 처리 시간 초과")


def publish_carousel(image_urls, caption):
    uid = config.IG_USER_ID
    children = []
    for url in image_urls:
        _wait_for_url(url)
        res = _call("POST", f"{uid}/media", image_url=url, is_carousel_item="true")
        children.append(res["id"])

    params = {"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption}
    try:
        if config.IG_AI_LABEL:
            parent = _call("POST", f"{uid}/media", is_ai_generated="true", **params)
        else:
            parent = _call("POST", f"{uid}/media", **params)
    except RuntimeError as e:
        if not config.IG_AI_LABEL:
            raise
        print(f"AI 라벨 옵션이 거부되어 라벨 없이 재시도합니다: {e}")
        parent = _call("POST", f"{uid}/media", **params)

    _wait_finished(parent["id"])
    return _call("POST", f"{uid}/media_publish", creation_id=parent["id"])["id"]
