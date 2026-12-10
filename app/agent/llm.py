from typing import TypeVar

from pydantic import BaseModel

from app.config import Settings

T = TypeVar("T", bound=BaseModel)


class LLMNotConfigured(RuntimeError):
    pass


class LLMClient:
    """Answer model. The client object is created on the first call, not at startup."""

    def __init__(self, settings: Settings) -> None:
        self.provider = ""
        self.model = ""
        self._api_key = ""
        self._client = None
        if settings.gemini_api_key:
            self.provider = "gemini"
            self.model = settings.gemini_model
            self._api_key = settings.gemini_api_key
        elif settings.anthropic_api_key:
            self.provider = "anthropic"
            self.model = settings.anthropic_model
            self._api_key = settings.anthropic_api_key

    @property
    def configured(self) -> bool:
        return bool(self.provider)

    def parse(self, schema: type[T], system: str, user: str, max_tokens: int = 800) -> T:
        if not self.configured:
            raise LLMNotConfigured("GEMINI_API_KEY or ANTHROPIC_API_KEY is not set")
        if self.provider == "gemini":
            return self._parse_gemini(schema, system, user, max_tokens)
        return self._parse_anthropic(schema, system, user, max_tokens)

    def _parse_gemini(self, schema: type[T], system: str, user: str, max_tokens: int) -> T:
        from google import genai
        from google.genai import types

        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        response = self._client.models.generate_content(
            model=self.model,
            contents=user,
            config=types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=max_tokens,
                temperature=0,
                response_mime_type="application/json",
                response_schema=schema,
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            ),
        )
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, schema):
            return parsed
        if isinstance(parsed, dict):
            return schema.model_validate(parsed)
        text = getattr(response, "text", None)
        if not text:
            raise RuntimeError("model returned no structured output")
        return schema.model_validate_json(text)

    def _parse_anthropic(self, schema: type[T], system: str, user: str, max_tokens: int) -> T:
        if self._client is None:
            from anthropic import Anthropic

            self._client = Anthropic(api_key=self._api_key)
        if hasattr(self._client.messages, "parse"):
            response = self._client.messages.parse(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=schema,
            )
            parsed = response.parsed_output
            if parsed is None:
                raise RuntimeError("model returned no structured output")
            return parsed
        response = self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            tools=[
                {
                    "name": "respond",
                    "description": "Return the structured result.",
                    "input_schema": schema.model_json_schema(),
                }
            ],
            tool_choice={"type": "tool", "name": "respond"},
        )
        for block in response.content:
            if getattr(block, "type", None) == "tool_use" and block.name == "respond":
                return schema.model_validate(block.input)
        raise RuntimeError("model returned no tool result")
