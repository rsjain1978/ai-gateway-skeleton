import uuid
from typing import Dict, Any
import orjson

def new_request_id() -> str:
    return str(uuid.uuid4())

def json_dumps(obj: Any) -> str:
    return orjson.dumps(obj).decode()

def build_identity_headers(identity: Dict[str, Any]) -> Dict[str, str]:
    return {
        "X-BU-Id": identity.get("bu_id","unknown"),
        "X-App-Id": identity.get("app_id","unknown"),
    }
