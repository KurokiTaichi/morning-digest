import os
from dotenv import load_dotenv

load_dotenv()

# 環境変数の読み込み
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
LINE_USER_ID = os.getenv("LINE_USER_ID")
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET")

# 配信の種類（集め先・カテゴリ・件数）は src/profiles.py で定義する

def validate_env():
    """起動時に必須環境変数をチェック"""
    required = ["ANTHROPIC_API_KEY", "LINE_CHANNEL_ACCESS_TOKEN", "LINE_USER_ID"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise EnvironmentError(f"必須環境変数が未設定です: {', '.join(missing)}")

# 概要ページ（Cloudflare Pages）のプロジェクト名。日付ごとのブランチで公開し、Access で閲覧を制限する
PAGES_PROJECT = "morning-digest-vzptnx"


def page_url(date_str: str, profile_key: str, n: int) -> str:
    """概要ページの公開 URL（日付ブランチのエイリアス配下にプロファイルごとのフォルダ）"""
    return f"https://{date_str}.{PAGES_PROJECT}.pages.dev/{profile_key}/{n}.html"
