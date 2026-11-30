from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

STOCK_URL = "https://fruityblox.com/stock"
STATE_PATH = Path("data/stock_state.json")
TARGET_FRUIT = os.getenv("TARGET_FRUIT", "Kitsune").strip().casefold()
REQUEST_TIMEOUT = 25


class StockError(RuntimeError):
    pass


def fetch_stock() -> list[str]:
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; KitsuneHunter/1.0; +https://github.com/)"
    }
    request = urllib.request.Request(STOCK_URL, headers=headers)
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        html = response.read().decode("utf-8", errors="replace")

    soup = BeautifulSoup(html, "html.parser")
    normal_heading = next(
        (
            tag for tag in soup.find_all(["h2", "h3"])
            if tag.get_text(" ", strip=True).casefold() == "normal"
        ),
        None,
    )
    if normal_heading is None:
        raise StockError("Не найден заголовок Normal на странице источника.")

    # FruityBlox currently groups each dealer in a <section>.
    section = normal_heading.find_parent("section")
    if section is not None:
        fruits = [
            tag.get_text(" ", strip=True)
            for tag in section.find_all("h3")
            if tag.get_text(" ", strip=True)
        ]
    else:
        # Fallback: inspect siblings until the next dealer heading.
        fruits = []
        for sibling in normal_heading.find_all_next():
            if sibling.name in ("h2", "h3") and sibling.get_text(" ", strip=True).casefold() == "mirage":
                break
            if sibling.name == "h3":
                name = sibling.get_text(" ", strip=True)
                if name:
                    fruits.append(name)

    # De-duplicate while preserving order. Empty/invalid data must never
    # overwrite state, otherwise a temporary scraper failure could hide Kitsune.
    fruits = list(dict.fromkeys(fruits))
    if not fruits:
        raise StockError("Не удалось извлечь фрукты из секции Normal; состояние не изменено.")

    return fruits


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"last_normal_stock": None, "kitsune_alerted": False}

    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("state must be an object")
        return data
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise StockError(f"Не удалось прочитать файл состояния: {exc}") from exc


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = STATE_PATH.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp_path.replace(STATE_PATH)


def send_telegram(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        raise StockError("Не заданы TELEGRAM_BOT_TOKEN и/или TELEGRAM_CHAT_ID.")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = json.dumps(
        {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not payload.get("ok"):
        raise StockError(f"Telegram API вернул ошибку: {payload}")


def main() -> int:
    fruits = fetch_stock()
    state = load_state()

    previous = state.get("last_normal_stock")
    previous_has_target = (
        isinstance(previous, list)
        and any(str(name).casefold() == TARGET_FRUIT for name in previous)
    )
    current_has_target = any(name.casefold() == TARGET_FRUIT for name in fruits)

    print("Обычный Stock:", ", ".join(fruits))
    print(f"{TARGET_FRUIT.title()} найден:", current_has_target)

    # Alert only on the transition from absent -> present.
    # On first launch, notify if the target is already in stock.
    should_alert = current_has_target and not previous_has_target

    if should_alert:
        message = (
            "🦊 KITSUNE FOUND!\n\n"
            "Kitsune появился у обычного торговца Blox Fruits.\n"
            f"Текущий обычный Stock: {', '.join(fruits)}\n\n"
            "Зайди в игру и проверь магазин: "
            "https://www.roblox.com/games/2753915549/Blox-Fruits"
        )
        send_telegram(message)
        print("Telegram: уведомление отправлено.")

    state["last_normal_stock"] = fruits
    state["last_checked_utc"] = __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc
    ).isoformat()
    state["target_fruit"] = TARGET_FRUIT
    save_state(state)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (urllib.error.URLError, TimeoutError, StockError) as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        raise SystemExit(1)
