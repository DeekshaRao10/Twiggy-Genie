
import logging
import time

from google import genai
from google.genai import types

from app.core.config import settings


logger = logging.getLogger(__name__)


class GeminiService:

    def __init__(self):
        self.client = genai.Client(
            api_key=settings.GEMINI_API_KEY
        )

        self.model = settings.GEMINI_MODEL
        self.fallback_model = settings.GEMINI_FALLBACK_MODEL

    @staticmethod
    def _should_fallback(error: Exception) -> bool:
        status_code = getattr(error, "code", None)
        if status_code in {429, 500, 503, 504}:
            return True
        message = str(error).lower()
        return any(
            token in message
            for token in (
                "503",
                "429",
                "resource_exhausted",
                "unavailable",
                "overloaded",
                "500",
                "504",
            )
        )

    def generate_response(self, prompt: str) -> str:

        try:
            return self._generate(
                model=self.model,
                prompt=prompt
            )

        except Exception as primary_error:

            if not self._should_fallback(primary_error):
                raise RuntimeError(
                    "Gemini API request failed."
                ) from None

            logger.warning(
                "gemini_fallback primary_model=%s fallback_model=%s",
                self.model,
                self.fallback_model,
            )

            try:
                return self._generate(
                    model=self.fallback_model,
                    prompt=prompt
                )

            except Exception:
                raise RuntimeError(
                    "Gemini request failed with primary and fallback models."
                ) from None

    def stream_response(self, prompt: str):

        models = [self.model, self.fallback_model]

        for index, model in enumerate(models):
            collected_text = []

            try:
                stream = self.client.models.generate_content_stream(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.7,
                        max_output_tokens=2048
                    )
                )

                for chunk in stream:
                    text = chunk.text

                    if text:
                        collected_text.append(text)
                        yield text

                if not collected_text:
                    raise RuntimeError(
                        f"Gemini model {model} returned an empty response."
                    )

                return

            except Exception as error:

                # Never switch models after partial output.
                if collected_text:
                    raise RuntimeError(
                        "Gemini streaming interrupted."
                    ) from None

                # Only try fallback for transient/rate-limit errors from the primary model.
                if index == 0 and self._should_fallback(error):
                    logger.warning(
                        "gemini_fallback primary_model=%s fallback_model=%s",
                        self.model,
                        self.fallback_model,
                    )
                    continue

                raise RuntimeError(
                    "Gemini streaming failed."
                ) from None

    async def stream_tool_response(
        self,
        contents,
        system_instruction: str,
        tools,
    ):
        for index, model in enumerate(
            (self.model, self.fallback_model)
        ):
            config_kwargs: dict[str, object] = {
                "system_instruction": system_instruction,
                "tools": tools,
                "automatic_function_calling": types.AutomaticFunctionCallingConfig(
                    disable=True
                ),
                "temperature": 0.3,
                "max_output_tokens": 2048,
            }
            if model.startswith("gemini-2.5-flash"):
                config_kwargs["thinking_config"] = types.ThinkingConfig(
                    thinking_budget=0
                )
            config = types.GenerateContentConfig(**config_kwargs)

            received_response = False
            started_at = time.perf_counter()
            first_event_ms = None
            first_token_ms = None
            prompt_tokens = None
            output_tokens = None

            try:
                # IMPORTANT: Await the async stream before iterating.
                stream = await self.client.aio.models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=config,
                )

                async for response in stream:
                    received_response = received_response or bool(
                        response.candidates
                    )

                    usage = getattr(response, "usage_metadata", None)
                    if usage is not None:
                        if getattr(usage, "prompt_token_count", None) is not None:
                            prompt_tokens = usage.prompt_token_count
                        if getattr(usage, "candidates_token_count", None) is not None:
                            output_tokens = usage.candidates_token_count

                    if first_event_ms is None and response.candidates:
                        first_event_ms = (time.perf_counter() - started_at) * 1000

                    if first_token_ms is None and response.candidates:
                        candidate = response.candidates[0]
                        content = getattr(candidate, "content", None)
                        parts = getattr(content, "parts", None) or []
                        if any(
                            getattr(part, "text", None)
                            and not getattr(part, "thought", False)
                            for part in parts
                        ):
                            first_token_ms = (time.perf_counter() - started_at) * 1000

                    yield response

                if not received_response:
                    raise RuntimeError(
                        "Gemini returned an empty response."
                    )

                logger.info(
                    "gemini_timing model=%s total_ms=%.1f first_event_ms=%s first_token_ms=%s prompt_tokens=%s output_tokens=%s status=ok",
                    model,
                    (time.perf_counter() - started_at) * 1000,
                    f"{first_event_ms:.1f}" if first_event_ms is not None else "unavailable",
                    f"{first_token_ms:.1f}" if first_token_ms is not None else "unavailable",
                    prompt_tokens if prompt_tokens is not None else "unavailable",
                    output_tokens if output_tokens is not None else "unavailable",
                )

                return

            except Exception as error:
                logger.info(
                    "gemini_timing model=%s total_ms=%.1f status=error",
                    model,
                    (time.perf_counter() - started_at) * 1000,
                )

                # Fallback only for a primary-model transient/rate-limit error
                # before receiving any response.
                if (
                    index == 0
                    and not received_response
                    and self._should_fallback(error)
                ):
                    logger.warning(
                        "gemini_fallback primary_model=%s fallback_model=%s",
                        self.model,
                        self.fallback_model,
                    )
                    continue

                raise RuntimeError(
                    "Gemini request failed."
                ) from None

    def _generate(self, model: str, prompt: str) -> str:

        response = self.client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.7,
                max_output_tokens=2048
            )
        )

        if not response.text:
            raise RuntimeError(
                f"Gemini model {model} returned an empty response."
            )

        return response.text


gemini_service = GeminiService()
