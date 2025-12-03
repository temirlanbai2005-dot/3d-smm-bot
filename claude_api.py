import aiohttp
import asyncio
from config import config

class ClaudeAPI:
    BASE_URL = "https://api.anthropic.com/v1/messages"
    
    def __init__(self):
        self._session = None
    
    async def get_session(self):
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": config.CLAUDE_API_KEY,
                    "anthropic-version": "2023-06-01"
                },
                timeout=aiohttp.ClientTimeout(total=120)
            )
        return self._session
    
    async def send_message(self, prompt, system=None):
        session = await self.get_session()
        
        payload = {
            "model": config.CLAUDE_MODEL,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}]
        }
        if system:
            payload["system"] = system
        
        for attempt in range(3):
            try:
                async with session.post(self.BASE_URL, json=payload) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data["content"][0]["text"]
                    elif response.status == 429:
                        await asyncio.sleep(60)
                    else:
                        error = await response.text()
                        raise Exception(f"Ошибка API: {response.status} - {error}")
            except aiohttp.ClientError as e:
                if attempt < 2:
                    await asyncio.sleep(2)
                else:
                    raise Exception(f"Сетевая ошибка: {e}")
        
        raise Exception("Не удалось получить ответ от Claude")
    
    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

claude = ClaudeAPI()
