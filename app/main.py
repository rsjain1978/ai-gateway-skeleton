from fastapi import FastAPI, Request, Response, HTTPException, status, Depends
from fastapi.responses import JSONResponse
import httpx, json, time
from typing import Dict, Any
from .config import settings
from .security import OIDCValidator, extract_identity
from .opa import evaluate_opa
from .observability import setup_tracing, otel_middleware
from .guardrails import inbound_check, outbound_check
from .budgets import BudgetEnforcer
from .utils import new_request_id, json_dumps, build_identity_headers
from .proxy import proxy_request
import logging, sys

logger = logging.getLogger("ai-gateway")
handler = logging.StreamHandler(sys.stdout)
formatter = logging.Formatter('%(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)
logger.setLevel(logging.INFO)

setup_tracing(settings.SERVICE_NAME, settings.OTEL_EXPORTER_OTLP_ENDPOINT)
app = FastAPI(title="AI Gateway", version="1.0.0")
app.add_middleware(otel_middleware)

oidc = OIDCValidator(settings.JWT_ISSUER, settings.JWT_AUDIENCE, settings.OIDC_JWKS_URL)

import json as _json
BU_GROUP_MAP = _json.loads(settings.BU_GROUP_MAP_JSON or "{}")
MCP_MAP = _json.loads(settings.MCP_MAP_JSON or "{}")
budget = BudgetEnforcer(settings.REDIS_URL, settings.DAILY_TOKEN_CAP, settings.DAILY_COST_CAP_USD)

@app.on_event("startup")
async def on_startup():
    await budget.connect()

@app.on_event("shutdown")
async def on_shutdown():
    await budget.close()

def log_event(event: Dict[str, Any]):
    logger.info(json_dumps(event))

async def authenticate(request: Request) -> Dict[str, Any]:
    auth = request.headers.get("Authorization","")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = auth.split(" ",1)[1]
    claims = await oidc.validate(token)
    identity = extract_identity(claims, BU_GROUP_MAP)
    return identity

@app.middleware("http")
async def correlation_and_accesslog(request: Request, call_next):
    request_id = request.headers.get("X-Request-Id") or new_request_id()
    start = time.time()
    response: Response | None = None
    try:
        response = await call_next(request)
        return response
    finally:
        duration = int((time.time() - start) * 1000)
        log_event({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code if response else 500,
            "latency_ms": duration
        })

@app.post("/v1/llm/chat")
async def llm_chat(request: Request, identity: Dict[str,Any]=Depends(authenticate)):
    req_id = request.headers.get("X-Request-Id") or new_request_id()
    payload = await request.json()

    ok, reason = inbound_check(payload)
    if not ok:
        return JSONResponse(status_code=400, content={"request_id": req_id, "error":{"code":"GUARDRAIL_INPUT","message":reason}})

    resource = {"type":"llm:model", "id": payload.get("model","unknown")}
    opa_in = {"identity": identity, "resource": resource, "request":{"action":"invoke","path":"/v1/llm/chat","method":"POST"}}
    decision = await evaluate_opa(settings.OPA_URL, opa_in)
    if not decision.get("allow"):
        return JSONResponse(status_code=403, content={"request_id": req_id, "error":{"code":"POLICY_DENIED","message":"OPA denied","detail":decision}})

    okcap, cap_reason, _, _ = await budget.check_caps(identity["bu_id"], identity["app_id"])
    if not okcap:
        return JSONResponse(status_code=429, content={"request_id": req_id, "error":{"code":cap_reason,"message":"Budget exceeded"}})

    headers = {"Content-Type":"application/json", "X-Request-Id": req_id, **build_identity_headers(identity)}
    body = json.dumps(payload).encode()
    url = f"{settings.LITELLM_URL}/chat/completions"
    resp = await proxy_request("POST", url, headers, body)

    usage = {}
    try:
        data = resp.json()
        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        if isinstance(data, dict) and data.get("choices"):
            text = data["choices"][0].get("message",{}).get("content","")
            _, _, redacted = outbound_check(text)
            if redacted != text:
                data["choices"][0]["message"]["content"] = redacted
        content = data
        status_code = resp.status_code
    except Exception:
        content = {"raw": await resp.aread()}
        status_code = resp.status_code

    tokens = int(usage.get("total_tokens") or 0)
    cost = float(usage.get("cost") or 0.0)
    await budget.add_usage(identity["bu_id"], identity["app_id"], tokens, cost)

    log_event({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "request_id": req_id,
        "route": "/v1/llm/chat",
        "bu_id": identity["bu_id"],
        "app_id": identity["app_id"],
        "model_id": resource["id"],
        "tokens_in": usage.get("prompt_tokens"),
        "tokens_out": usage.get("completion_tokens"),
        "total_tokens": tokens,
        "cost_usd": cost,
        "status": status_code
    })

    return JSONResponse(status_code=status_code, content=content)

@app.api_route("/v1/mcp/{server}/{path:path}", methods=["GET","POST","PUT","PATCH","DELETE"])
async def mcp_proxy(server: str, path: str, request: Request, identity: Dict[str,Any]=Depends(authenticate)):
    req_id = request.headers.get("X-Request-Id") or new_request_id()
    import json as _json
    MCP_MAP_LOCAL = _json.loads(settings.MCP_MAP_JSON or "{}")
    base = MCP_MAP_LOCAL.get(server)
    if not base:
        raise HTTPException(status_code=404, detail=f"Unknown MCP server '{server}'")

    verb = path.split("/")[0] if path else request.method.lower()
    opa_in = {"identity": identity, "resource":{"type":"mcp:server","id": f"mcp:{server}"},
              "request":{"verb":verb,"path":f"/v1/mcp/{server}/{path}","method":request.method}}
    decision = await evaluate_opa(settings.OPA_URL, opa_in)
    if not decision.get("allow"):
        return JSONResponse(status_code=403, content={"request_id": req_id, "error":{"code":"POLICY_DENIED","message":"OPA denied","detail":decision}})

    body = await request.body()
    headers = dict(request.headers)
    headers["X-Request-Id"] = req_id
    headers.update(build_identity_headers(identity))

    url = f"{base.rstrip('/')}/{path}"
    resp = await proxy_request(request.method, url, headers, body)
    content = await resp.aread()

    log_event({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "request_id": req_id,
        "route": "/v1/mcp",
        "bu_id": identity["bu_id"],
        "app_id": identity["app_id"],
        "mcp_id": f"mcp:{server}",
        "status": resp.status_code
    })

    return Response(content=content, status_code=resp.status_code, headers={"Content-Type": resp.headers.get("content-type","application/json")})

@app.api_route("/v1/registry/{path:path}", methods=["GET","POST","PUT","PATCH","DELETE"])
async def registry_proxy(path: str, request: Request, identity: Dict[str,Any]=Depends(authenticate)):
    req_id = request.headers.get("X-Request-Id") or new_request_id()
    body = await request.body()
    headers = dict(request.headers)
    headers["X-Request-Id"] = req_id
    headers.update(build_identity_headers(identity))
    url = f"{settings.REGISTRY_URL.rstrip('/')}/{path}"
    resp = await proxy_request(request.method, url, headers, body)
    content = await resp.aread()

    log_event({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "request_id": req_id,
        "route": "/v1/registry",
        "bu_id": identity["bu_id"],
        "app_id": identity["app_id"],
        "status": resp.status_code
    })
    return Response(content=content, status_code=resp.status_code, headers={"Content-Type": resp.headers.get("content-type","application/json")})

@app.api_route("/v1/legacy/{path:path}", methods=["GET","POST","PUT","PATCH","DELETE"])
async def legacy_proxy(path: str, request: Request, identity: Dict[str,Any]=Depends(authenticate)):
    req_id = request.headers.get("X-Request-Id") or new_request_id()
    body = await request.body()
    headers = dict(request.headers)
    headers["X-Request-Id"] = req_id
    headers.update(build_identity_headers(identity))
    url = f"{settings.LEGACY_URL.rstrip('/')}/{path}"
    resp = await proxy_request(request.method, url, headers, body)
    content = await resp.aread()

    log_event({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "request_id": req_id,
        "route": "/v1/legacy",
        "bu_id": identity["bu_id"],
        "app_id": identity["app_id"],
        "status": resp.status_code
    })
    return Response(content=content, status_code=resp.status_code, headers={"Content-Type": resp.headers.get("content-type","application/json")})

@app.get("/healthz")
async def healthz():
    return {"status":"ok"}
