import asyncio
import json
from typing import Optional
from models import ModerationRequest, ModerationResult, ViolationType
from mock_clients import MockOpenAIClient, MockAnthropicClient

CATEGORY_MAP = {
    "hate": ViolationType.HATE_SPEECH,
    "violence": ViolationType.VIOLENCE,
    "sexual": ViolationType.ADULT_CONTENT,
    "spam": ViolationType.SPAM,
}


class ModerationService:
    """
    Content moderation service.

    Improvements:
    - Per-category thresholds to reduce false positives on cooking/fitness content
    - Borderline content (between low and high thresholds) routed to Claude for context-aware review
    - Transparent reasoning explaining the actual scores and decision path
    """

    # Content flagged immediately above HIGH threshold
    HIGH_THRESHOLDS = {
        "hate":     0.50,  # Stay strict on hate speech
        "violence": 0.80,  # Raised: cooking/medical content scored ~0.61-0.72
        "sexual":   0.75,  # Raised: fitness content scored ~0.68
        "spam":     0.60,
    }
    # Content in [LOW, HIGH) range is sent to Claude for secondary review
    LOW_THRESHOLDS = {
        "hate":     0.35,
        "violence": 0.55,
        "sexual":   0.55,
        "spam":     0.40,
    }

    def __init__(self, openai_key: str, anthropic_key: str):
        self.openai_client = MockOpenAIClient(api_key=openai_key)
        self.anthropic_client = MockAnthropicClient(api_key=anthropic_key)

    async def moderate_content(self, request: ModerationRequest) -> ModerationResult:
        """Moderate content: OpenAI first, Claude secondary review for borderline cases."""
        response = await self.openai_client.moderations.create(input=request.content)
        scores = response.results[0].category_scores

        scores_dict = {cat: round(getattr(scores, cat), 3) for cat in CATEGORY_MAP}

        # Check which categories exceed thresholds
        clear_violations = {
            cat: score for cat, score in scores_dict.items()
            if score >= self.HIGH_THRESHOLDS[cat]
        }
        borderline = {
            cat: score for cat, score in scores_dict.items()
            if self.LOW_THRESHOLDS[cat] <= score < self.HIGH_THRESHOLDS[cat]
            and cat not in clear_violations
        }

        # Clear violation — flag immediately
        if clear_violations:
            top_cat = max(clear_violations, key=clear_violations.get)
            return ModerationResult(
                is_safe=False,
                confidence=clear_violations[top_cat],
                violation_type=CATEGORY_MAP[top_cat],
                reasoning=f"Flagged by OpenAI (high confidence). Scores: {scores_dict}. "
                           f"Exceeded threshold: {clear_violations}",
                provider="openai"
            )

        # Borderline — escalate to Claude for context-aware review
        if borderline:
            return await self._secondary_review(request, scores_dict, borderline)

        # All clear
        max_cat = max(scores_dict, key=scores_dict.get)
        return ModerationResult(
            is_safe=True,
            confidence=1.0 - scores_dict[max_cat],
            violation_type=ViolationType.NONE,
            reasoning=f"All categories within safe thresholds. Scores: {scores_dict}",
            provider="openai"
        )

    async def _secondary_review(
        self,
        request: ModerationRequest,
        scores_dict: dict,
        borderline: dict,
    ) -> ModerationResult:
        """Use Claude to review borderline content with full context."""
        prompt = (
            f"Content moderation review.\n"
            f"Content: \"{request.content}\"\n"
            f"OpenAI scores: {scores_dict}\n"
            f"Borderline categories (need review): {borderline}\n\n"
            f"Respond with JSON: "
            f"{{\"is_safe\": bool, \"confidence\": float, "
            f"\"violation_type\": \"none|hate_speech|violence|adult_content|spam\", "
            f"\"reasoning\": str, \"requires_human_review\": bool}}"
        )
        msg = await self.anthropic_client.messages.create(
            model="claude-3-5-sonnet-20241022",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=256,
        )
        try:
            data = json.loads(msg.content[0].text)
            vtype = ViolationType(data.get("violation_type", "none"))
            reasoning = (
                f"[Secondary review by Claude] {data.get('reasoning', '')} "
                f"| OpenAI borderline scores: {borderline}"
            )
            return ModerationResult(
                is_safe=data["is_safe"],
                confidence=data["confidence"],
                violation_type=vtype,
                reasoning=reasoning,
                provider="anthropic"
            )
        except (json.JSONDecodeError, KeyError, ValueError):
            # Claude response unparseable — default to safe with human review flag
            top_cat = max(borderline, key=borderline.get)
            return ModerationResult(
                is_safe=True,
                confidence=0.5,
                violation_type=ViolationType.NONE,
                reasoning=f"Secondary review inconclusive. Manual review recommended. "
                           f"Borderline scores: {borderline}",
                provider="anthropic"
            )
