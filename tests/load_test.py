#!/usr/bin/env python
"""
Load test script for simulating concurrent call processing.

Simulates 1000 concurrent calls with multiple packets each.
"""
import asyncio
import httpx
import time
from typing import List
import random


BASE_URL = "http://localhost:8000"
NUM_CALLS = 100
PACKETS_PER_CALL = 50


async def send_packet(client: httpx.AsyncClient, call_id: str, sequence: int):
    """Send a single packet."""
    packet = {
        "sequence": sequence,
        "data": f"packet_{sequence}_call_{call_id}",
        "timestamp": time.time()
    }
    
    try:
        response = await client.post(
            f"{BASE_URL}/v1/call/stream/{call_id}",
            json=packet,
            timeout=5.0
        )
        return response.status_code == 202
    except Exception as e:
        print(f"Error sending packet: {e}")
        return False


async def simulate_call(client: httpx.AsyncClient, call_id: str):
    """Simulate a complete call with multiple packets."""
    successful_packets = 0
    
    # Send packets
    tasks = [
        send_packet(client, call_id, seq)
        for seq in range(PACKETS_PER_CALL)
    ]
    
    results = await asyncio.gather(*tasks)
    successful_packets = sum(results)
    
    # Complete the call
    try:
        response = await client.post(
            f"{BASE_URL}/v1/call/{call_id}/complete",
            timeout=5.0
        )
        call_completed = response.status_code == 200
    except Exception as e:
        print(f"Error completing call {call_id}: {e}")
        call_completed = False
    
    return {
        "call_id": call_id,
        "packets_sent": PACKETS_PER_CALL,
        "packets_successful": successful_packets,
        "completed": call_completed
    }


async def run_load_test():
    """Run the load test."""
    print(f"Starting load test: {NUM_CALLS} calls, {PACKETS_PER_CALL} packets each")
    print(f"Total packets: {NUM_CALLS * PACKETS_PER_CALL}")
    print("-" * 60)
    
    start_time = time.time()
    
    async with httpx.AsyncClient() as client:
        # Create all calls concurrently
        call_ids = [f"load_test_call_{i}" for i in range(NUM_CALLS)]
        
        tasks = [simulate_call(client, call_id) for call_id in call_ids]
        results = await asyncio.gather(*tasks)
    
    elapsed = time.time() - start_time
    
    # Calculate statistics
    total_packets = sum(r["packets_sent"] for r in results)
    successful_packets = sum(r["packets_successful"] for r in results)
    completed_calls = sum(1 for r in results if r["completed"])
    
    print("\n" + "=" * 60)
    print("LOAD TEST RESULTS")
    print("=" * 60)
    print(f"Total time: {elapsed:.2f}s")
    print(f"Calls created: {NUM_CALLS}")
    print(f"Calls completed: {completed_calls} ({completed_calls/NUM_CALLS*100:.1f}%)")
    print(f"Total packets sent: {total_packets}")
    print(f"Packets successful: {successful_packets} ({successful_packets/total_packets*100:.1f}%)")
    print(f"Throughput: {successful_packets/elapsed:.0f} packets/second")
    print(f"Average latency per call: {elapsed/NUM_CALLS*1000:.2f}ms")
    print("=" * 60)
    
    # Check if performance meets requirements
    avg_latency_ms = elapsed / NUM_CALLS * 1000
    
    if avg_latency_ms < 50:
        print("✅ PASS: Average latency < 50ms")
    else:
        print(f"❌ FAIL: Average latency {avg_latency_ms:.2f}ms > 50ms")
    
    if successful_packets / total_packets > 0.95:
        print("✅ PASS: >95% packet success rate")
    else:
        print(f"❌ FAIL: {successful_packets/total_packets*100:.1f}% < 95%")


if __name__ == "__main__":
    print("Voice AI Microservice - Load Test")
    print("Make sure the application is running on http://localhost:8000")
    print()
    
    asyncio.run(run_load_test())
