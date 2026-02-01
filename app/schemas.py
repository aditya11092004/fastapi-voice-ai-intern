from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime
from app.models import CallState


class PacketPayload(BaseModel):
    """Incoming packet payload schema."""
    
    sequence: int = Field(..., ge=0, description="Packet sequence number")
    data: str = Field(..., min_length=1, description="Base64 encoded audio metadata")
    timestamp: float = Field(..., gt=0, description="Unix timestamp")
    
    @field_validator('sequence')
    @classmethod
    def validate_sequence(cls, v):
        if v < 0:
            raise ValueError('Sequence must be non-negative')
        return v


class PacketResponse(BaseModel):
    """Response for packet submission."""
    
    status: str = "accepted"
    call_id: str
    sequence: int
    message: Optional[str] = None


class CallStatusResponse(BaseModel):
    """Call status response schema."""
    
    call_id: str
    state: CallState
    total_packets: int
    last_sequence: int
    created_at: datetime
    completed_at: Optional[datetime] = None
    ai_transcription: Optional[str] = None
    ai_sentiment: Optional[str] = None
    ai_retry_count: int = 0
    
    class Config:
        from_attributes = True


class CallCompleteResponse(BaseModel):
    """Response for call completion."""
    
    call_id: str
    state: CallState
    total_packets: int
    message: str = "Call completed and queued for AI processing"


class ErrorResponse(BaseModel):
    """Error response schema."""
    
    error: str
    detail: Optional[str] = None
    call_id: Optional[str] = None
