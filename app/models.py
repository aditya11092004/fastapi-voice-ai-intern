from sqlalchemy import Column, String, Integer, Float, DateTime, Enum, Text, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
import enum
from datetime import datetime

Base = declarative_base()


class CallState(str, enum.Enum):
    """Call state machine states."""
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    PROCESSING_AI = "PROCESSING_AI"
    FAILED = "FAILED"
    ARCHIVED = "ARCHIVED"


class Call(Base):
    """Call model with state machine implementation."""
    
    __tablename__ = "calls"
    
    # Primary key
    call_id = Column(String(255), primary_key=True, index=True)
    
    # State machine
    state = Column(
        Enum(CallState),
        nullable=False,
        default=CallState.IN_PROGRESS,
        index=True
    )
    
    # Optimistic locking for race condition handling
    version = Column(Integer, nullable=False, default=0)
    
    # Call metadata
    total_packets = Column(Integer, default=0)
    last_sequence = Column(Integer, default=0)
    
    # AI Processing results
    ai_transcription = Column(Text, nullable=True)
    ai_sentiment = Column(String(50), nullable=True)
    ai_retry_count = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Indexes for performance
    __table_args__ = (
        Index('idx_call_state_created', 'state', 'created_at'),
    )
    
    def can_transition_to(self, new_state: CallState) -> bool:
        """
        Validate state transitions based on state machine rules.
        
        Valid transitions:
        IN_PROGRESS -> COMPLETED
        COMPLETED -> PROCESSING_AI
        PROCESSING_AI -> ARCHIVED
        PROCESSING_AI -> FAILED
        FAILED -> PROCESSING_AI (retry)
        """
        valid_transitions = {
            CallState.IN_PROGRESS: [CallState.COMPLETED],
            CallState.COMPLETED: [CallState.PROCESSING_AI],
            CallState.PROCESSING_AI: [CallState.ARCHIVED, CallState.FAILED],
            CallState.FAILED: [CallState.PROCESSING_AI],  # Allow retry
            CallState.ARCHIVED: []  # Terminal state
        }
        
        return new_state in valid_transitions.get(self.state, [])


class CallPacket(Base):
    """Individual call packet for audit trail."""
    
    __tablename__ = "call_packets"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    call_id = Column(String(255), nullable=False, index=True)
    sequence = Column(Integer, nullable=False)
    data = Column(Text, nullable=False)
    timestamp = Column(Float, nullable=False)
    received_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (
        Index('idx_packet_call_sequence', 'call_id', 'sequence'),
    )
