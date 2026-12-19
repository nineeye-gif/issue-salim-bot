"""사용법
  python main.py generate   주제 선정 → 문구 작성 → 이미지 생성 (out/ 폴더에 저장, 게시는 안 함)
  python main.py publish    out/ 의 가장 최근 생성 묶음만 인스타에 게시 (이전 테스트 묶음은 건너뜀)
"""
import json
import shutil
import sys
from datetime import datetime

from bot import collect, config, publish, render, store, write

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def generate():
    config.OUT_DIR.mkdir(exist_ok=True)
    topics = collect.pick_topics()
    if not topics:
        print("오늘은 조건에 맞는 주제가 없습니다. (MIN_SCORE를 낮춰보세요)")
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    for i, topic in enumerate(topics, 1):
        print(f"\n▶ 선정: {topic['title']} (화제도 {topic['score']})")
        post = write.write_post(topic)
        folder = config.OUT_DIR / f"{stamp}-{i}"
        files = render.render_cards(post, folder)
        meta = {
            "topic": topic["title"],
            "caption": post["caption"],
            "images": [f.relative_to(config.ROOT).as_posix() for f in files],
            "published": False,
        }
        (folder / "post.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        store.add(topic["title"])
        print(f"  저장 완료: {folder}")


def _batch_key(folder_name):
    # 생성 폴더명은 "20261219-1930-1" 형식: 마지막 "-번호"를 떼면 같은 실행 묶음이 된다.
    head, sep, tail = folder_name.rpartition("-")
    return head if sep and tail.isdigit() else folder_name


def publish_pending():
    if not config.PUBLIC_IMAGE_BASE:
        sys.exit("PUBLIC_IMAGE_BASE가 비어 있습니다. (README 참고)")
    if not config.OUT_DIR.exists():
        print("게시할 카드뉴스가 없습니다. (out/ 폴더 없음)")
        return
    pending = []
    for meta_file in sorted(config.OUT_DIR.glob("*/post.json")):
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        if not meta.get("published"):
            pending.append((meta_file, meta))
    if not pending:
        print("게시할 미게시 카드뉴스가 없습니다.")
        cleanup()
        return
    # 가장 최근 생성 묶음만 게시한다. generate_only 테스트로 만들어 둔
    # 이전 묶음이 다음 날 자동 게시 때 함께 올라가는 것을 막기 위해서다.
    latest_batch = max(_batch_key(f.parent.name) for f, _ in pending)
    skipped = [f for f, _ in pending if _batch_key(f.parent.name) != latest_batch]
    if skipped:
        print(f"이전 묶음 미게시 {len(skipped)}개는 게시하지 않고 건너뜁니다.")
    failed = False
    for meta_file, meta in pending:
        if _batch_key(meta_file.parent.name) != latest_batch:
            continue
        urls = [f"{config.PUBLIC_IMAGE_BASE}/{p}" for p in meta["images"]]
        print(f"▶ 게시 중: {meta['topic']}")
        try:
            meta["media_id"] = publish.publish_carousel(urls, meta["caption"])
            meta["published"] = True
            print(f"  게시 완료 (media id {meta['media_id']})")
        except Exception as e:
            failed = True
            print(f"  게시 실패: {e}")
        meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    cleanup()
    if failed:
        sys.exit(1)


def cleanup(keep=14):
    if not config.OUT_DIR.exists():
        return
    folders = sorted(p for p in config.OUT_DIR.iterdir() if p.is_dir())
    for old in folders[:-keep]:
        shutil.rmtree(old, ignore_errors=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "generate":
        generate()
    elif cmd == "publish":
        publish_pending()
    else:
        print(__doc__)
