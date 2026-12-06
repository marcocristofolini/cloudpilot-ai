"""Model providers. LocalProvider is deterministic and needs no network; BedrockProvider is optional."""

import json
import re
from dataclasses import dataclass
from typing import Any

# Network limits of the Bedrock client. The gateway's timeout must stay above their sum (see ai_gateway).
BEDROCK_CONNECT_TIMEOUT_S = 5
BEDROCK_READ_TIMEOUT_S = 20


@dataclass
class LLMRequest:
    task: str  # "interpret" | "explain"
    model: str
    system: str  # trusted instructions
    user_content: str  # untrusted content, already redacted
    max_tokens: int


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    estimated: bool  # True when counts are estimated rather than provider-reported


class TransientProviderError(Exception):
    """Retryable failure (throttling, timeout, 5xx)."""


class ProviderUnavailable(Exception):
    """Provider cannot serve this model at all (not configured, SDK missing)."""


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


_NUM = r"(\d+)"


def parse_intent(text: str) -> dict[str, Any]:
    """Rule-based interpretation for the offline demo provider (pt-BR and English)."""
    t = text.lower()
    params: dict[str, Any] = {}
    if re.search(r"\b(sqs|fila|queue)\b", t):
        module = "aws-sqs-queue"
        if m := re.search(rf"reten\w*\s*(?:de|of)?\s*{_NUM}\s*(?:dias|days|d)\b|{_NUM}\s*(?:dias|days)\s*(?:de\s*)?reten", t):
            params["message_retention_days"] = int(m.group(1) or m.group(2))
        if m := re.search(rf"{_NUM}\s*(?:mensagens|messages)", t):
            params["alarm_backlog_threshold"] = int(m.group(1))
        if m := re.search(rf"(?:visibility|visibilidade)\D{{0,20}}{_NUM}\s*(?:s\b|seg|sec)", t):
            params["visibility_timeout_seconds"] = int(m.group(1))
        if m := re.search(rf"{_NUM}\s*(?:tentativas|retries|attempts|receives)", t):
            params["max_receive_count"] = int(m.group(1))
    elif re.search(r"\b(s3|bucket)\b", t):
        module = "aws-s3-bucket"
        if re.search(r"sem versionamento|without versioning|no versioning", t):
            params["versioning"] = False
        if "kms" in t:
            params["encryption"] = "aws:kms"
        if m := re.search(rf"(?:expir|exclu|delet|remov)\w*\D{{0,40}}{_NUM}\s*(?:dias|days)", t):
            params["lifecycle_expiration_days"] = int(m.group(1))
    else:
        return {"module_id": None, "params": {}}
    return {"module_id": module, "params": params}


class LocalProvider:
    name = "local"

    def complete(self, req: LLMRequest) -> LLMResponse:
        from app.reviewer import template_explanation

        if req.task == "interpret":
            inner = re.search(r"<untrusted_request>\n?(.*?)\n?</untrusted_request>", req.user_content, re.S)
            out = json.dumps(parse_intent(inner.group(1) if inner else req.user_content))
        elif req.task == "explain":
            out = template_explanation(json.loads(req.user_content))
        else:
            raise ProviderUnavailable(f"unknown task {req.task}")
        return LLMResponse(out, estimate_tokens(req.system + req.user_content), estimate_tokens(out), True)


class BedrockProvider:
    """Amazon Bedrock Converse API. Credentials come from the default AWS chain (IAM role)."""

    name = "bedrock"

    def __init__(self, region: str, client: Any = None) -> None:
        self.region, self._client = region, client

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import boto3
                from botocore.config import Config
            except ImportError as e:
                raise ProviderUnavailable("boto3 is not installed (install the 'bedrock' extra)") from e
            self._client = boto3.client(
                "bedrock-runtime", region_name=self.region,
                config=Config(read_timeout=BEDROCK_READ_TIMEOUT_S, connect_timeout=BEDROCK_CONNECT_TIMEOUT_S,
                              retries={"max_attempts": 1}))
        return self._client

    def complete(self, req: LLMRequest) -> LLMResponse:
        client = self._get_client()
        try:
            resp = client.converse(
                modelId=req.model,
                system=[{"text": req.system}],
                messages=[{"role": "user", "content": [{"text": req.user_content}]}],
                inferenceConfig={"maxTokens": req.max_tokens, "temperature": 0},
            )
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "response", {}).get("Error", {}).get("Code", "")
            if code in {"ThrottlingException", "ServiceUnavailableException", "ModelTimeoutException",
                        "InternalServerException"}:
                raise TransientProviderError(code) from e
            raise ProviderUnavailable(f"bedrock call failed: {code or type(e).__name__}") from e
        text = resp["output"]["message"]["content"][0]["text"]
        usage = resp["usage"]
        return LLMResponse(text, usage["inputTokens"], usage["outputTokens"], False)
