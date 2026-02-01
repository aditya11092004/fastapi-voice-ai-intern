from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from app.models import Call, CallPacket, CallState
from app.schemas import PacketPayload
from app.services.ai_service import ai_service, AIServiceError
from app.services.retry import exponential_backoff_retry
from typing import Dict, Optional
from datetime import datetime
import asyncio
import logging

logger = logging.getLogger(__name__)


class CallService:
    """Service for managing call lifecycle and processing."""
    
    # In-memory tracking of packet sequences per call
    _sequence_tracker: Dict[str, int] = {}
    
    @classmethod
    async def process_packet(
        cls,
        db: AsyncSession,
        call_id: str,
        packet: PacketPayload
    ) -> Call:
        """
        Process incoming packet with sequence validation.
        
        Args:
            db: Database session
            call_id: Unique call identifier
            packet: Packet payload
        
        Returns:
            Updated Call object
        """
        # Get or create call
        call = await cls.get_or_create_call(db, call_id)
        
        # Validate packet sequence (non-blocking)
        cls._validate_sequence(call_id, packet.sequence)
        
        # Store packet in database (for audit trail)
        await cls._store_packet(db, call_id, packet)
        
        # Update call metadata with optimistic locking
        call = await cls._update_call_metadata(db, call, packet.sequence)
        
        return call
    
    @classmethod
    async def get_or_create_call(cls, db: AsyncSession, call_id: str) -> Call:
        """Get existing call or create new one."""
        result = await db.execute(
            select(Call).where(Call.call_id == call_id)
        )
        call = result.scalar_one_or_none()
        
        if not call:
            call = Call(
                call_id=call_id,
                state=CallState.IN_PROGRESS,
                version=0
            )
            db.add(call)
            await db.commit()
            await db.refresh(call)
            logger.info(f"Created new call: {call_id}")
        
        return call
    
    @classmethod
    def _validate_sequence(cls, call_id: str, sequence: int):
        """
        Validate packet sequence order (non-blocking).
        
        Logs warning if packet is out of order but does not block.
        """
        expected_sequence = cls._sequence_tracker.get(call_id, 0)
        
        if sequence < expected_sequence:
            logger.warning(
                f"Out-of-order packet for call {call_id}: "
                f"expected >= {expected_sequence}, got {sequence}"
            )
        elif sequence > expected_sequence:
            logger.warning(
                f"Missing packets for call {call_id}: "
                f"gap from {expected_sequence} to {sequence}"
            )
        
        # Update tracker
        cls._sequence_tracker[call_id] = max(sequence + 1, expected_sequence)
    
    @classmethod
    async def _store_packet(cls, db: AsyncSession, call_id: str, packet: PacketPayload):
        """Store packet in database for audit trail."""
        db_packet = CallPacket(
            call_id=call_id,
            sequence=packet.sequence,
            data=packet.data,
            timestamp=packet.timestamp
        )
        db.add(db_packet)
        await db.commit()
    
    @classmethod
    async def _update_call_metadata(
        cls,
        db: AsyncSession,
        call: Call,
        sequence: int
    ) -> Call:
        """
        Update call metadata with optimistic locking.
        
        Handles race conditions using version-based optimistic locking.
        """
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                # Update with version check
                result = await db.execute(
                    update(Call)
                    .where(Call.call_id == call.call_id)
                    .where(Call.version == call.version)
                    .values(
                        total_packets=Call.total_packets + 1,
                        last_sequence=sequence,
                        version=Call.version + 1
                    )
                    .returning(Call)
                )
                
                updated_call = result.scalar_one_or_none()
                
                if updated_call:
                    await db.commit()
                    return updated_call
                else:
                    # Version mismatch - another transaction updated the row
                    logger.warning(
                        f"Optimistic lock conflict for call {call.call_id}, "
                        f"attempt {attempt + 1}/{max_retries}"
                    )
                    await db.rollback()
                    
                    # Refresh and retry
                    await db.refresh(call)
                    await asyncio.sleep(0.01 * (attempt + 1))
                    
            except Exception as e:
                logger.error(f"Error updating call metadata: {str(e)}")
                await db.rollback()
                raise
        
        raise Exception(f"Failed to update call {call.call_id} after {max_retries} attempts")
    
    @classmethod
    async def complete_call(cls, db: AsyncSession, call_id: str) -> Call:
        """
        Mark call as completed and trigger AI processing.
        
        Args:
            db: Database session
            call_id: Call identifier
        
        Returns:
            Updated Call object
        """
        result = await db.execute(
            select(Call).where(Call.call_id == call_id)
        )
        call = result.scalar_one_or_none()
        
        if not call:
            raise ValueError(f"Call {call_id} not found")
        
        # Validate state transition
        if not call.can_transition_to(CallState.COMPLETED):
            raise ValueError(
                f"Cannot transition from {call.state} to {CallState.COMPLETED}"
            )
        
        # Update state
        call.state = CallState.COMPLETED
        call.completed_at = datetime.utcnow()
        call.version += 1
        
        await db.commit()
        await db.refresh(call)
        
        logger.info(f"Call {call_id} marked as completed with {call.total_packets} packets")
        
        # Trigger background AI processing
        asyncio.create_task(cls._process_ai_async(call_id))
        
        # Clean up sequence tracker
        cls._sequence_tracker.pop(call_id, None)
        
        return call
    
    @classmethod
    async def _process_ai_async(cls, call_id: str):
        """
        Background task for AI processing with retry logic.
        
        This runs independently and does not block the API response.
        """
        try:
            # Get new database session for background task
            from app.database import AsyncSessionLocal
            
            async with AsyncSessionLocal() as db:
                # Update state to PROCESSING_AI
                result = await db.execute(
                    select(Call).where(Call.call_id == call_id)
                )
                call = result.scalar_one_or_none()
                
                if not call:
                    logger.error(f"Call {call_id} not found for AI processing")
                    return
                
                if not call.can_transition_to(CallState.PROCESSING_AI):
                    logger.warning(
                        f"Call {call_id} cannot transition to PROCESSING_AI from {call.state}"
                    )
                    return
                
                call.state = CallState.PROCESSING_AI
                call.version += 1
                await db.commit()
                
                logger.info(f"Starting AI processing for call {call_id}")
                
                # Call AI service with retry
                try:
                    ai_result = await exponential_backoff_retry(
                        ai_service.transcribe_and_analyze,
                        call_id=call_id,
                        audio_data="mock_audio_data"
                    )
                    
                    # Update call with AI results
                    await db.refresh(call)
                    call.ai_transcription = ai_result["transcription"]
                    call.ai_sentiment = ai_result["sentiment"]
                    call.state = CallState.ARCHIVED
                    call.version += 1
                    
                    await db.commit()
                    
                    logger.info(
                        f"AI processing completed successfully for call {call_id} "
                        f"(sentiment: {ai_result['sentiment']})"
                    )
                    
                except AIServiceError as e:
                    # All retries failed
                    await db.refresh(call)
                    call.state = CallState.FAILED
                    call.ai_retry_count += 1
                    call.version += 1
                    await db.commit()
                    
                    logger.error(
                        f"AI processing failed for call {call_id} after all retries: {str(e)}"
                    )
                    
        except Exception as e:
            logger.error(f"Unexpected error in AI processing for call {call_id}: {str(e)}")
    
    @classmethod
    async def get_call_status(cls, db: AsyncSession, call_id: str) -> Optional[Call]:
        """Get call status."""
        result = await db.execute(
            select(Call).where(Call.call_id == call_id)
        )
        return result.scalar_one_or_none()
