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
                    f"Gemini API request failed: {primary_error}"
                ) from primary_error

            print(
                f"Primary model {self.model} unavailable. "
                f"Trying fallback model {self.fallback_model}..."
            )

            try:
                return self._generate(
                    model=self.fallback_model,
                    prompt=prompt
                )

            except Exception as fallback_error:
                raise RuntimeError(
                    f"Both Gemini models failed. "
                    f"Primary: {primary_error}. "
                    f"Fallback: {fallback_error}"
                ) from fallback_error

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
                        f"Streaming interrupted: {error}"
                    ) from error

                # Only try fallback for a 503 from the primary model.
                if index == 0 and "503" in str(error):
                    print(
                        f"Primary model {model} unavailable. "
                        f"Trying fallback model {self.fallback_model}..."
                    )
                    continue

                raise RuntimeError(
                    f"Gemini streaming failed: {error}"
                ) from error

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