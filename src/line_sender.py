import requests
import logging
from .config import LINE_CHANNEL_ACCESS_TOKEN, LINE_USER_ID

logger = logging.getLogger(__name__)


class LineSender:
    """LINE Messaging API でメッセージを送信"""

    API_URL = "https://api.line.me/v2/bot/message/push"
    HEADERS = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}"
    }

    @staticmethod
    def send_message(message_content) -> bool:
        """メッセージを 1 件送信（文字列ならテキストメッセージにする）"""
        if isinstance(message_content, str):
            message_content = {"type": "text", "text": message_content}
        return LineSender.send_messages([message_content])

    @staticmethod
    def send_messages(messages: list[dict]) -> bool:
        """最大 5 件のメッセージを 1 回の push で送信（LINE の通数は 1 通として数えられる）
        返り値: 成功時 True、失敗時 False
        """
        if not LINE_CHANNEL_ACCESS_TOKEN or not LINE_USER_ID:
            logger.error("LINE_CHANNEL_ACCESS_TOKEN or LINE_USER_ID is not set")
            return False
        if len(messages) > 5:
            logger.warning(f"1 回の push は 5 件までのため、{len(messages)} 件中 5 件だけ送ります")

        payload = {"to": LINE_USER_ID, "messages": messages[:5]}
        try:
            response = requests.post(
                LineSender.API_URL,
                json=payload,
                headers=LineSender.HEADERS,
                timeout=10
            )
            if response.status_code == 200:
                logger.info(f"Message sent successfully to LINE ({len(payload['messages'])} messages)")
                return True
            logger.error(f"Failed to send message. Status: {response.status_code}, Response: {response.text}")
            return False
        except requests.RequestException as e:
            logger.error(f"Error sending message to LINE: {e}")
            return False
