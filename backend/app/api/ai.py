from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.security import redact_secrets
from app.services.ai_service import AIServiceError, ai_service

router = APIRouter(prefix="/ai", tags=["OpenAI Responses API & Diagnostics"])


class AIRespondRequest(BaseModel):
    prompt: str = Field(
        ...,
        min_length=1,
        max_length=8000,
        description="Input prompt for the OpenAI Responses API",
    )
    instructions: Optional[str] = Field(
        default="You are CodePilot AI, an expert software engineering assistant.",
        description="System instructions passed to client.responses.create",
    )
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_output_tokens: Optional[int] = Field(default=None, ge=16, le=4096)


class AITestRequest(BaseModel):
    prompt: str = Field(
        default="Respond with 'CodePilot AI OpenAI Responses API verified.' in one concise sentence.",
        min_length=1,
        max_length=1000,
    )


@router.get("/test", summary="Verify OpenAI Responses API Connectivity (GET)")
def test_openai_connectivity_get():
    """
    Test endpoint to verify actual OpenAI Responses API connectivity.
    Never exposes API keys in logs or responses.
    """
    return ai_service.verify_connectivity()


@router.post("/test", summary="Verify OpenAI Responses API Connectivity (POST)")
def test_openai_connectivity_post(payload: Optional[AITestRequest] = None):
    """
    Test endpoint to verify actual OpenAI Responses API connectivity with an optional custom prompt.
    Never exposes API keys in logs or responses.
    """
    prompt = (
        payload.prompt
        if payload and payload.prompt
        else "Respond with 'CodePilot AI OpenAI Responses API verified.' in one concise sentence."
    )
    return ai_service.verify_connectivity(prompt=prompt)


@router.post("/respond", summary="Generate Model Response via OpenAI Responses API")
def create_model_response(payload: AIRespondRequest):
    """
    Generate a model response using the official OpenAI Python SDK and Responses API (`client.responses.create`).
    Never exposes API keys in logs or error responses.
    """
    try:
        res = ai_service.generate_response(
            input_data=payload.prompt,
            instructions=payload.instructions,
            temperature=payload.temperature,
            max_output_tokens=payload.max_output_tokens,
        )
        return {
            "status": "completed",
            "api_type": res.api_type,
            "model": res.model,
            "response_id": res.response_id,
            "output_text": res.output_text,
            "usage": res.usage,
            "latency_ms": res.latency_ms,
        }
    except AIServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error_type": exc.error_type,
                "message": redact_secrets(exc.message),
            },
        )
