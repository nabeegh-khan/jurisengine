"""OpenRouter chat completions for the model-phrased generator (DESIGN 5.23): the pinned
models, the request body and the HTTP transport. The key is passed in by the caller; it is
put in the Authorization header only and never in an error message."""
import http.client
import json
import math
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass

URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT_S = 20
MAX_OUTPUT_TOKENS = 400


@dataclass(frozen=True)
class ModelPin:
    model: str
    provider: str  # OpenRouter provider slug, the only one the request may use
    usd_per_prompt_token: float
    usd_per_output_token: float


# Listed prices read from openrouter.ai/api/v1/models/<id>/endpoints on 14 Nov 2026 (DECISIONS);
# both endpoints list `temperature` among their supported parameters.
PINS = {
    "haiku": ModelPin("anthropic/claude-haiku-4.5", "anthropic", 1e-6, 5e-6),
    "flash-lite": ModelPin("google/gemini-3.1-flash-lite", "google-ai-studio", 2.5e-7, 1.5e-6),
}


class ApiError(RuntimeError):
    """Any failed call: HTTP status, network error or unreadable body."""


class ApiTimeout(ApiError):
    pass


def request_body(pin: ModelPin, system: str, user: str) -> dict:
    return {
        "model": pin.model,
        "provider": {"order": [pin.provider], "allow_fallbacks": False, "require_parameters": True},
        "temperature": 0,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }


def headers(key: str) -> dict:
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def http_transport(payload: dict, request_headers: dict, timeout: float, url: str = URL) -> dict:
    """POST the payload; the parsed JSON reply, or ApiError/ApiTimeout naming only the failure."""
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=request_headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (socket.timeout, TimeoutError) as error:
        raise ApiTimeout("timed out") from error
    except urllib.error.HTTPError as error:
        raise ApiError(f"HTTP {error.code}") from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, (socket.timeout, TimeoutError)):
            raise ApiTimeout("timed out") from None
        raise ApiError("network error") from None
    except (ValueError, UnicodeDecodeError):
        raise ApiError("unreadable reply") from None
    except (OSError, http.client.HTTPException):  # reset, disconnect, incomplete read, TLS
        raise ApiError("connection error") from None


def reply_text(body: dict) -> str:
    """The first choice's message content; ApiError when the reply has none."""
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ApiError("reply without choices") from None
    if not isinstance(content, str):
        raise ApiError("reply without text")
    return content


def reply_cost(body: dict) -> float | None:
    """The charged cost from OpenRouter usage accounting (`usage.cost`), when present."""
    usage = body.get("usage") if isinstance(body, dict) else None
    cost = usage.get("cost") if isinstance(usage, dict) else None
    if not isinstance(cost, (int, float)) or isinstance(cost, bool):
        return None
    try:
        value = float(cost)
    except OverflowError:  # an int too large for a float
        return None
    return value if math.isfinite(value) and value >= 0 else None
