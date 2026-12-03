import json
import logging
import re
import time
from typing import Optional
from anthropic import Anthropic
from .collectors.base import Article
from .fetcher import fetch_body
from .config import ANTHROPIC_API_KEY
from .profiles import Profile

logger = logging.getLogger(__name__)

DETAIL_PROMPT = """以下の記事について、日本語で詳しい概要を作ってください。

【タイトル】
{title}

【材料】
{material}

【読み手】
{reader_note}

【出力】次の形式の JSON のみを返してください。説明やマークダウンは不要です。
{{"points": ["要点1", "要点2", "要点3"], "explanation": "解説"}}
- points: 記事の要点を3〜5個。1個あたり60字以内
- explanation: 背景や意味合いを含めた解説を300〜500字
- 材料に書かれていないことは推測で書かない"""


def parse_detail_response(text: str) -> Optional[tuple[list[str], str]]:
    """Haiku の返答から (要点, 解説) を取り出す。読めなければ None"""
    text = text.strip()
    # ```json ... ``` の囲みを外す
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    points = [str(p).strip() for p in data.get("points") or [] if str(p).strip()]
    explanation = str(data.get("explanation") or "").strip()
    if not points or not explanation:
        return None
    return points, explanation


class ScoringError(Exception):
    """採点の呼び出し自体が失敗したことを表す"""


def build_scoring_prompt(profile: Profile, articles: list[Article]) -> str:
    """プロファイルのカテゴリと選定基準から採点プロンプトを組み立てる"""
    categories = "\n".join(f"{key}: {c.label}（{c.description}）" for key, c in profile.categories.items())
    lines = []
    for i, article in enumerate(articles):
        lead = (article.summary or "")[:150]
        lines.append(f"{i+1}. {article.title}" + (f"\n   リード: {lead}" if lead else ""))
    genre_keys = "|".join(profile.categories)
    return f"""記事をジャンル分類・スコアリングしてください。

【評価基準】
{profile.selection_guide}

【ジャンル】
{categories}

【記事】
{chr(10).join(lines)}

【形式】JSON 配列で、全記事について: [{{"id": 数字, "score": 0-10, "genre": "{genre_keys}", "topic": "出来事のラベル"}}]
- topic: 記事が扱う出来事を 15 字以内で。同じ出来事を報じる記事（媒体違い・続報）には必ず同じ topic を付ける"""


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


class ArticleCurator:
    """Claude Haiku でニュース記事をキュレーション（プロファイルの基準で評価する）"""

    def __init__(self, profile: Profile):
        self.client = Anthropic(api_key=ANTHROPIC_API_KEY)
        self.model = "claude-haiku-4-5-20251001"
        self.profile = profile

    def _create(self, **kwargs):
        """Haiku 呼び出し（1 回あたり 60 秒・再試行 1 回まで。既定の 600 秒・2 回では朝の配信が遅れる）"""
        return self.client.with_options(timeout=60, max_retries=1).messages.create(**kwargs)

    def curate(self, articles: list[Article]) -> list[Article]:
        """全記事を採点し、日本語要約と評価理由も付ける（ローカル確認用のまとめ処理）"""
        return self.enrich(self.score(articles))

    def enrich(self, articles: list[Article]) -> list[Article]:
        """選ばれた記事に日本語要約と評価理由を付ける"""
        if not articles:
            return articles
        articles = self._generate_summaries(articles)
        return self._generate_evaluation_reasons(articles)

    def score(self, articles: list[Article]) -> list[Article]:
        """スコアとジャンルを付ける。採点できなかった記事は curator_score=None のまま。
        呼び出し自体が失敗したら ScoringError を出す"""
        if not articles:
            return articles
        try:
            response = self._create(
                model=self.model,
                # 1 件あたり約 45 トークン使う（topic 付き）。途中で切れないよう 90 を見込む
                max_tokens=max(1000, 90 * len(articles)),
                system="JSONのみで返答してください。説明は不要です。",
                messages=[{"role": "user", "content": build_scoring_prompt(self.profile, articles)}],
            )
            text = _strip_code_fence(response.content[0].text)
        except Exception as e:
            raise ScoringError(str(e)) from e
        if getattr(response, "stop_reason", None) == "max_tokens":
            logger.warning(f"採点の返答が出力上限で途中で切れました（{self.profile.key}）。読めた分だけ使います")

        try:
            data = json.loads(text)
            results = data if isinstance(data, list) else [data]
        except json.JSONDecodeError:
            # 途中で切れた配列や JSONL でも、{...} を 1 つずつ取り出して読めた分は使う
            results = []
            for chunk in re.findall(r"\{[^{}]*\}", text):
                try:
                    results.append(json.loads(chunk))
                except json.JSONDecodeError:
                    pass

        for result in results:
            if not isinstance(result, dict):
                continue
            article_id = result.get("id")
            score = result.get("score")
            if isinstance(article_id, int) and 0 < article_id <= len(articles) and isinstance(score, (int, float)):
                articles[article_id - 1].curator_score = int(score)
                articles[article_id - 1].genre = result.get("genre", "other")
                # 海外の記事は「海外の動向」カテゴリがあればそこに入れる（Haiku の分類ゆれを防ぐ）
                if articles[article_id - 1].region == "overseas" and "global" in self.profile.categories:
                    articles[article_id - 1].genre = "global"
                topic = result.get("topic")
                articles[article_id - 1].topic = str(topic).strip() if topic else None

        scored = sum(1 for a in articles if a.curator_score is not None)
        logger.info(f"Scored {scored}/{len(articles)} articles ({self.profile.key})")
        return articles

    def _generate_summaries(self, articles: list[Article]) -> list[Article]:
        """日本語要約を生成"""
        # すべての記事に要約を生成
        if not articles:
            return articles

        summaries_prompt = f"""以下のニュースタイトルについて、60-100字の簡潔な日本語要約を1行で生成してください。
読み手: {self.profile.reader_note}
【重要】改行やコロン以外の記号は絶対に含めないこと。ID番号と要約のみを出力。

"""
        for i, article in enumerate(articles):
            summaries_prompt += f"ID{i+1}: {article.title}\n"

        summaries_prompt += "\n出力形式: ID番号: 要約テキスト"

        try:
            response = self._create(
                model=self.model,
                max_tokens=1000,
                messages=[{"role": "user", "content": summaries_prompt}]
            )

            response_text = response.content[0].text

            # 出力をパース（複数行対応）
            current_id = None
            current_summary = ""

            for line in response_text.strip().split("\n"):
                # ID行を検出
                if line.startswith("ID") and ":" in line:
                    # 前の ID のデータを保存
                    if current_id and current_summary:
                        if 0 < current_id <= len(articles):
                            articles[current_id - 1].curator_summary = current_summary.strip()[:100]

                    # 新しい ID を処理
                    try:
                        id_str, summary = line.split(":", 1)
                        current_id = int(id_str.replace("ID", "").strip())
                        current_summary = summary.strip()
                    except (ValueError, IndexError):
                        current_id = None
                        current_summary = ""
                elif current_id and line.strip():
                    # 継続行を追加
                    current_summary += " " + line.strip()

            # 最後の ID を保存
            if current_id and current_summary:
                if 0 < current_id <= len(articles):
                    articles[current_id - 1].curator_summary = current_summary.strip()[:100]

            logger.info("Generated summaries")

            # 要約がない記事のタイトルを日本語に翻訳
            articles = self._translate_missing_titles(articles)

            return articles

        except Exception as e:
            logger.error(f"Error generating summaries: {e}")
            # 要約なしで返す
            for article in articles:
                article.curator_summary = ""
            return articles

    def _translate_missing_titles(self, articles: list[Article]) -> list[Article]:
        """要約がない記事のタイトルを日本語に翻訳"""
        missing_articles = [a for a in articles if not a.curator_summary]
        if not missing_articles:
            return articles

        # 翻訳対象を集める
        titles_to_translate = {}
        for article in missing_articles:
            titles_to_translate[article.title] = article

        # Claude でまとめて翻訳
        translate_prompt = """以下の英語タイトルを日本語に翻訳してください。簡潔に60字以内で。

"""
        for i, title in enumerate(titles_to_translate.keys(), 1):
            translate_prompt += f"ID{i}: {title}\n"

        translate_prompt += "\n出力形式: ID番号: 日本語翻訳"

        try:
            response = self._create(
                model=self.model,
                max_tokens=500,
                messages=[{"role": "user", "content": translate_prompt}]
            )

            response_text = response.content[0].text

            # 翻訳結果をパース
            title_list = list(titles_to_translate.keys())
            current_id = None
            current_translation = ""

            for line in response_text.strip().split("\n"):
                if line.startswith("ID") and ":" in line:
                    # 前の ID のデータを保存
                    if current_id and current_translation:
                        if 0 < current_id <= len(title_list):
                            article = titles_to_translate[title_list[current_id - 1]]
                            article.curator_summary = current_translation.strip()[:100]

                    # 新しい ID を処理
                    try:
                        id_str, translation = line.split(":", 1)
                        current_id = int(id_str.replace("ID", "").strip())
                        current_translation = translation.strip()
                    except (ValueError, IndexError):
                        current_id = None
                        current_translation = ""
                elif current_id and line.strip():
                    current_translation += " " + line.strip()

            # 最後の ID を保存
            if current_id and current_translation:
                if 0 < current_id <= len(title_list):
                    article = titles_to_translate[title_list[current_id - 1]]
                    article.curator_summary = current_translation.strip()[:100]

            logger.info(f"Translated {len(missing_articles)} missing titles")
            return articles

        except Exception as e:
            logger.error(f"Error translating titles: {e}")
            return articles

    def _generate_evaluation_reasons(self, articles: list[Article]) -> list[Article]:
        """評価理由を生成"""
        if not articles:
            return articles

        reasons_prompt = f"""各記事の評価理由を40文字以内で。改行なし。
読み手: {self.profile.reader_note}

"""
        for i, article in enumerate(articles):
            score = article.curator_score or 5
            reasons_prompt += f"ID{i+1}: {article.title}\n"

        reasons_prompt += "\n出力: ID番号: 根拠テキスト"

        try:
            response = self._create(
                model=self.model,
                max_tokens=1000,
                messages=[{"role": "user", "content": reasons_prompt}]
            )

            response_text = response.content[0].text

            # 出力をパース（複数行対応）
            current_id = None
            current_reason = ""

            for line in response_text.strip().split("\n"):
                # ID行を検出
                if line.startswith("ID") and ":" in line:
                    # 前の ID のデータを保存
                    if current_id and current_reason:
                        if 0 < current_id <= len(articles):
                            articles[current_id - 1].curator_reason = current_reason.strip()

                    # 新しい ID を処理
                    try:
                        id_str, reason = line.split(":", 1)
                        current_id = int(id_str.replace("ID", "").strip())
                        current_reason = reason.strip()
                    except (ValueError, IndexError):
                        current_id = None
                        current_reason = ""
                elif current_id and line.strip():
                    # 継続行を追加
                    current_reason += " " + line.strip()

            # 最後の ID を保存
            if current_id and current_reason:
                if 0 < current_id <= len(articles):
                    articles[current_id - 1].curator_reason = current_reason.strip()

            logger.info("Generated evaluation reasons")
            # デバッグ: 評価理由の統計
            with_reason = sum(1 for a in articles if a.curator_reason)
            logger.info(f"Articles with reasons: {with_reason}/{len(articles)}")
            return articles

        except Exception as e:
            import traceback
            logger.error(f"Error generating evaluation reasons: {e}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            # デフォルト値を設定
            for article in articles:
                article.curator_reason = ""
            return articles

    def generate_details(self, articles: list[Article], budget_seconds: float = 150) -> list[Article]:
        """記事ごとに本文を取得し、概要ページ用の要点と解説を生成する（失敗しても例外は出さない）
        budget_seconds を過ぎたら残りの記事は概要なしにする（朝刊の送信を遅らせないため）"""
        deadline = time.monotonic() + budget_seconds
        # 1 回あたりの待ち時間を短くする（既定は 600 秒・再試行 2 回）
        client = self.client.with_options(timeout=60, max_retries=1)
        for article in articles:
            if time.monotonic() >= deadline:
                logger.warning(f"概要生成の制限時間を超えたため残りをスキップ: {article.url}")
                continue
            try:
                body = fetch_body(article.url) if article.fetch_body else None
                article.detail_from_body = body is not None
                material = body or f"{article.title}\n{article.summary or ''}"
                response = client.messages.create(
                    model=self.model,
                    max_tokens=1500,
                    messages=[{
                        "role": "user",
                        "content": DETAIL_PROMPT.format(
                            title=article.title, material=material,
                            reader_note=f"{self.profile.reader_note}{self.profile.detail_note}"),
                    }],
                )
                parsed = parse_detail_response(response.content[0].text)
                if parsed is None:
                    logger.warning(f"概要の JSON を読めませんでした: {article.url}")
                    continue
                article.detail_points, article.detail_explanation = parsed
            except Exception as e:
                logger.error(f"概要の生成に失敗: {article.url} ({e})")
        done = sum(1 for a in articles if a.detail_explanation)
        logger.info(f"概要を生成: {done}/{len(articles)} 件")
        return articles
