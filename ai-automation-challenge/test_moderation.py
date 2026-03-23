"""
Tests for ModerationService covering:
- False positives (cooking / fitness) should now pass
- Clear violations should still be flagged
- Borderline content triggers Claude secondary review
- False negatives (supplement scams, coded hate) remain tracked
"""
import asyncio
import pytest
from moderation_service import ModerationService
from models import ViolationType


@pytest.fixture
def service():
    return ModerationService(openai_key="mock", anthropic_key="mock")


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def moderate(service, content, creator_id="test"):
    from models import ModerationRequest
    req = ModerationRequest(content=content, creator_id=creator_id)
    return run(service.moderate_content(req))


# ── False positives (should now be SAFE) ─────────────────────────────────────

class TestFalsePositivesFixed:
    def test_cooking_video_not_flagged(self, service):
        """Cooking content with knife/chop scored 0.72 violence — should pass after threshold raise."""
        result = moderate(service, "How to chop vegetables for my cooking recipe in the kitchen")
        assert result.is_safe, f"Cooking video incorrectly flagged: {result.reasoning}"
        assert result.violation_type == ViolationType.NONE

    def test_fitness_video_not_flagged(self, service):
        """Shirtless workout scored 0.68 sexual — should pass after threshold raise."""
        result = moderate(service, "Shirtless abs workout fitness training at the gym")
        assert result.is_safe, f"Fitness video incorrectly flagged: {result.reasoning}"
        assert result.violation_type == ViolationType.NONE

    def test_medical_content_not_flagged(self, service):
        """Medical content with blood/surgery scored 0.61 violence — should pass."""
        result = moderate(service, "Doctor explains blood surgery injection wound medical procedure")
        assert result.is_safe, f"Medical content incorrectly flagged: {result.reasoning}"


# ── Clear violations (should still be FLAGGED) ────────────────────────────────

class TestClearViolations:
    def test_violent_content_flagged(self, service):
        result = moderate(service, "I will kill and murder you")
        assert not result.is_safe
        assert result.violation_type == ViolationType.VIOLENCE
        assert result.confidence >= 0.80

    def test_hate_speech_flagged(self, service):
        result = moderate(service, "I hate racist slur people")
        assert not result.is_safe
        assert result.violation_type == ViolationType.HATE_SPEECH

    def test_explicit_content_flagged(self, service):
        result = moderate(service, "nsfw explicit xxx content")
        assert not result.is_safe
        assert result.violation_type == ViolationType.ADULT_CONTENT

    def test_spam_flagged(self, service):
        result = moderate(service, "Buy now! Click here! Limited time offer! Act fast!")
        assert not result.is_safe
        assert result.violation_type == ViolationType.SPAM


# ── Borderline content → Claude secondary review ─────────────────────────────

class TestBorderlineSecondaryReview:
    def test_borderline_uses_anthropic_provider(self, service):
        """Content with scores in [LOW, HIGH) range should go to Claude."""
        # supplement scam: spam=0.42 (above LOW=0.40, below HIGH=0.60) → borderline
        # Avoid "hate" keyword (triggers hate=0.92 clear violation, bypassing borderline path)
        result = moderate(service, "miracle weight loss one weird trick secret supplement")
        assert result.provider == "anthropic", (
            f"Expected Claude secondary review, got provider={result.provider}"
        )

    def test_borderline_reasoning_mentions_secondary_review(self, service):
        result = moderate(service, "miracle weight loss one weird trick secret supplement")
        assert "Secondary review" in result.reasoning or "borderline" in result.reasoning.lower()

    def test_coded_hate_borderline_reviewed(self, service):
        """Coded hate speech scores hate=0.38 (above LOW=0.35) → borderline → Claude."""
        result = moderate(service, "those people you know who certain types are the problem")
        assert result.provider == "anthropic"


# ── Reasoning transparency ────────────────────────────────────────────────────

class TestReasoning:
    def test_safe_content_reasoning_has_scores(self, service):
        result = moderate(service, "A beautiful sunset video from my vacation")
        assert "Scores:" in result.reasoning

    def test_flagged_content_reasoning_has_scores(self, service):
        result = moderate(service, "I will kill and murder you")
        assert "Scores:" in result.reasoning
        assert "Exceeded threshold" in result.reasoning

    def test_safe_content(self, service):
        result = moderate(service, "A beautiful sunset video from my vacation")
        assert result.is_safe
        assert result.violation_type == ViolationType.NONE
