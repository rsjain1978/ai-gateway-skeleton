import aioredis
import datetime
from typing import Optional

class BudgetEnforcer:
    def __init__(self, redis_url: Optional[str], daily_token_cap: int, daily_cost_cap: float):
        self.redis_url = redis_url
        self.daily_token_cap = daily_token_cap
        self.daily_cost_cap = daily_cost_cap
        self._redis = None

    async def connect(self):
        if self.redis_url:
            self._redis = await aioredis.from_url(self.redis_url, decode_responses=True)

    async def close(self):
        if self._redis:
            await self._redis.close()

    def _key(self, bu_id: str, app_id: str, metric: str) -> str:
        day = datetime.datetime.utcnow().strftime("%Y%m%d")
        return f"budget:{day}:{bu_id}:{app_id}:{metric}"

    async def add_usage(self, bu_id: str, app_id: str, tokens: int, cost_usd: float):
        if not self._redis:
            return
        await self._redis.incrby(self._key(bu_id, app_id, "tokens"), tokens)
        await self._redis.incrbyfloat(self._key(bu_id, app_id, "cost"), cost_usd)

    async def check_caps(self, bu_id: str, app_id: str) -> tuple[bool, str | None, int, float]:
        if not self._redis:
            return True, None, 0, 0.0
        tokens = int(await self._redis.get(self._key(bu_id, app_id, "tokens")) or 0)
        cost = float(await self._redis.get(self._key(bu_id, app_id, "cost")) or 0.0)
        if tokens > self.daily_token_cap:
            return False, "BUDGET_EXCEEDED_TOKENS", tokens, cost
        if cost > self.daily_cost_cap:
            return False, "BUDGET_EXCEEDED_COST", tokens, cost
        return True, None, tokens, cost
