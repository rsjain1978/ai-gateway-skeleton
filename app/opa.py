from typing import Dict, Any
import httpx
from fastapi import HTTPException, status

async def evaluate_opa(opa_url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(opa_url, json=payload)
        if resp.status_code // 100 != 2:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"OPA error: {resp.text}")
        data = resp.json()
        result = data.get("result", {})
        allow = bool(result.get("allow", False))
        return {"allow": allow, "detail": result}
