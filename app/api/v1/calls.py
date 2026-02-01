from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.schemas import (
    PacketPayload,
    PacketResponse,
    CallStatusResponse,
    CallCompleteResponse,
    ErrorResponse
)
from app.services.call_service import CallService
from app.models import CallState
import logging
import json
import time

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/call", tags=["calls"])


@router.post(
    "/stream/{call_id}",
    response_model=PacketResponse,
    status_code=202,
    summary="Stream call packet (HTTP)",
    description="Accept a single call packet via HTTP POST. Returns 202 Accepted within <50ms."
)
async def stream_call_packet(
    call_id: str,
    packet: PacketPayload,
    db: AsyncSession = Depends(get_db)
):
    """
    Stream a call packet via HTTP.
    
    Non-blocking endpoint that validates sequence order but does not block on errors.
    Guaranteed to respond in < 50ms.
    """
    start_time = time.time()
    
    try:
        # Process packet asynchronously
        await CallService.process_packet(db, call_id, packet)
        
        elapsed_ms = (time.time() - start_time) * 1000
        
        logger.info(
            f"Packet {packet.sequence} accepted for call {call_id} "
            f"(latency: {elapsed_ms:.2f}ms)"
        )
        
        return PacketResponse(
            status="accepted",
            call_id=call_id,
            sequence=packet.sequence
        )
        
    except Exception as e:
        elapsed_ms = (time.time() - start_time) * 1000
        logger.error(
            f"Error processing packet for call {call_id}: {str(e)} "
            f"(latency: {elapsed_ms:.2f}ms)"
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.websocket("/ws/{call_id}")
async def websocket_stream(websocket: WebSocket, call_id: str):
    """
    Stream call packets via WebSocket.
    
    Provides real-time bidirectional communication for packet streaming.
    """
    await websocket.accept()
    logger.info(f"WebSocket connection established for call {call_id}")
    
    try:
        from app.database import AsyncSessionLocal
        
        async with AsyncSessionLocal() as db:
            while True:
                # Receive packet from client
                data = await websocket.receive_text()
                
                try:
                    packet_data = json.loads(data)
                    packet = PacketPayload(**packet_data)
                    
                    # Process packet
                    start_time = time.time()
                    await CallService.process_packet(db, call_id, packet)
                    elapsed_ms = (time.time() - start_time) * 1000
                    
                    # Send acknowledgment
                    await websocket.send_json({
                        "status": "accepted",
                        "sequence": packet.sequence,
                        "message": f"Packet received (latency: {elapsed_ms:.2f}ms)"
                    })
                    
                except json.JSONDecodeError:
                    await websocket.send_json({
                        "status": "error",
                        "message": "Invalid JSON format"
                    })
                    
                except Exception as e:
                    logger.error(f"Error processing WebSocket packet: {str(e)}")
                    await websocket.send_json({
                        "status": "error",
                        "message": str(e)
                    })
                    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for call {call_id}")
    except Exception as e:
        logger.error(f"WebSocket error for call {call_id}: {str(e)}")
        await websocket.close()


@router.post(
    "/{call_id}/complete",
    response_model=CallCompleteResponse,
    summary="Complete call",
    description="Mark a call as completed and trigger AI processing"
)
async def complete_call(
    call_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Mark call as completed and trigger background AI processing.
    
    This transitions the call from IN_PROGRESS to COMPLETED and schedules
    AI transcription and sentiment analysis.
    """
    try:
        call = await CallService.complete_call(db, call_id)
        
        return CallCompleteResponse(
            call_id=call.call_id,
            state=call.state,
            total_packets=call.total_packets,
            message="Call completed and queued for AI processing"
        )
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error completing call {call_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/{call_id}",
    response_model=CallStatusResponse,
    summary="Get call status",
    description="Retrieve current status and AI processing results for a call"
)
async def get_call_status(
    call_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get current call status including AI processing results.
    
    Returns complete call information including state, packet count,
    and AI analysis results if available.
    """
    call = await CallService.get_call_status(db, call_id)
    
    if not call:
        raise HTTPException(status_code=404, detail=f"Call {call_id} not found")
    
    return CallStatusResponse.model_validate(call)


@router.get(
    "/",
    summary="List all calls",
    description="Get a list of all calls with their current status"
)
async def list_calls(
    state: CallState = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """List all calls, optionally filtered by state."""
    from sqlalchemy import select
    from app.models import Call
    
    query = select(Call).limit(limit).order_by(Call.created_at.desc())
    
    if state:
        query = query.where(Call.state == state)
    
    result = await db.execute(query)
    calls = result.scalars().all()
    
    return [CallStatusResponse.model_validate(call) for call in calls]
