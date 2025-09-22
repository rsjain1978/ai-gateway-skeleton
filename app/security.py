from typing import Dict, Any
import jwt
from jwt import PyJWKClient
from fastapi import HTTPException, status

class OIDCValidator:
    def __init__(self, issuer: str, audience: str, jwks_url: str):
        self.issuer = issuer
        self.audience = audience
        self._jwk_client = PyJWKClient(jwks_url)

    async def validate(self, token: str) -> Dict[str, Any]:
        try:
            signing_key = self._jwk_client.get_signing_key_from_jwt(token).key
            data = jwt.decode(
                token,
                signing_key,
                audience=self.audience,
                issuer=self.issuer,
                algorithms=["RS256"],
                options={"verify_exp": True},
            )
            return data
        except Exception as e:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {e}")

def extract_identity(claims: Dict[str, Any], bu_group_map: Dict[str, str]) -> Dict[str, Any]:
    groups = claims.get("groups", [])
    bu_id = "unknown"
    for g in groups:
        if g in bu_group_map:
            bu_id = bu_group_map[g]
            break

    app_id = claims.get("azp") or claims.get("appid") or claims.get("client_id") or "unknown"
    scopes = claims.get("scp", "").split() if isinstance(claims.get("scp"), str) else claims.get("scp", [])
    roles = claims.get("roles", [])

    return {
        "user": claims.get("preferred_username") or claims.get("upn") or claims.get("sub"),
        "app_id": app_id,
        "bu_id": bu_id,
        "scopes": scopes,
        "roles": roles,
    }
