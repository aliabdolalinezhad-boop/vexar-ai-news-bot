from __future__ import annotations

import html
from typing import Optional

from . import config


async def update_status(message, text: str) -> None:
    if message is None:
        return
    try:
        await message.edit_text(text)
    except Exception:
        pass


def build_caption(title: str, body: str, link: Optional[str], repost: bool = False) -> str:
    lines = [f"📰 <b>{html.escape(title)}</b>", ""]
    if repost:
        lines.append("🔁 <b>بازنشر</b>")
        lines.append("")
    lines.append(html.escape(body, quote=False))
    if link:
        lines.extend(["", f'<a href="{html.escape(link, quote=True)}">🔗 منبع خبر</a>'])
    if config.CHANNEL_ID:
        lines.append(html.escape(config.CHANNEL_ID, quote=False))
    return "\n".join(lines)
