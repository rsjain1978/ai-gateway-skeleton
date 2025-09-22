# AI Gateway (FastAPI) – Production Skeleton

This is a production-grade **AI Gateway** skeleton that implements the key platform features we discussed:

- Azure AD (Entra ID) **JWT auth** (+ group/role/scope extraction)
- **OPA** fine-grained policy checks (model/MCP/verb/environment)
- **OpenTelemetry** traces/metrics + W3C trace propagation
- **Request correlation** (`X-Request-Id`)
- **Guardrails** (PII/regex; optional external moderation hook)
- **Budgets & quotas** (Redis-backed token/cost caps)
- **Reverse-proxy routing** to:
  - LiteLLM (`/v1/llm/*`)
  - MCP servers (`/v1/mcp/{server}/*`)
  - Registry (`/v1/registry/*`)
  - Legacy APIs (`/v1/legacy/*`)
- **Structured JSON logging** (stdout → CloudWatch/Firehose → S3)

> This repo is a starting point. It includes safe defaults, clear separation of concerns, and realistic production patterns. Plug in your endpoints and deploy to ECS/EKS.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Start locally
export GATEWAY__LITELLM_URL=http://localhost:4000
export GATEWAY__OPA_URL=http://localhost:8181/v1/data/ai/authz
export GATEWAY__REGISTRY_URL=http://localhost:5001
export GATEWAY__LEGACY_URL=http://localhost:6001
export GATEWAY__JWT_ISSUER=https://login.microsoftonline.com/<tenant-id>/v2.0
export GATEWAY__JWT_AUDIENCE=api://ai-gateway
export GATEWAY__OIDC_JWKS_URL=https://login.microsoftonline.com/<tenant-id>/discovery/v2.0/keys
uvicorn app.main:app --host 0.0.0.0 --port 8080 --proxy-headers --forwarded-allow-ips='*'
```

## Configuration (env vars)

See `app/config.py` for all variables. Key ones:

- `GATEWAY__JWT_ISSUER`, `GATEWAY__JWT_AUDIENCE`, `GATEWAY__OIDC_JWKS_URL`
- `GATEWAY__OPA_URL`
- `GATEWAY__LITELLM_URL`, `GATEWAY__REGISTRY_URL`, `GATEWAY__LEGACY_URL`
- `GATEWAY__MCP_MAP_JSON` – map MCP server ids to base URLs, e.g. `{"snowflake-ro":"http://mcp-snowflake:7001"}`
- `GATEWAY__BU_GROUP_MAP_JSON` – map AAD group IDs to BU IDs
- `GATEWAY__OTEL_EXPORTER_OTLP_ENDPOINT` – `http://otel-collector:4318/v1/traces`
- `GATEWAY__REDIS_URL` – `redis://redis:6379/0`

## Budgets & quotas

The gateway reads `usage` from LiteLLM responses (`prompt_tokens`, `completion_tokens`, `total_tokens`, `cost`) and enforces **per BU/App daily caps** via Redis keys. See `app/budgets.py`.

## Guardrails

Inbound & outbound hooks live in `app/guardrails.py`. Start with regex/PII checks, optionally add a moderation API.

## OPA Policies

The gateway sends an input envelope `{identity, resource, request}` to OPA at `GATEWAY__OPA_URL`. See `app/opa.py`.

## Deployment

- Containerize with the provided `Dockerfile`.
- Run behind AWS API Gateway (VPC Link) to ECS/EKS.
- Logs go to stdout (JSON). Use Firehose → S3 for archive. OTel sends traces/metrics to your collector.
