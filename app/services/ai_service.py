import asyncio
import random
from typing import Dict, Optional
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class AIServiceError(Exception):
    """Custom exception for AI service failures."""
    pass


class MockAIService:
    """
    Mock AI service that simulates transcription and sentiment analysis.
    
    Features:
    - 25% failure rate (503 Service Unavailable)
    - Variable latency between 1-3 seconds
    - Realistic transcription and sentiment responses
    """
    
    def __init__(self):
        self.failure_rate = settings.AI_SERVICE_FAILURE_RATE
        self.min_latency = settings.AI_SERVICE_MIN_LATENCY
        self.max_latency = settings.AI_SERVICE_MAX_LATENCY
        self.call_count = 0
        self.failure_count = 0
    
    async def transcribe_and_analyze(self, call_id: str, audio_data: str) -> Dict[str, str]:
        """
        Simulate AI transcription and sentiment analysis.
        
        Args:
            call_id: Unique call identifier
            audio_data: Audio metadata (not actually processed in mock)
        
        Returns:
            Dictionary with transcription and sentiment
        
        Raises:
            AIServiceError: When service is unavailable (25% of the time)
        """
        self.call_count += 1
        
        # Simulate variable latency
        latency = random.uniform(self.min_latency, self.max_latency)
        await asyncio.sleep(latency)
        
        # Simulate failure rate
        if random.random() < self.failure_rate:
            self.failure_count += 1
            logger.warning(
                f"AI Service unavailable for call {call_id} "
                f"(failure {self.failure_count}/{self.call_count})"
            )
            raise AIServiceError("503 Service Unavailable")
        
        # Generate mock transcription and sentiment
        transcription = self._generate_mock_transcription(call_id)
        sentiment = self._generate_mock_sentiment()
        
        logger.info(
            f"AI processing completed for call {call_id} "
            f"(latency: {latency:.2f}s, sentiment: {sentiment})"
        )
        
        return {
            "transcription": transcription,
            "sentiment": sentiment
        }
    
    def _generate_mock_transcription(self, call_id: str) -> str:
        """Generate realistic mock transcription."""
        templates = [
            f"Hello, I'm calling about my recent order. Can you help me track it?",
            f"I need to speak with customer support regarding my account.",
            f"Thank you for calling. I have a question about your services.",
            f"Hi, I'd like to schedule an appointment for next week.",
            f"I'm interested in learning more about your product offerings.",
        ]
        return random.choice(templates)
    
    def _generate_mock_sentiment(self) -> str:
        """Generate mock sentiment analysis."""
        sentiments = ["positive", "neutral", "negative"]
        weights = [0.6, 0.3, 0.1]  # 60% positive, 30% neutral, 10% negative
        return random.choices(sentiments, weights=weights)[0]
    
    def get_stats(self) -> Dict[str, float]:
        """Get service statistics."""
        success_rate = (self.call_count - self.failure_count) / self.call_count if self.call_count > 0 else 0
        return {
            "total_calls": self.call_count,
            "failures": self.failure_count,
            "success_rate": success_rate
        }


# Singleton instance
ai_service = MockAIService()
