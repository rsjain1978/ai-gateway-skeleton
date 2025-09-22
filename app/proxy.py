import httpx
from fastapi import HTTPException, status

async def proxy_request(method: str, url: str, headers: dict, body: bytes | None) -> httpx.Response:
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            resp = await client.request(method, url, headers=headers, content=body)
            return resp
        except httpx.RequestError as e:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))
