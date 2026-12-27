
from google import genai
from google.genai import types

from app.core.config import settings


class GeminiService:

    def __init__(self):
        self.client = genai.Client(
            api_key=settings.GEMINI_API_KEY
        )

        self.model = settings.GEMINI_MODEL
        self.fallback_model = settings.GEMINI_FALLBACK_MODEL

    def generate_response(self, prompt: str) -> str:

        try:
            return self._generate(
                model=self.model,
                prompt=prompt
            )

        except Exception as primary_error:

            if "503" not in str(primary_error):
                raise RuntimeError(
                    "Gemini API request failed."
                ) from None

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

                # Only try fallback for a 503 from the primary model.
                if index == 0 and "503" in str(error):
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
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
            temperature=0.3,
            max_output_tokens=2048,
        )

        for index, model in enumerate(
            (self.model, self.fallback_model)
        ):
            received_response = False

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

                    yield response

                if not received_response:
                    raise RuntimeError(
                        "Gemini returned an empty response."
                    )

                return

            except Exception as error:

                # Fallback only for a primary-model 503
                # before receiving any response.
                if (
                    index == 0
                    and not received_response
                    and "503" in str(error)
                ):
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
