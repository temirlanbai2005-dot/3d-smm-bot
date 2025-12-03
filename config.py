import os

class Config:
    TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
    CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY", "")
    CLAUDE_MODEL = "claude-3-5-sonnet-20241022"
    WEBHOOK_HOST = os.getenv("WEBHOOK_HOST", "")
    WEBHOOK_PATH = "/webhook"
    WEBAPP_HOST = "0.0.0.0"
    WEBAPP_PORT = int(os.getenv("PORT", 8000))
    NOTIFICATION_HOUR = 9
    SUBSCRIBERS_FILE = "subscribers.json"
    
    def validate(self):
        if not self.TELEGRAM_TOKEN:
            raise ValueError("TELEGRAM_TOKEN не установлен!")
        if not self.CLAUDE_API_KEY:
            raise ValueError("CLAUDE_API_KEY не установлен!")
        return True
    
    @property
    def webhook_url(self):
        return f"{self.WEBHOOK_HOST}{self.WEBHOOK_PATH}"

config = Config()

PROMPTS = {
    "trends": """Проанализируй тренды и дай ТОП-5 с адаптацией для 3D-художника. 
Для каждого тренда напиши пример поста для Twitter, Threads, LinkedIn.
Тренды: {data}""",
    
    "copywriter": """Обработай текст:
1. Исправь грамматику
2. Сделай короткую версию (1-2 предложения)
3. Сделай длинную версию (2-3 абзаца)
4. Сделай эмоциональную версию с эмодзи
5. Адаптируй для Twitter (280 символов), Threads, LinkedIn

Текст: {text}""",
    
    "competitor": """Проанализируй конкурента-3D художника:
{data}
Дай анализ: что работает, частота постов, форматы, рекомендации.""",
    
    "daily": """Сгенерируй для 3D-художника на {date} ({day}):
1. 💡 Идея дня для проекта
2. 🎯 3D совет дня
3. ⏰ Лучшее время для постинга
4. 🔥 Тренд дня"""
}
