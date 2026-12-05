import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

import openai
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    OpenAIError,
    RateLimitError,
)

from app.core.config import settings
from app.core.logging import logger
from app.core.security import redact_secrets


class AIServiceError(Exception):
    """Structured exception for OpenAI SDK failures with guaranteed secret redaction."""

    def __init__(
        self,
        message: str,
        error_type: str = "openai_error",
        status_code: int = 502,
    ):
        safe_msg = redact_secrets(message)
        super().__init__(safe_msg)
        self.message = safe_msg
        self.error_type = error_type
        self.status_code = status_code


@dataclass
class AIResponsePayload:
    output_text: str
    response_id: str
    model: str
    latency_ms: float
    api_type: str = "responses"
    usage: Dict[str, Any] = field(default_factory=dict)


class AIService:
    """
    Reusable AI Service powered by the official OpenAI Python SDK and the OpenAI Responses API.
    All model selection, timeout, and token limits are centralized in `app.core.config.settings`.
    Never logs or exposes API keys.
    """

    def _get_client(self, timeout: Optional[float] = None) -> OpenAI:
        settings.reload_env()
        if not settings.has_openai_key:
            raise AIServiceError(
                "OPENAI_API_KEY is not configured in backend/.env. Set a valid OpenAI API key in backend/.env.",
                error_type="configuration_missing",
                status_code=503,
            )
        effective_timeout = timeout or settings.OPENAI_TIMEOUT_SECONDS
        return OpenAI(
            api_key=settings.OPENAI_API_KEY.strip(),
            timeout=effective_timeout,
            max_retries=1,
        )

    def generate_response(
        self,
        input_data: Union[str, List[Dict[str, Any]]],
        instructions: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
        max_output_tokens: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> AIResponsePayload:
        """
        Execute a model interaction using the official OpenAI Responses API (`client.responses.create`).
        """
        settings.reload_env()
        target_model = model or settings.OPENAI_MODEL
        target_max_tokens = max_output_tokens or settings.OPENAI_MAX_OUTPUT_TOKENS
        effective_timeout = timeout or settings.OPENAI_TIMEOUT_SECONDS

        client = self._get_client(timeout=effective_timeout)
        t0 = time.perf_counter()

        try:
            kwargs: Dict[str, Any] = {
                "model": target_model,
                "input": input_data,
                "max_output_tokens": target_max_tokens,
                "temperature": temperature,
            }
            if instructions:
                kwargs["instructions"] = instructions

            response = client.responses.create(**kwargs)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            output_text = getattr(response, "output_text", None) or ""
            if not output_text and hasattr(response, "output"):
                # Fallback extraction if output_text property is empty
                parts: List[str] = []
                for item in getattr(response, "output", []) or []:
                    for content_item in getattr(item, "content", []) or []:
                        txt = getattr(content_item, "text", None)
                        if txt:
                            parts.append(txt)
                output_text = "\n".join(parts)

            usage_dict: Dict[str, Any] = {}
            usage_obj = getattr(response, "usage", None)
            if usage_obj:
                usage_dict = {
                    "input_tokens": getattr(usage_obj, "input_tokens", 0),
                    "output_tokens": getattr(usage_obj, "output_tokens", 0),
                    "total_tokens": getattr(usage_obj, "total_tokens", 0),
                }

            resp_id = getattr(response, "id", "resp_unknown")
            resp_model = getattr(response, "model", target_model)

            logger.info(
                f"OpenAI Responses API call succeeded (model={resp_model}, id={resp_id}, latency={latency_ms}ms)"
            )

            return AIResponsePayload(
                output_text=output_text.strip(),
                response_id=resp_id,
                model=resp_model,
                latency_ms=latency_ms,
                api_type="responses",
                usage=usage_dict,
            )

        except APITimeoutError as exc:
            safe_err = redact_secrets(str(exc))
            logger.error(f"OpenAI Responses API timed out after {effective_timeout}s: {safe_err}")
            raise AIServiceError(
                f"OpenAI API request timed out after {effective_timeout}s.",
                error_type="timeout_error",
                status_code=504,
            )
        except AuthenticationError as exc:
            safe_err = redact_secrets(str(exc))
            logger.error(f"OpenAI authentication failed (invalid API key in backend/.env): {safe_err}")
            raise AIServiceError(
                "OpenAI authentication failed. Verify that OPENAI_API_KEY in backend/.env is valid and active.",
                error_type="authentication_error",
                status_code=401,
            )
        except RateLimitError as exc:
            safe_err = redact_secrets(str(exc))
            logger.warning(f"OpenAI rate limit or quota exceeded: {safe_err}")
            raise AIServiceError(
                "OpenAI rate limit or account quota exceeded.",
                error_type="rate_limit_error",
                status_code=429,
            )
        except APIConnectionError as exc:
            safe_err = redact_secrets(str(exc))
            logger.error(f"OpenAI network connection error: {safe_err}")
            raise AIServiceError(
                "Unable to reach OpenAI API servers. Check network connectivity.",
                error_type="connection_error",
                status_code=503,
            )
        except APIStatusError as exc:
            safe_err = redact_secrets(str(exc))
            logger.error(f"OpenAI API status error (HTTP {exc.status_code}): {safe_err}")
            raise AIServiceError(
                f"OpenAI API returned HTTP {exc.status_code}: {safe_err[:240]}",
                error_type="api_status_error",
                status_code=exc.status_code if 400 <= exc.status_code < 600 else 502,
            )
        except OpenAIError as exc:
            safe_err = redact_secrets(str(exc))
            logger.error(f"OpenAI SDK error: {safe_err}")
            raise AIServiceError(
                f"OpenAI SDK error: {safe_err[:240]}",
                error_type="openai_sdk_error",
                status_code=502,
            )
        except Exception as exc:
            safe_err = redact_secrets(str(exc))
            logger.error(f"Unexpected error during OpenAI Responses API call: {safe_err}")
            raise AIServiceError(
                f"Unexpected AI service error: {safe_err[:240]}",
                error_type="unexpected_error",
                status_code=500,
            )

    def create_embeddings(
        self,
        texts: List[str],
        dimensions: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> List[List[float]]:
        """Generate vector embeddings using the centralized OPENAI_EMBEDDING_MODEL setting."""
        if not texts:
            return []
        client = self._get_client(timeout=timeout)
        kwargs: Dict[str, Any] = {
            "model": settings.OPENAI_EMBEDDING_MODEL,
            "input": [t[:6000] for t in texts],
        }
        if dimensions:
            kwargs["dimensions"] = dimensions
        resp = client.embeddings.create(**kwargs)
        return [item.embedding for item in resp.data]

    def verify_connectivity(
        self,
        prompt: str = "Respond with 'CodePilot AI OpenAI Responses API verified.' in one concise sentence.",
    ) -> Dict[str, Any]:
        """
        Execute an actual OpenAI Responses API request to verify live connectivity and configuration.
        Never exposes API keys in the response or logs.
        """
        settings.reload_env()
        t0 = time.perf_counter()
        try:
            result = self.generate_response(
                input_data=prompt,
                instructions="You are the CodePilot AI diagnostic verification probe. Reply concisely.",
                max_output_tokens=64,
                temperature=0.0,
            )
            return {
                "connected": True,
                "status": "verified",
                "sdk": "openai",
                "sdk_version": openai.__version__,
                "api_type": result.api_type,
                "configured_model": settings.OPENAI_MODEL,
                "responded_model": result.model,
                "response_id": result.response_id,
                "output_text": result.output_text,
                "usage": result.usage,
                "latency_ms": result.latency_ms,
                "api_key_configured": True,
            }
        except AIServiceError as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "connected": False,
                "status": "error",
                "sdk": "openai",
                "sdk_version": openai.__version__,
                "api_type": "responses",
                "configured_model": settings.OPENAI_MODEL,
                "api_key_configured": settings.has_openai_key,
                "error_type": exc.error_type,
                "http_status": exc.status_code,
                "error_message": redact_secrets(exc.message),
                "latency_ms": elapsed_ms,
            }


ai_service = AIService()
