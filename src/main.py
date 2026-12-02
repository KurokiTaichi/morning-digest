import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from .config import validate_env
from .collectors.base import Article
from .collectors.rss_reader import RSSReader
from .curator import ArticleCurator
from .formatter import MessageFormatter, failure_message
from .line_sender import LineSender
from .page_builder import build_pages, jst_date_str
from .profiles import PROFILES, Profile

# ロギング設定
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# build で作った LINE メッセージの保存先（send で読む）
OUT_DIR = "out"
SITE_DIR = "site"


def message_path(profile: Profile) -> str:
    return os.path.join(OUT_DIR, f"{profile.key}.json")


def save_message(profile: Profile, message: dict) -> None:
    """プロファイルの LINE メッセージを send 用に保存する"""
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(message_path(profile), "w", encoding="utf-8") as f:
        json.dump(message, f, ensure_ascii=False)
    logger.info(f"Message saved: {message_path(profile)}")


def collect(profile: Profile) -> list[Article]:
    """プロファイルの集め先から記事を集める"""
    return RSSReader(profile.sources).collect()


def prepare_candidates(articles: list[Article], profile: Profile) -> list[Article]:
    """期間で絞り、URL の重複を除き、新しい順に max_candidates 件まで残す"""
    # 記事の published_at は UTC の naive datetime なので、比較側も naive にそろえる
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=profile.window_hours)
    # 公開日時がない記事は判定できないので残す（従来どおり）
    recent = [a for a in articles if a.published_at is None or a.published_at > cutoff]

    seen, unique = set(), []
    for article in recent:
        if article.url not in seen:
            seen.add(article.url)
            unique.append(article)

    unique.sort(key=lambda a: a.published_at or datetime.min, reverse=True)
    candidates = unique[:profile.max_candidates]
    logger.info(f"[{profile.key}] 候補: 収集 {len(articles)} → 期間内 {len(recent)} → 重複除去 {len(unique)} → {len(candidates)}")
    return candidates


def build_detail_pages(curator: ArticleCurator, selected: list[Article], profile: Profile) -> dict[int, str]:
    """配信する記事の概要ページを作る。失敗しても空の dict を返して配信は続ける"""
    try:
        curator.generate_details(selected)
        return build_pages(selected, jst_date_str(), profile, out_dir=SITE_DIR)
    except Exception as e:
        logger.error(f"[{profile.key}] 概要ページの生成に失敗（ボタンは「記事を読む」のみにします）: {e}", exc_info=True)
        return {}


def build_profile(profile: Profile) -> None:
    """1 プロファイル分のメッセージ（と概要ページ）を作り、必ず out/{key}.json を書く"""
    logger.info(f"===== [{profile.key}] {profile.title} =====")
    formatter = MessageFormatter(profile)
    try:
        candidates = prepare_candidates(collect(profile), profile)
        if not candidates:
            save_message(profile, formatter.format_line_message([]))
            return

        curator = ArticleCurator(profile)
        curator.score(candidates)
        selected = formatter.select_articles(candidates)
        curator.enrich(selected)

        # 概要づくりで時間切れになっても送れるよう、先に概要なしのメッセージを保存しておく
        save_message(profile, formatter.format_line_message(selected))
        if not selected:
            return
        page_urls = build_detail_pages(curator, selected, profile)
        if page_urls:
            save_message(profile, formatter.format_line_message(selected, page_urls))
    except Exception as e:
        logger.error(f"[{profile.key}] 生成に失敗: {e}", exc_info=True)
        save_message(profile, failure_message(profile))


def run_build() -> bool:
    """全プロファイルを順に作る（1 つの失敗は他に影響させない）"""
    validate_env()
    # 途中でジョブが打ち切られても「生成に失敗」の 1 行は届くよう、先に全プロファイル分を書いておく
    for profile in PROFILES:
        save_message(profile, failure_message(profile))
    for profile in PROFILES:
        build_profile(profile)
    return True


def send_all() -> bool:
    """保存済みのメッセージを PROFILES の順に 1 回の push でまとめて送る"""
    messages = []
    for profile in PROFILES:
        path = message_path(profile)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                messages.append(json.load(f))
    if not messages:
        logger.error("送信するメッセージがありません")
        return False
    if LineSender.send_messages(messages):
        return True
    # まとめ送信が拒否された（不正なメッセージが混ざった等）ときは 1 通ずつ送り、届くものは届ける
    logger.warning("まとめ送信に失敗したため 1 通ずつ送り直します")
    results = [LineSender.send_messages([m]) for m in messages]
    return any(results)


if __name__ == "__main__":
    # 使い方: python -m src.main [build|send]（引数なしは build と send を続けて実行）
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "build":
        success = run_build()
    elif mode == "send":
        success = send_all()
    else:
        success = run_build() and send_all()
    sys.exit(0 if success else 1)
