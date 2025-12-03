import asyncio
import logging
import sys
import json
import os
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Update, Message, BotCommand
from aiogram.filters import Command
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
import aiohttp
import feedparser

from config import config, PROMPTS
from claude_api import claude

# Логирование
logging.basicConfig(level=logging.INFO, stream=sys.stdout)
logger = logging.getLogger(__name__)

# Бот и диспетчер
bot = Bot(token=config.TELEGRAM_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
scheduler = AsyncIOScheduler()

# Хранение подписчиков
SUBSCRIBERS = set()

def load_subscribers():
    global SUBSCRIBERS
    try:
        if os.path.exists(config.SUBSCRIBERS_FILE):
            with open(config.SUBSCRIBERS_FILE, 'r') as f:
                SUBSCRIBERS = set(json.load(f).get("subs", []))
    except:
        SUBSCRIBERS = set()

def save_subscribers():
    with open(config.SUBSCRIBERS_FILE, 'w') as f:
        json.dump({"subs": list(SUBSCRIBERS)}, f)

# ============ СОСТОЯНИЯ ============
class CopywriterState(StatesGroup):
    waiting = State()

class CompetitorState(StatesGroup):
    waiting = State()

# ============ ПАРСИНГ ТРЕНДОВ ============
async def fetch_reddit():
    trends = []
    try:
        async with aiohttp.ClientSession() as session:
            for sub in ["blender", "3Dmodeling", "Cinema4D"]:
                url = f"https://www.reddit.com/r/{sub}/hot.json?limit=5"
                async with session.get(url, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        for post in data.get("data", {}).get("children", [])[:3]:
                            p = post.get("data", {})
                            trends.append(f"r/{sub}: {p.get('title', '')} (👆{p.get('score', 0)})")
                await asyncio.sleep(1)
    except Exception as e:
        logger.error(f"Reddit error: {e}")
    return trends

async def fetch_google_trends():
    trends = []
    try:
        feed = await asyncio.get_event_loop().run_in_executor(
            None, feedparser.parse, 
            "https://trends.google.com/trends/trendingsearches/daily/rss?geo=US"
        )
        for entry in feed.entries[:5]:
            trends.append(f"Google: {entry.get('title', '')}")
    except Exception as e:
        logger.error(f"Google Trends error: {e}")
    return trends

# ============ КОМАНДЫ ============
@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer("""
🎨 <b>3D SMM Assistant</b> 🎨

Я помогу тебе с контентом для соцсетей!

<b>Команды:</b>
🔥 /trends — актуальные тренды
✍️ /copywriter — обработка текста
🔍 /competitor — анализ конкурента
📅 /daily — контент дня
🔔 /subscribe — ежедневные советы
🔕 /unsubscribe — отписаться
❓ /help — помощь
""")

@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer("""
<b>Как пользоваться:</b>

<b>/trends</b> — сканирую Reddit, Google и даю идеи для постов

<b>/copywriter</b> — отправь текст, я сделаю:
• Проверку грамматики
• Короткую и длинную версии
• Адаптацию для Twitter/Threads/LinkedIn

<b>/competitor</b> — напиши имя 3D-художника, получи анализ

<b>/daily</b> — идея + совет + тренд дня

<b>/subscribe</b> — буду присылать советы каждый день в 12:00 МСК
""")

@router.message(Command("trends"))
async def cmd_trends(message: Message):
    msg = await message.answer("⏳ Сканирую тренды...")
    
    try:
        reddit = await fetch_reddit()
        google = await fetch_google_trends()
        
        all_trends = reddit + google
        
        if all_trends:
            trends_text = "\n".join(all_trends)
        else:
            trends_text = "Не удалось получить тренды, генерирую на основе AI..."
        
        prompt = PROMPTS["trends"].format(data=trends_text)
        result = await claude.send_message(prompt, "Ты эксперт по SMM для 3D-художников")
        
        await msg.delete()
        
        # Разбиваем длинные сообщения
        if len(result) > 4000:
            parts = [result[i:i+4000] for i in range(0, len(result), 4000)]
            for part in parts:
                await message.answer(f"🔥 <b>ТРЕНДЫ</b>\n\n{part}")
        else:
            await message.answer(f"🔥 <b>ТРЕНДЫ</b>\n\n{result}")
            
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка: {e}")

@router.message(Command("copywriter"))
async def cmd_copywriter(message: Message, state: FSMContext):
    await state.set_state(CopywriterState.waiting)
    await message.answer("✍️ Отправь мне текст для обработки.\n\nДля отмены: /cancel")

@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("✅ Отменено")

@router.message(CopywriterState.waiting)
async def process_copywriter(message: Message, state: FSMContext):
    if not message.text:
        return await message.answer("Отправь текстовое сообщение")
    
    msg = await message.answer("⏳ Обрабатываю...")
    
    try:
        prompt = PROMPTS["copywriter"].format(text=message.text)
        result = await claude.send_message(prompt, "Ты профессиональный копирайтер")
        
        await msg.delete()
        
        if len(result) > 4000:
            parts = [result[i:i+4000] for i in range(0, len(result), 4000)]
            for part in parts:
                await message.answer(f"✍️ <b>РЕЗУЛЬТАТ</b>\n\n{part}")
        else:
            await message.answer(f"✍️ <b>РЕЗУЛЬТАТ</b>\n\n{result}")
        
        await state.clear()
        
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка: {e}")
        await state.clear()

@router.message(Command("competitor"))
async def cmd_competitor(message: Message, state: FSMContext):
    await state.set_state(CompetitorState.waiting)
    await message.answer("🔍 Напиши имя или username 3D-художника для анализа.\n\nДля отмены: /cancel")

@router.message(CompetitorState.waiting)
async def process_competitor(message: Message, state: FSMContext):
    if not message.text:
        return await message.answer("Отправь текстовое сообщение")
    
    msg = await message.answer("⏳ Анализирую...")
    
    try:
        prompt = PROMPTS["competitor"].format(data=f"Конкурент: {message.text}")
        result = await claude.send_message(prompt, "Ты аналитик социальных сетей")
        
        await msg.delete()
        
        if len(result) > 4000:
            parts = [result[i:i+4000] for i in range(0, len(result), 4000)]
            for part in parts:
                await message.answer(f"🔍 <b>АНАЛИЗ</b>\n\n{part}")
        else:
            await message.answer(f"🔍 <b>АНАЛИЗ</b>\n\n{result}")
        
        await state.clear()
        
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка: {e}")
        await state.clear()

@router.message(Command("daily"))
async def cmd_daily(message: Message):
    msg = await message.answer("⏳ Генерирую контент дня...")
    
    try:
        now = datetime.now()
        days_ru = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
        
        prompt = PROMPTS["daily"].format(
            date=now.strftime("%Y-%m-%d"),
            day=days_ru[now.weekday()]
        )
        result = await claude.send_message(prompt, "Ты креативный директор для 3D-художников")
        
        await msg.delete()
        await message.answer(f"🌅 <b>КОНТЕНТ ДНЯ</b>\n\n{result}")
        
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка: {e}")

@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message):
    user_id = message.from_user.id
    if user_id in SUBSCRIBERS:
        await message.answer("✅ Ты уже подписан!\n\nУведомления приходят в 12:00 МСК")
    else:
        SUBSCRIBERS.add(user_id)
        save_subscribers()
        await message.answer("🔔 Подписка оформлена!\n\nКаждый день в 12:00 МСК ты будешь получать:\n• Идею дня\n• 3D совет\n• Актуальный тренд\n\nОтписаться: /unsubscribe")

@router.message(Command("unsubscribe"))
async def cmd_unsubscribe(message: Message):
    user_id = message.from_user.id
    if user_id in SUBSCRIBERS:
        SUBSCRIBERS.discard(user_id)
        save_subscribers()
        await message.answer("🔕 Ты отписался от уведомлений")
    else:
        await message.answer("Ты не был подписан")

# ============ ЕЖЕДНЕВНЫЕ УВЕДОМЛЕНИЯ ============
async def send_daily_notifications():
    if not SUBSCRIBERS:
        return
    
    logger.info(f"Отправка уведомлений {len(SUBSCRIBERS)} подписчикам")
    
    now = datetime.now()
    days_ru = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
    
    try:
        prompt = PROMPTS["daily"].format(
            date=now.strftime("%Y-%m-%d"),
            day=days_ru[now.weekday()]
        )
        content = await claude.send_message(prompt, "Ты креативный директор")
        
        for user_id in SUBSCRIBERS.copy():
            try:
                await bot.send_message(user_id, f"🌅 <b>ДОБРОЕ УТРО!</b>\n\n{content}")
                await asyncio.sleep(0.5)
            except Exception as e:
                logger.error(f"Ошибка отправки {user_id}: {e}")
                
    except Exception as e:
        logger.error(f"Ошибка генерации: {e}")

# ============ FASTAPI ============
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Запуск бота...")
    
    config.validate()
    load_subscribers()
    
    dp.include_router(router)
    
    # Команды бота
    await bot.set_my_commands([
        BotCommand(command="start", description="🏠 Меню"),
        BotCommand(command="trends", description="🔥 Тренды"),
        BotCommand(command="copywriter", description="✍️ Копирайтер"),
        BotCommand(command="competitor", description="🔍 Анализ конкурента"),
        BotCommand(command="daily", description="📅 Контент дня"),
        BotCommand(command="subscribe", description="🔔 Подписаться"),
        BotCommand(command="help", description="❓ Помощь"),
    ])
    
    # Планировщик (9:00 UTC = 12:00 MSK)
    scheduler.add_job(send_daily_notifications, CronTrigger(hour=9, minute=0))
    scheduler.start()
    
    # Webhook
    if config.WEBHOOK_HOST:
        await bot.set_webhook(config.webhook_url, drop_pending_updates=True)
        logger.info(f"Webhook: {config.webhook_url}")
    
    logger.info("Бот запущен!")
    yield
    
    # Shutdown
    scheduler.shutdown()
    await claude.close()
    await bot.session.close()

app = FastAPI(lifespan=lifespan)

@app.post("/webhook")
async def webhook(request: Request):
    try:
        data = await request.json()
        update = Update.model_validate(data)
        await dp.feed_update(bot, update)
    except Exception as e:
        logger.error(f"Webhook error: {e}")
    return Response(status_code=200)

@app.get("/")
async def root():
    return {"status": "running", "bot": "3D SMM Assistant"}

@app.get("/health")
async def health():
    return {"status": "ok"}
