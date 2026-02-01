# 🚀 Quick Start Guide

## Option 1: Docker (Recommended - Fastest)

```bash
# 1. Clone your repository
git clone <your-repo-url>
cd fastapi-voice-ai-intern

# 2. Start everything with Docker
docker-compose up --build

# 3. Test it's working
curl http://localhost:8000/health

# 4. View API docs
open http://localhost:8000/docs
```

The application will be available at `http://localhost:8000`

## Option 2: Local Development

### Prerequisites
- Python 3.11+
- PostgreSQL 14+

### Steps

```bash
# 1. Clone repository
git clone <your-repo-url>
cd fastapi-voice-ai-intern

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up environment
cp .env.example .env

# 5. Edit .env with your PostgreSQL credentials
# DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/voice_ai

# 6. Create database
createdb voice_ai  # Or use your PostgreSQL client

# 7. Run the application
uvicorn app.main:app --reload

# 8. Test it
curl http://localhost:8000/health
```

## Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest --cov=app --cov-report=html

# Run load test (make sure app is running first)
python tests/load_test.py

# Run example usage
python example_usage.py
```

## Testing the API

### Using curl

```bash
# 1. Send a packet
curl -X POST http://localhost:8000/v1/call/stream/test_call_123 \
  -H "Content-Type: application/json" \
  -d '{
    "sequence": 1,
    "data": "audio_data_here",
    "timestamp": 1706788800.123
  }'

# 2. Check call status
curl http://localhost:8000/v1/call/test_call_123

# 3. Complete the call
curl -X POST http://localhost:8000/v1/call/test_call_123/complete

# 4. List all calls
curl http://localhost:8000/v1/call/
```

### Using the Interactive API Docs

1. Open http://localhost:8000/docs
2. Try the "POST /v1/call/stream/{call_id}" endpoint
3. Watch the call progress through the state machine

## Project Structure

```
fastapi-voice-ai-intern/
├── app/
│   ├── api/v1/calls.py        # API endpoints
│   ├── models.py              # Database models
│   ├── schemas.py             # Pydantic schemas
│   ├── database.py            # DB connection
│   ├── config.py              # Configuration
│   ├── main.py                # FastAPI app
│   └── services/
│       ├── ai_service.py      # Mock AI with 25% failure
│       ├── call_service.py    # Business logic
│       └── retry.py           # Exponential backoff
├── tests/
│   ├── test_integration.py    # All integration tests
│   ├── load_test.py           # Performance tests
│   └── conftest.py            # Test fixtures
├── README.md                  # Full documentation
├── SUBMISSION_CHECKLIST.md    # What to verify before submitting
├── requirements.txt           # Python dependencies
├── docker-compose.yml         # Docker setup
└── example_usage.py           # Example workflow

```

## Key Features Implemented

✅ **Non-blocking packet ingestion** (<50ms guaranteed)  
✅ **Sequence validation** (non-blocking, logs warnings)  
✅ **State machine** (IN_PROGRESS → COMPLETED → PROCESSING_AI → ARCHIVED/FAILED)  
✅ **Mock AI service** (25% failure rate, 1-3s latency)  
✅ **Exponential backoff retry** (5 attempts with jitter)  
✅ **Race condition handling** (optimistic locking with version field)  
✅ **WebSocket support** (real-time streaming)  
✅ **Comprehensive tests** (integration + race conditions)  

## Need Help?

- **API Documentation**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health
- **Check Logs**: `docker-compose logs -f app` (if using Docker)

## Next Steps for Submission

1. ✅ Verify all tests pass: `pytest tests/ -v`
2. ✅ Run load test: `python tests/load_test.py`
3. ✅ Review README.md
4. ✅ Create GitHub repository
5. ✅ Push code
6. ✅ Submit repository link by February 3rd, 2025

---

**Good luck with your submission!** 🎉
