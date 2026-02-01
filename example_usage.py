#!/usr/bin/env python
"""
Example usage of the Voice AI Microservice API.

This script demonstrates:
1. Streaming packets via HTTP
2. Completing a call
3. Checking call status
4. Waiting for AI processing
"""
import asyncio
import httpx
import time


BASE_URL = "http://localhost:8000"
CALL_ID = "example_call_123"


async def main():
    """Run example workflow."""
    print("Voice AI Microservice - Example Usage")
    print("=" * 60)
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Send some packets
        print("\n1. Sending packets...")
        for i in range(10):
            packet = {
                "sequence": i,
                "data": f"audio_data_segment_{i}",
                "timestamp": time.time()
            }
            
            response = await client.post(
                f"{BASE_URL}/v1/call/stream/{CALL_ID}",
                json=packet
            )
            
            if response.status_code == 202:
                print(f"   ✓ Packet {i} accepted")
            else:
                print(f"   ✗ Packet {i} failed: {response.status_code}")
        
        # 2. Get call status
        print("\n2. Checking call status...")
        response = await client.get(f"{BASE_URL}/v1/call/{CALL_ID}")
        data = response.json()
        print(f"   State: {data['state']}")
        print(f"   Total packets: {data['total_packets']}")
        print(f"   Last sequence: {data['last_sequence']}")
        
        # 3. Complete the call
        print("\n3. Completing call...")
        response = await client.post(f"{BASE_URL}/v1/call/{CALL_ID}/complete")
        if response.status_code == 200:
            print("   ✓ Call completed successfully")
            print(f"   {response.json()['message']}")
        else:
            print(f"   ✗ Failed to complete call: {response.status_code}")
            return
        
        # 4. Wait for AI processing
        print("\n4. Waiting for AI processing...")
        max_wait = 40
        start = time.time()
        
        while time.time() - start < max_wait:
            response = await client.get(f"{BASE_URL}/v1/call/{CALL_ID}")
            data = response.json()
            
            print(f"   Status: {data['state']}", end='\r')
            
            if data['state'] == 'ARCHIVED':
                print(f"\n   ✓ AI processing completed!")
                print(f"\n   Transcription: {data['ai_transcription']}")
                print(f"   Sentiment: {data['ai_sentiment']}")
                break
            elif data['state'] == 'FAILED':
                print(f"\n   ✗ AI processing failed after retries")
                print(f"   Retry count: {data['ai_retry_count']}")
                break
            
            await asyncio.sleep(1)
        else:
            print(f"\n   ⚠ Timeout waiting for AI processing")
        
        # 5. List all calls
        print("\n5. Listing recent calls...")
        response = await client.get(f"{BASE_URL}/v1/call/?limit=5")
        calls = response.json()
        
        for call in calls[:5]:
            print(f"   - {call['call_id']}: {call['state']} ({call['total_packets']} packets)")
    
    print("\n" + "=" * 60)
    print("Example complete!")


if __name__ == "__main__":
    asyncio.run(main())
