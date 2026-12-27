import json
import logging
import re
from uuid import UUID

from sqlalchemy import func, select

from app.db.database import SessionLocal
from app.db.models import Memory
from app.services.gemini import gemini_service


logger = logging.getLogger(__name__)


class MemoryService:

    def save_memory(
        self,
        user_id: UUID,
        content: str,
        memory_type: str = "general",
        importance: float = 1.0
    ):

        content = content.strip()

        if not content:
            return None

        db = SessionLocal()

        try:
            # Prevent duplicate memories.
            existing = db.scalar(
                select(Memory).where(
                    Memory.user_id == user_id,
                    func.lower(Memory.content) == content.lower()
                )
            )

            if existing:
                existing.importance = max(
                    existing.importance,
                    importance
                )
                db.commit()
                db.refresh(existing)
                return existing

            memory = Memory(
                user_id=user_id,
                content=content,
                memory_type=memory_type,
                importance=max(0.0, min(10.0, importance))
            )

            db.add(memory)
            db.commit()
            db.refresh(memory)

            return memory

        except Exception:
            db.rollback()
            raise

        finally:
            db.close()

    def get_user_memories(
        self,
        user_id: UUID,
        limit: int = 20
    ):

        db = SessionLocal()

        try:
            statement = (
                select(Memory)
                .where(Memory.user_id == user_id)
                .order_by(
                    Memory.importance.desc(),
                    Memory.created_at.desc()
                )
                .limit(limit)
            )

            memories = db.scalars(statement).all()

            return [
                {
                    "content": memory.content,
                    "memory_type": memory.memory_type,
                    "importance": memory.importance
                }
                for memory in memories
            ]

        finally:
            db.close()

    def extract_and_save_memories(
        self,
        user_id: UUID,
        message: str
    ) -> int:

        normalized = " ".join(message.lower().split())
        memory_hint_patterns = (
            " i ",
            "i'm ",
            " i have ",
            " i prefer ",
            " i like ",
            "my ",
            "we ",
            "allergic",
            "allergy",
            "vegetarian",
            "non-vegetarian",
            "nonvegetarian",
            "vegan",
            "jain",
            "eggetarian",
            "budget",
            "favorite",
            "favourite",
            "delivery address",
        )
        if (
            len(normalized) < 12
            or not any(
                pattern in f" {normalized} "
                for pattern in memory_hint_patterns
            )
        ):
            return 0

        prompt = f"""
You are a memory extraction system for Twiggy Genie.

Analyze the user's message and identify useful information
that may help personalize future conversations.

Only extract clearly stated, useful facts such as:
- Long-term interests
- Learning goals
- Projects
- Work or study preferences
- Personal preferences
- Important ongoing plans

Do NOT extract:
- Passwords, API keys, tokens or other secrets
- Financial account details
- Medical or other sensitive personal information
- Temporary casual statements
- Guesses or assumptions
- Information about other people unless clearly appropriate

Do not invent information.

Return ONLY valid JSON in this format:

[
  {{
    "content": "A concise memory",
    "memory_type": "personal",
    "importance": 8
  }}
]

Allowed memory_type values:
personal, preference, project, learning, work, general

Importance must be between 1 and 10.

If nothing useful should be remembered, return [].

User message:
{message}
"""

        try:
            result = gemini_service.generate_response(prompt)

            # Remove optional Markdown code fences.
            result = result.strip()
            result = re.sub(r"^```(?:json)?\s*", "", result)
            result = re.sub(r"\s*```$", "", result)

            extracted = json.loads(result)

            if not isinstance(extracted, list):
                return 0

            saved_count = 0

            allowed_types = {
                "personal",
                "preference",
                "project",
                "learning",
                "work",
                "general"
            }

            for item in extracted[:5]:

                if not isinstance(item, dict):
                    continue

                content = item.get("content")

                if not isinstance(content, str):
                    continue

                memory_type = item.get(
                    "memory_type",
                    "general"
                )

                if memory_type not in allowed_types:
                    memory_type = "general"

                try:
                    importance = float(
                        item.get("importance", 1)
                    )
                except (TypeError, ValueError):
                    importance = 1.0

                memory = self.save_memory(
                    user_id=user_id,
                    content=content,
                    memory_type=memory_type,
                    importance=importance
                )

                if memory:
                    saved_count += 1

            return saved_count

        except Exception:
            logger.warning("Memory extraction failed.")
            return 0


memory_service = MemoryService()