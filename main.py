import asyncio
import telebot;
from telebot.types import CallbackQuery as CallBackQuery
from telebot.async_telebot import AsyncTeleBot;

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bs4 import BeautifulSoup

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("Укажи токен бота в переменной окружения TELEGRAM_BOT_TOKEN.")

bot: AsyncTeleBot = AsyncTeleBot(TOKEN)

FRUITS = ("rocket", "spin", "blade", "spring", "bomb", "smoke", "spike", "flame", "ice", "sand",
          "dark", "eagle", "diamond", "light", "rubber", "ghost", "magma", "quake", "buddha",
          "love", "creation", "spider", "sound", "phoenix", "portal", "lightning", "pain",
          "blizzard", "gravity", "mammoth", "trex", "dough", "shadow", "venom", "gas",
          "spirit", "tiger", "yeti", "magnet", "kitsune", "control", "dragon")

FRUIT_DATA = {
    "rocket": {"name": "🚀Ракета", "original_name": "Rocket"},
    "spin": {"name": "🌪️Спин", "original_name": "Spin"},
    "blade": {"name": "🗡️Клинок", "original_name": "Blade"},
    "spring": {"name": "🌀Пружина", "original_name": "Spring"},
    "bomb": {"name": "💣Бомба", "original_name": "Bomb"},
    "smoke": {"name": "💨Дым", "original_name": "Smoke"},
    "spike": {"name": "🌵Шип", "original_name": "Spike"},
    "flame": {"name": "🔥Огонь", "original_name": "Flame"},
    "ice": {"name": "❄️Лёд", "original_name": "Ice"},
    "sand": {"name": "🏜️Песок", "original_name": "Sand"},
    "dark": {"name": "🌑Тьма", "original_name": "Dark"},
    "eagle": {"name": "🦅Орёл", "original_name": "Eagle"},
    "diamond": {"name": "💎Алмаз", "original_name": "Diamond"},
    "light": {"name": "✨Свет", "original_name": "Light"},
    "rubber": {"name": "🤸Резина", "original_name": "Rubber"},
    "ghost": {"name": "👻Призрак", "original_name": "Ghost"},
    "magma": {"name": "🌋Магма", "original_name": "Magma"},
    "quake": {"name": "🌎Тряска", "original_name": "Quake"},
    "buddha": {"name": "🧘Будда", "original_name": "Buddha"},
    "love": {"name": "❤️Любовь", "original_name": "Love"},
    "creation": {"name": "🎨Творение", "original_name": "Creation"},
    "spider": {"name": "🕷️Паук", "original_name": "Spider"},
    "sound": {"name": "🎵Звук", "original_name": "Sound"},
    "phoenix": {"name": "🐦‍🔥Феникс", "original_name": "Phoenix"},
    "portal": {"name": "🚪Портал", "original_name": "Portal"},
   "lightning":{"name": "⚡Молния", "original_name": "Lightning"},
   "pain":{"name": "💢Боль", "original_name": "Pain"},
   "blizzard":{"name": "🌨️Метель", "original_name": "Blizzard"},
   "gravity":{"name": "🪐Гравитация", "original_name": "Gravity"},
   "mammoth":{"name": "🐘Мамонт", "original_name": "Mammoth"},
   "trex":{"name": "🦖T-Rex", "original_name": "T-Rex"},
   "dough":{"name": "🍩Тесто", "original_name": "Dough"},
   "shadow":{"name": "🌑Тень", "original_name": "Shadow"},
   "venom":{"name": "🐍Яд", "original_name": "Venom"},
   "gas":{"name": "☁️Газ", "original_name": "Gas"},
   "spirit":{"name": "👻👻Дух", "original_name": "Spirit"},
   "tiger":{"name": "🐯Тигр", "original_name": "Tiger"},
   "yeti":{"name": "🧊Йети", "original_name": "Yeti"},
   "magnet":{"name": "🧲Магнит", "original_name": "Magnet"},
   "kitsune":{"name": "🦊Кицунэ", "original_name": "Kitsune"},
   "control":{"name": "🎮Контроль", "original_name": "Control"},
   "dragon":{"name": "🐉Дракон", "original_name": "Dragon"}
}

SMILE_AGREE = "✔️"
SMILE_DISAGREE = "❌"

STOCK_URL = "https://fruityblox.com/stock"
SUBSCRIPTIONS_PATH = Path("data/user_selections.json")
REQUEST_TIMEOUT = 25
CHECK_INTERVAL = timedelta(hours=4)
CHECK_MIRAGE_INTERVAL = timedelta(hours=2)


class StockError(RuntimeError):
    pass


users: dict[int, dict[str, bool]] = {}


def load_user_fruit_selections() -> dict[int, dict[str, bool]]:
    if not SUBSCRIPTIONS_PATH.exists():
        return {}

    try:
        data = json.loads(SUBSCRIPTIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StockError(f"Не удалось прочитать подписки пользователей: {exc}") from exc

    if not isinstance(data, dict):
        raise StockError("Файл подписок должен содержать JSON-объект.")

    loaded: dict[int, dict[str, bool]] = {}
    for raw_chat_id, selection in data.items():
        try:
            chat_id = int(raw_chat_id)
        except (TypeError, ValueError) as exc:
            raise StockError(f"Некорректный chat_id в файле подписок: {raw_chat_id}") from exc

        if not isinstance(selection, dict):
            raise StockError(f"Подписки чата {chat_id} должны быть JSON-объектом.")

        loaded[chat_id] = {}
        for fruit in FRUITS:
            selected = selection.get(fruit, False)
            if not isinstance(selected, bool):
                raise StockError(f"Некорректный выбор фрукта {fruit} для чата {chat_id}.")
            loaded[chat_id][fruit] = selected

    return loaded


def save_user_fruit_selections() -> None:
    SUBSCRIPTIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = SUBSCRIPTIONS_PATH.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(users, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp_path.replace(SUBSCRIPTIONS_PATH)

def get_user_fruit_selection(user_id: int) -> dict[str, bool]:
    if user_id not in users:
        users[user_id] = {fruit: False for fruit in FRUITS}
    return users[user_id]

def set_user_fruit_selection(user_id: int, fruit: str, selected: bool) -> None:
    if user_id not in users:
        users[user_id] = {fruit: False for fruit in FRUITS}
    users[user_id][fruit] = selected
    save_user_fruit_selections()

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


def fetch_mirage_stock() -> list[str]:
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
            if tag.get_text(" ", strip=True).casefold() == "mirage"
        ),
        None,
    )
    if normal_heading is None:
        raise StockError("Не найден заголовок Mirage на странице источника.")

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
            if sibling.name in ("h2", "h3") and sibling.get_text(" ", strip=True).casefold() == "normal":
                break
            if sibling.name == "h3":
                name = sibling.get_text(" ", strip=True)
                if name:
                    fruits.append(name)

    # De-duplicate while preserving order. Empty/invalid data must never
    # overwrite state, otherwise a temporary scraper failure could hide Kitsune.
    fruits = list(dict.fromkeys(fruits))
    if not fruits:
        raise StockError("Не удалось извлечь фрукты из секции Mirage; состояние не изменено.")

    return fruits


def next_stock_check(now: datetime) -> datetime:
    now_utc = now.astimezone(timezone.utc)
    check_hour = (now_utc.hour // 4) * 4
    next_check = now_utc.replace(
        hour=check_hour,
        minute=10,
        second=0,
        microsecond=0,
    )
    if next_check < now_utc:
        next_check += CHECK_INTERVAL
    return next_check

def next_mirage_stock_check(now: datetime) -> datetime:
    now_utc = now.astimezone(timezone.utc)
    check_hour = (now_utc.hour // 2) * 2
    next_check = now_utc.replace(
        hour=check_hour,
        minute=10,
        second=0,
        microsecond=0,
    )
    if next_check < now_utc:
        next_check += CHECK_MIRAGE_INTERVAL
    return next_check


async def stock_monitor() -> None:
    while True:
        now = datetime.now(timezone.utc)
        next_check = next_stock_check(now)
        next_mirage_check = next_mirage_stock_check(now)
        # Take the earlier check time
        if next_mirage_check < next_check:
            next_check = next_mirage_check
        await asyncio.sleep((next_check - now).total_seconds())

        try:
            stock = await asyncio.to_thread(fetch_stock)
            mirage_stock = await asyncio.to_thread(fetch_mirage_stock)
        except (urllib.error.URLError, TimeoutError, StockError) as exc:
            print(f"Не удалось проверить Stock: {exc}", file=sys.stderr)
            continue

        stock_names = {name.casefold() for name in stock}
        for chat_id, selection in list(users.items()):
            matching_fruits = [
                fruit
                for fruit in FRUITS
                if selection.get(fruit, False)
                and FRUIT_DATA[fruit]["original_name"].casefold() in stock_names
            ]
            if not matching_fruits:
                continue

            names = ", ".join(FRUIT_DATA[fruit]["name"] for fruit in matching_fruits)
            try:
                await bot.send_message(
                    chat_id,
                    f"🔔 В обычном Stock появились выбранные фрукты: {names}",
                )
            except telebot.apihelper.ApiException as exc:
                print(
                    f"Не удалось отправить уведомление в чат {chat_id}: {exc}",
                    file=sys.stderr,
                )

        mirage_stock_names = {name.casefold() for name in mirage_stock}
        for chat_id, selection in list(users.items()):
            matching_fruits = [
                fruit
                for fruit in FRUITS
                if selection.get(fruit, False)
                and FRUIT_DATA[fruit]["original_name"].casefold() in mirage_stock_names
            ]
            if not matching_fruits:
                continue

            names = ", ".join(FRUIT_DATA[fruit]["name"] for fruit in matching_fruits)
            try:
                await bot.send_message(
                    chat_id,
                    f"🔔 В Mirage Stock появились выбранные фрукты: {names}",
                )
            except telebot.apihelper.ApiException as exc:
                print(
                    f"Не удалось отправить уведомление в чат {chat_id}: {exc}",
                    file=sys.stderr,
                )


@bot.message_handler(commands=["start", "начать"])
async def welcome(message : telebot.types.Message):
    chat_id = message.chat.id
    keyboard = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    select_fruits_button = telebot.types.KeyboardButton("✔️Выбрать фрукты❌")
    current_stock_button = telebot.types.KeyboardButton("📅Текущий Stock📅")
    settings_button = telebot.types.KeyboardButton("⚙️Настройки⚙️")
    bot_status_button = telebot.types.KeyboardButton("🤖Статус бота🤖")
    keyboard.add(select_fruits_button, current_stock_button, settings_button, bot_status_button)
    await bot.send_message(chat_id, "Привет!😉 Я могу уведомлять тебя о появлении фрукта Kitsune 🦊 у обычного торговца Blox Fruits а также остальные интересующие тебя фрукты 🍈. Чтобы выбрать фрукты для уведомлений, используй команду /select_fruits.\nЧтобы просмотреть текущий Stock, используй команду /current_stock.", reply_to_message_id=message.message_id, reply_markup=keyboard)
    

def create_fruits_keyboard(user_id: int) -> telebot.types.InlineKeyboardMarkup:
    keyboard = telebot.types.InlineKeyboardMarkup()
    user_fruit_selection = get_user_fruit_selection(user_id)

    buttons: list[telebot.types.InlineKeyboardButton] = []
    for fruit_name in FRUITS:
        fruit_data = FRUIT_DATA[fruit_name]
        selected = user_fruit_selection.get(fruit_name, False)
        button_text = f"{fruit_data['name']}{SMILE_AGREE if selected else SMILE_DISAGREE}"
        button = telebot.types.InlineKeyboardButton(button_text, callback_data=fruit_name)
        buttons.append(button)
    keyboard.add(*buttons)

    common_fruits_button = telebot.types.InlineKeyboardButton("🍈Общие фрукты🍈", callback_data="common_fruits")
    uncommon_fruits_button = telebot.types.InlineKeyboardButton("🍉Редкие фрукты🍉", callback_data="uncommon_fruits")
    rare_fruits_button = telebot.types.InlineKeyboardButton("🍍Очень редкие фрукты🍍", callback_data="rare_fruits")
    legendary_fruits_button = telebot.types.InlineKeyboardButton("🍇Легендарные фрукты🍇", callback_data="legendary_fruits")
    mythical_fruits_button = telebot.types.InlineKeyboardButton("🍒Мифические фрукты🍒", callback_data="mythical_fruits")
    keyboard.add(common_fruits_button, uncommon_fruits_button, rare_fruits_button, legendary_fruits_button, mythical_fruits_button)
    
    select_all_button = telebot.types.InlineKeyboardButton("✔️Выбрать все✔️", callback_data="select_all")
    deselect_all_button = telebot.types.InlineKeyboardButton("❌Снять все❌", callback_data="deselect_all")
    keyboard.add(select_all_button, deselect_all_button)

    return keyboard

@bot.callback_query_handler(func=lambda call: True)
async def change_fruit(call: telebot.types.CallbackQuery):
    #print(f"Change fruit function was evaluated with data {call.data}")
    await bot.answer_callback_query(call.id)

    if call.message is None:
        return

    user_id = call.message.chat.id
    user_fruit_selection = get_user_fruit_selection(user_id)

    if call.data in FRUITS:
        set_user_fruit_selection(user_id, call.data, not user_fruit_selection[call.data])
    elif call.data in ("select_all", "deselect_all"):
        selected = call.data == "select_all"
        for fruit in FRUITS:
            set_user_fruit_selection(user_id, fruit, selected)
    elif call.data in (
        "common_fruits",
        "uncommon_fruits",
        "rare_fruits",
        "legendary_fruits",
        "mythical_fruits",
    ):
        fruits_to_toggle = []
        match call.data:
            case "common_fruits":
                fruits_to_toggle = ["rocket", "spin", "blade", "spring", "bomb", "smoke", "spike"]
            case "uncommon_fruits":
                fruits_to_toggle = ["flame", "ice", "sand", "dark", "eagle", "diamond"]
            case "rare_fruits":
                fruits_to_toggle = ["light", "rubber", "ghost", "magma"]
            case "legendary_fruits":
                fruits_to_toggle = ["quake", "buddha", "love", "creation", "spider", "sound", "portal", "lightning", "pain", "blizzard"]
            case "mythical_fruits":
                fruits_to_toggle = ["gravity", "mammoth", "trex", "dough", "shadow", "venom", "gas", "spirit", "tiger", "yeti", "magnet", "kitsune", "control", "dragon"]

        for fruit in fruits_to_toggle:
            set_user_fruit_selection(user_id, fruit, not user_fruit_selection[fruit])
    else:
        return

    # Update the keyboard
    updated_keyboard = create_fruits_keyboard(user_id)
    current_keyboard = call.message.reply_markup
    if current_keyboard is None or updated_keyboard.to_dict() != current_keyboard.to_dict():
        try:
            await bot.edit_message_reply_markup(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                reply_markup=updated_keyboard,
            )
        except telebot.apihelper.ApiException as exc:
            if "message is not modified" not in str(exc):
                raise

@bot.message_handler()
async def on_command(message : telebot.types.Message):
    if message.text == "✔️Выбрать фрукты❌":
        user_id = message.chat.id

        await bot.send_message(message.chat.id, "Выбери фрукты, которые хочешь видеть в уведомлениях", reply_to_message_id=message.message_id, reply_markup=create_fruits_keyboard(user_id))
    elif message.text == "📅Текущий Stock📅":
        fruits = fetch_stock()
        mirage_fruits = fetch_mirage_stock()
        await bot.send_message(message.chat.id, f"Обычный Stock: {', '.join( FRUIT_DATA[str.lower(fruit)]['name'] for fruit in fruits)}", reply_to_message_id=message.message_id)
        await bot.send_message(message.chat.id, f"Mirage Stock: {', '.join( FRUIT_DATA[str.lower(fruit)]['name'] for fruit in mirage_fruits)}", reply_to_message_id=message.message_id)
    elif message.text == "⚙️Настройки⚙️":
        await bot.send_message(message.chat.id, "Настройки бота пока недоступны.", reply_to_message_id=message.message_id)
    elif message.text == "🤖Статус бота🤖":
        await bot.send_message(message.chat.id, "Бот работает нормально.", reply_to_message_id=message.message_id)
    else:
        await bot.send_message(message.chat.id, "Неизвестная команда. Пожалуйста, выбери одну из доступных опций.", reply_to_message_id=message.message_id)


async def run_bot() -> None:
    users.update(load_user_fruit_selections())
    monitor_task = asyncio.create_task(stock_monitor())
    try:
        await bot.polling(non_stop=True)
    finally:
        monitor_task.cancel()
        try:
            await monitor_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    asyncio.run(run_bot())