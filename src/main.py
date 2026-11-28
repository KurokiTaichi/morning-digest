import json
import logging
import os
import sys
from datetime import datetime

from .config import validate_env, MAX_ARTICLES_BEFORE_CURATOR
from .collectors.hackernews import HackerNewsCollector
from .collectors.rss_reader import RSSReader
from .curator import ArticleCurator
from .formatter import MessageFormatter
from .line_sender import LineSender
from .page_builder import build_pages, jst_date_str
from .collectors.base import Article

# ロギング設定
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# build で作った LINE メッセージの保存先（send で読む）
MESSAGE_PATH = os.path.join("out", "message.json")
SITE_DIR = "site"


def deduplicate_articles(articles: list[Article]) -> list[Article]:
    """URL の重複をチェック、保持"""
    seen_urls = set()
    unique = []
    for article in articles:
        if article.url not in seen_urls:
            seen_urls.add(article.url)
            unique.append(article)
    logger.info(f"Deduplicated: {len(articles)} -> {len(unique)} articles")
    return unique


def build_detail_pages(curator: ArticleCurator, selected: list[Article]) -> dict[int, str]:
    """配信する記事の概要ページを作る。失敗しても空の dict を返して朝刊は続ける"""
    try:
        curator.generate_details(selected)
        return build_pages(selected, jst_date_str(), out_dir=SITE_DIR)
    except Exception as e:
        logger.error(f"概要ページの生成に失敗（ボタンは「記事を読む」のみにします）: {e}", exc_info=True)
        return {}


def run_morning_digest(send: bool = True):
    """朝刊パイプラインを実行（send=False ならメッセージを保存するだけで送らない）"""
    logger.info("=" * 50)
    logger.info("Morning Digest Started")
    logger.info("=" * 50)

    try:
        # 環境変数チェック
        validate_env()
        logger.info("Environment variables validated")

        # ステップ1: 各ソースから記事を収集
        logger.info("Step 1: Collecting articles from sources...")
        all_articles = []

        collectors = [
            HackerNewsCollector(),
            RSSReader(),
        ]

        for collector in collectors:
            try:
                articles = collector.collect()
                logger.info(f"{collector.name}: collected {len(articles)} articles")
                all_articles.extend(articles)
            except Exception as e:
                logger.error(f"Error in {collector.name}: {e}")
                continue

        logger.info(f"Total articles collected: {len(all_articles)}")

        if not all_articles:
            logger.warning("No articles collected. Aborting.")
            LineSender.send_notification(
                "Morning Digest Error",
                "No articles could be collected from any source."
            )
            return

        # ステップ2: 24時間以内の記事に絞る
        logger.info("Step 2: Filtering recent articles (24h)...")
        if all_articles and all_articles[0].published_at:
            from datetime import datetime, timedelta
            now = datetime.utcnow()
            cutoff = now - timedelta(hours=24)
            recent = [a for a in all_articles if a.published_at and a.published_at > cutoff]
            all_articles = recent

        logger.info(f"After filtering: {len(all_articles)} articles")

        # ステップ3: 重複を除去
        logger.info("Step 3: Deduplicating articles...")
        all_articles = deduplicate_articles(all_articles)

        # ステップ4: Claude に渡す前に件数を制限
        logger.info(f"Step 4: Limiting to {MAX_ARTICLES_BEFORE_CURATOR} articles for curator...")
        all_articles = all_articles[:MAX_ARTICLES_BEFORE_CURATOR]
        logger.info(f"Final articles for curator: {len(all_articles)}")

        # ステップ5: Claude Haiku で一括キュレーション
        logger.info("Step 5: Curating with Claude Haiku...")
        curator = ArticleCurator()
        curated_articles = curator.curate(all_articles)
        logger.info(f"Curated: {len(curated_articles)} articles")

        # ステップ6: 配信する記事を選び、概要ページを作る
        logger.info("Step 6: Selecting articles and building detail pages...")
        formatter = MessageFormatter()
        selected = formatter.select_articles(curated_articles)
        # 概要づくりで時間切れになっても送れるよう、先に概要なしのメッセージを保存しておく
        save_message(formatter.format_line_message(selected))
        page_urls = build_detail_pages(curator, selected)

        # ステップ7: 概要ページのリンク付きでメッセージを保存し直す
        logger.info("Step 7: Formatting message...")
        if page_urls:
            save_message(formatter.format_line_message(selected, page_urls))

        if not send:
            return True

        # ステップ8: LINE に送信
        success = send_saved_message()

        if success:
            logger.info("✅ Morning Digest completed successfully!")
        else:
            logger.error("❌ Failed to send message to LINE")
            return False

        logger.info("=" * 50)
        logger.info("Morning Digest Finished")
        logger.info("=" * 50)
        return True

    except Exception as e:
        logger.error(f"Fatal error in morning digest: {e}", exc_info=True)
        try:
            LineSender.send_notification(
                "Morning Digest Fatal Error",
                f"An unexpected error occurred: {str(e)}"
            )
        except Exception as notify_error:
            logger.error(f"Failed to send error notification: {notify_error}")
        return False


def save_message(message: dict) -> None:
    """LINE メッセージを send 用に保存する"""
    os.makedirs(os.path.dirname(MESSAGE_PATH), exist_ok=True)
    with open(MESSAGE_PATH, "w", encoding="utf-8") as f:
        json.dump(message, f, ensure_ascii=False)
    logger.info(f"Message saved: {MESSAGE_PATH}")


def send_saved_message() -> bool:
    """build で保存したメッセージを LINE に送る"""
    logger.info("Sending to LINE...")
    with open(MESSAGE_PATH, encoding="utf-8") as f:
        message = json.load(f)
    return LineSender.send_message(message)


if __name__ == "__main__":
    # 使い方: python -m src.main [build|send]（引数なしは build と send を続けて実行）
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "build":
        success = run_morning_digest(send=False)
    elif mode == "send":
        success = send_saved_message()
    else:
        success = run_morning_digest(send=True)
    sys.exit(0 if success else 1)
