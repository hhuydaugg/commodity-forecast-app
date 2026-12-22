"""Gọi mô hình ngôn ngữ của Google, OpenAI hoặc Qwen, có hoặc không kèm khuôn dữ liệu trả về."""

import json
from typing import Optional, TypeVar

from pydantic import BaseModel, ValidationError

from config import LLM_PROVIDERS, QWEN_BASE_URL
from core.settings import api_key, current_provider

T = TypeVar("T", bound=BaseModel)
TIMEOUT_S = 180


class LLMError(Exception):
    """Lỗi gọi mô hình, kèm câu giải thích đọc được cho người dùng."""


def generate(prompt: str, schema: Optional[type[T]] = None) -> T | str:
    """Trả về văn bản, hoặc đối tượng `schema` đã kiểm tra nếu có truyền khuôn."""
    provider = current_provider()
    if provider is None:
        raise LLMError("Chưa có khoá mô hình ngôn ngữ. Thêm khoá trong Cài đặt.")
    info = LLM_PROVIDERS[provider]
    call = {"gemini": _gemini, "openai": _openai, "qwen": _qwen}[provider]
    try:
        text = call(api_key(info["key"]), info["model"], prompt, schema)
    except Exception as e:  # mỗi SDK có một cây lỗi riêng
        raise LLMError(f"{info['label']} ({info['model']}) báo lỗi: {_short(e)}") from e
    if not text:
        raise LLMError(f"{info['label']} không trả về nội dung. Thử lại hoặc đổi nhà cung cấp.")
    if schema is None:
        return text
    try:
        return schema.model_validate_json(text)
    except ValidationError as e:
        raise LLMError(f"{info['label']} trả về dữ liệu sai khuôn. Thử lại hoặc đổi nhà cung cấp.") from e


def _gemini(key: str, model: str, prompt: str, schema) -> str:
    from google import genai
    from google.genai import types

    config = None
    if schema:
        config = types.GenerateContentConfig(
            response_mime_type="application/json", response_json_schema=schema.model_json_schema(),
        )
    client = genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=TIMEOUT_S * 1000, retry_options=types.HttpRetryOptions(attempts=3),
    ))
    return client.models.generate_content(model=model, contents=prompt, config=config).text


def _openai(key: str, model: str, prompt: str, schema) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=key, timeout=TIMEOUT_S)
    if schema:
        return client.responses.parse(model=model, input=prompt, text_format=schema).output_text
    return client.responses.create(model=model, input=prompt).output_text


def _qwen(key: str, model: str, prompt: str, schema) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=key, base_url=QWEN_BASE_URL, timeout=TIMEOUT_S)
    extra = {}
    if schema:
        prompt += f"\n\nChỉ trả về một đối tượng JSON theo đúng JSON Schema này:\n{json.dumps(schema.model_json_schema(), ensure_ascii=False)}"
        extra = {"response_format": {"type": "json_object"}}
    reply = client.chat.completions.create(model=model, messages=[{"role": "user", "content": prompt}], **extra)
    return reply.choices[0].message.content


def _short(e: Exception) -> str:
    return str(e).splitlines()[0][:200] if str(e) else type(e).__name__
