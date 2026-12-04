"""Telegram Bot API: the few calls Sellbird's bot needs, over HTTPS.

The token is your bot's, from @BotFather, kept in .env as TELEGRAM_BOT_TOKEN.
It never goes into a log line: errors are reported without the URL.
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger("sellbird.telegram")

API = "https://api.telegram.org"
MAX_TEXT = 4096


class TelegramError(Exception):
    """A Bot API call failed. ``blocked`` is True when the person blocked the bot."""

    def __init__(self, message: str, *, code: int = 0, blocked: bool = False):
        super().__init__(message)
        self.code = code
        self.blocked = blocked


class TelegramBot:
    def __init__(self, token: str, *, client: httpx.AsyncClient | None = None):
        self.token = (token or "").strip()
        self._client = client

    @property
    def configured(self) -> bool:
        return bool(self.token)

    async def _call(self, method: str, payload: dict | None = None, timeout: float = 40.0):
        if not self.token:
            raise TelegramError("No bot token: put TELEGRAM_BOT_TOKEN in .env")
        url = f"{API}/bot{self.token}/{method}"
        try:
            if self._client is not None:
                resp = await self._client.post(url, json=payload or {}, timeout=timeout)
            else:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(url, json=payload or {}, timeout=timeout)
        except httpx.HTTPError as e:
            raise TelegramError(f"{method}: could not reach Telegram ({type(e).__name__})") from None
        try:
            data = resp.json()
        except ValueError:
            raise TelegramError(f"{method}: HTTP {resp.status_code}", code=resp.status_code) from None
        if not data.get("ok"):
            desc = str(data.get("description") or f"HTTP {resp.status_code}")
            blocked = resp.status_code == 403 or "blocked" in desc.lower() or "deactivated" in desc.lower()
            raise TelegramError(f"{method}: {desc}", code=int(data.get("error_code") or resp.status_code),
                                blocked=blocked)
        return data.get("result")

    async def get_me(self) -> dict:
        return await self._call("getMe") or {}

    async def get_updates(self, offset: int = 0, timeout: int = 25) -> list[dict]:
        return await self._call("getUpdates", {
            "offset": offset, "timeout": timeout,
            "allowed_updates": ["message", "callback_query"],
        }, timeout=timeout + 15) or []

    async def send_message(self, chat_id: int, text: str, *, buttons: list[list[dict]] | None = None,
                           reply_to: int | None = None) -> dict:
        payload: dict = {"chat_id": chat_id, "text": (text or "")[:MAX_TEXT],
                         "disable_web_page_preview": True}
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": buttons}
        if reply_to:
            payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        return await self._call("sendMessage", payload) or {}

    async def edit_buttons(self, chat_id: int, message_id: int,
                           buttons: list[list[dict]] | None = None) -> None:
        try:
            await self._call("editMessageReplyMarkup", {
                "chat_id": chat_id, "message_id": message_id,
                "reply_markup": {"inline_keyboard": buttons or []}})
        except TelegramError as e:
            logger.debug(f"Telegram: could not change buttons: {e}")

    async def answer_callback(self, callback_id: str, text: str = "") -> None:
        try:
            await self._call("answerCallbackQuery", {"callback_query_id": callback_id,
                                                     "text": text[:190]})
        except TelegramError as e:
            logger.debug(f"Telegram: could not answer a button press: {e}")


def button(text: str, *, data: str = "", url: str = "") -> dict:
    """One inline button: a callback (data, at most 64 bytes) or a link."""
    if url:
        return {"text": text, "url": url}
    return {"text": text, "callback_data": data[:64]}
