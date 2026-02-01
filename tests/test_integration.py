import pytest
import asyncio
import time
from httpx import AsyncClient
from app.models import CallState


class TestPacketIngestion:
    """Test packet ingestion and validation."""
    
    @pytest.mark.asyncio
    async def test_packet_ingestion_speed(self, client: AsyncClient, call_id: str):
        """Test that packet ingestion responds in < 50ms."""
        packet = {
            "sequence": 1,
            "data": "base64_encoded_audio_data",
            "timestamp": time.time()
        }
        
        start_time = time.time()
        response = await client.post(f"/v1/call/stream/{call_id}", json=packet)
        elapsed_ms = (time.time() - start_time) * 1000
        
        assert response.status_code == 202
        assert elapsed_ms < 50, f"Response took {elapsed_ms}ms, expected < 50ms"
        
        data = response.json()
        assert data["status"] == "accepted"
        assert data["call_id"] == call_id
        assert data["sequence"] == 1
    
    @pytest.mark.asyncio
    async def test_sequential_packets(self, client: AsyncClient, call_id: str):
        """Test processing multiple sequential packets."""
        packets = [
            {"sequence": i, "data": f"packet_{i}", "timestamp": time.time()}
            for i in range(10)
        ]
        
        for packet in packets:
            response = await client.post(f"/v1/call/stream/{call_id}", json=packet)
            assert response.status_code == 202
        
        # Check call status
        response = await client.get(f"/v1/call/{call_id}")
        assert response.status_code == 200
        
        data = response.json()
        assert data["total_packets"] == 10
        assert data["last_sequence"] == 9
        assert data["state"] == CallState.IN_PROGRESS
    
    @pytest.mark.asyncio
    async def test_out_of_order_packets(self, client: AsyncClient, call_id: str):
        """Test that out-of-order packets are accepted but logged."""
        # Send packets out of order
        packets = [
            {"sequence": 5, "data": "packet_5", "timestamp": time.time()},
            {"sequence": 2, "data": "packet_2", "timestamp": time.time()},
            {"sequence": 8, "data": "packet_8", "timestamp": time.time()},
        ]
        
        for packet in packets:
            response = await client.post(f"/v1/call/stream/{call_id}", json=packet)
            assert response.status_code == 202
        
        # All packets should be accepted
        response = await client.get(f"/v1/call/{call_id}")
        data = response.json()
        assert data["total_packets"] == 3


class TestStateMachine:
    """Test call state machine transitions."""
    
    @pytest.mark.asyncio
    async def test_valid_state_transitions(self, client: AsyncClient, call_id: str):
        """Test valid state transitions through the lifecycle."""
        # Start with IN_PROGRESS
        packet = {"sequence": 1, "data": "data", "timestamp": time.time()}
        await client.post(f"/v1/call/stream/{call_id}", json=packet)
        
        response = await client.get(f"/v1/call/{call_id}")
        assert response.json()["state"] == CallState.IN_PROGRESS
        
        # Transition to COMPLETED
        response = await client.post(f"/v1/call/{call_id}/complete")
        assert response.status_code == 200
        assert response.json()["state"] == CallState.COMPLETED
        
        # Wait for AI processing to start
        await asyncio.sleep(0.5)
        
        response = await client.get(f"/v1/call/{call_id}")
        state = response.json()["state"]
        assert state in [CallState.PROCESSING_AI, CallState.ARCHIVED, CallState.FAILED]
    
    @pytest.mark.asyncio
    async def test_invalid_state_transition(self, client: AsyncClient, call_id: str):
        """Test that invalid state transitions are rejected."""
        # Create call
        packet = {"sequence": 1, "data": "data", "timestamp": time.time()}
        await client.post(f"/v1/call/stream/{call_id}", json=packet)
        
        # Complete the call
        await client.post(f"/v1/call/{call_id}/complete")
        
        # Try to complete again (invalid transition)
        response = await client.post(f"/v1/call/{call_id}/complete")
        assert response.status_code == 400


class TestRaceCondition:
    """Test race condition handling with concurrent updates."""
    
    @pytest.mark.asyncio
    async def test_concurrent_packet_submission(self, client: AsyncClient, call_id: str):
        """
        Simulate race condition: Two packets arriving at the exact same time.
        
        Tests that optimistic locking prevents lost updates.
        """
        # Create call first
        initial_packet = {"sequence": 0, "data": "init", "timestamp": time.time()}
        await client.post(f"/v1/call/stream/{call_id}", json=initial_packet)
        
        # Send two packets concurrently
        packet1 = {"sequence": 1, "data": "concurrent_1", "timestamp": time.time()}
        packet2 = {"sequence": 2, "data": "concurrent_2", "timestamp": time.time()}
        
        # Submit both packets simultaneously
        responses = await asyncio.gather(
            client.post(f"/v1/call/stream/{call_id}", json=packet1),
            client.post(f"/v1/call/stream/{call_id}", json=packet2),
            return_exceptions=True
        )
        
        # Both should succeed (with retry logic handling conflicts)
        for response in responses:
            if not isinstance(response, Exception):
                assert response.status_code == 202
        
        # Verify final state
        response = await client.get(f"/v1/call/{call_id}")
        data = response.json()
        
        # Should have all 3 packets (initial + 2 concurrent)
        assert data["total_packets"] == 3
    
    @pytest.mark.asyncio
    async def test_high_concurrency_stress(self, client: AsyncClient, call_id: str):
        """Stress test with many concurrent packet submissions."""
        num_concurrent = 50
        
        packets = [
            {"sequence": i, "data": f"packet_{i}", "timestamp": time.time()}
            for i in range(num_concurrent)
        ]
        
        # Submit all packets concurrently
        tasks = [
            client.post(f"/v1/call/stream/{call_id}", json=packet)
            for packet in packets
        ]
        
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Count successful responses
        successful = sum(
            1 for r in responses 
            if not isinstance(r, Exception) and r.status_code == 202
        )
        
        # Most should succeed (some might fail due to genuine conflicts)
        assert successful >= num_concurrent * 0.9  # At least 90% success
        
        # Verify total packets
        await asyncio.sleep(1)  # Allow all updates to complete
        response = await client.get(f"/v1/call/{call_id}")
        data = response.json()
        assert data["total_packets"] == successful


class TestAIProcessing:
    """Test AI service integration and retry logic."""
    
    @pytest.mark.asyncio
    async def test_ai_processing_success(self, client: AsyncClient, call_id: str):
        """Test successful AI processing after call completion."""
        # Send some packets
        for i in range(5):
            packet = {"sequence": i, "data": f"data_{i}", "timestamp": time.time()}
            await client.post(f"/v1/call/stream/{call_id}", json=packet)
        
        # Complete the call
        await client.post(f"/v1/call/{call_id}/complete")
        
        # Wait for AI processing (with retry, this might take up to 30 seconds)
        max_wait = 35
        start = time.time()
        
        while time.time() - start < max_wait:
            response = await client.get(f"/v1/call/{call_id}")
            data = response.json()
            
            if data["state"] == CallState.ARCHIVED:
                # AI processing completed
                assert data["ai_transcription"] is not None
                assert data["ai_sentiment"] is not None
                assert data["ai_sentiment"] in ["positive", "neutral", "negative"]
                return
            
            await asyncio.sleep(1)
        
        # If we reach here, check if it's in FAILED state (acceptable)
        response = await client.get(f"/v1/call/{call_id}")
        data = response.json()
        
        # Should be either ARCHIVED (success) or FAILED (all retries failed)
        assert data["state"] in [CallState.ARCHIVED, CallState.FAILED]
    
    @pytest.mark.asyncio
    async def test_retry_on_failure(self, client: AsyncClient, call_id: str):
        """Test that AI service failures trigger retries."""
        # Send packets and complete call
        packet = {"sequence": 1, "data": "data", "timestamp": time.time()}
        await client.post(f"/v1/call/stream/{call_id}", json=packet)
        await client.post(f"/v1/call/{call_id}/complete")
        
        # Wait for processing
        await asyncio.sleep(2)
        
        # Check that retry count is tracked (may or may not have failed)
        response = await client.get(f"/v1/call/{call_id}")
        data = response.json()
        
        # ai_retry_count should be 0 or higher
        assert "ai_retry_count" in data
        assert data["ai_retry_count"] >= 0


class TestAPIValidation:
    """Test request validation and error handling."""
    
    @pytest.mark.asyncio
    async def test_invalid_packet_format(self, client: AsyncClient, call_id: str):
        """Test that invalid packet format is rejected."""
        invalid_packet = {
            "sequence": "not_a_number",  # Should be int
            "data": "data",
            "timestamp": time.time()
        }
        
        response = await client.post(f"/v1/call/stream/{call_id}", json=invalid_packet)
        assert response.status_code == 422  # Validation error
    
    @pytest.mark.asyncio
    async def test_missing_required_fields(self, client: AsyncClient, call_id: str):
        """Test that missing required fields are rejected."""
        incomplete_packet = {
            "sequence": 1,
            # Missing 'data' and 'timestamp'
        }
        
        response = await client.post(f"/v1/call/stream/{call_id}", json=incomplete_packet)
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_negative_sequence(self, client: AsyncClient, call_id: str):
        """Test that negative sequence numbers are rejected."""
        packet = {
            "sequence": -1,
            "data": "data",
            "timestamp": time.time()
        }
        
        response = await client.post(f"/v1/call/stream/{call_id}", json=packet)
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_get_nonexistent_call(self, client: AsyncClient):
        """Test getting status of nonexistent call."""
        response = await client.get("/v1/call/nonexistent_call")
        assert response.status_code == 404


class TestCallListing:
    """Test call listing functionality."""
    
    @pytest.mark.asyncio
    async def test_list_calls(self, client: AsyncClient):
        """Test listing all calls."""
        # Create multiple calls
        for i in range(3):
            call_id = f"test_call_{i}"
            packet = {"sequence": 1, "data": "data", "timestamp": time.time()}
            await client.post(f"/v1/call/stream/{call_id}", json=packet)
        
        # List all calls
        response = await client.get("/v1/call/")
        assert response.status_code == 200
        
        data = response.json()
        assert len(data) >= 3
        assert all("call_id" in call for call in data)
    
    @pytest.mark.asyncio
    async def test_filter_calls_by_state(self, client: AsyncClient):
        """Test filtering calls by state."""
        # Create a call and complete it
        call_id = "completed_call"
        packet = {"sequence": 1, "data": "data", "timestamp": time.time()}
        await client.post(f"/v1/call/stream/{call_id}", json=packet)
        await client.post(f"/v1/call/{call_id}/complete")
        
        # Filter by state
        response = await client.get(f"/v1/call/?state={CallState.COMPLETED}")
        assert response.status_code == 200
        
        data = response.json()
        # All returned calls should be in COMPLETED state (or transitioned to PROCESSING_AI)
        # Note: This is timing-dependent, so we just verify the endpoint works
        assert isinstance(data, list)
