from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.config import settings
from app.database import init_db
from app.api.v1.calls import router as calls_router
import logging

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("Starting application...")
    await init_db()
    logger.info("Database initialized")
    
    yield
    
    # Shutdown
    logger.info("Shutting down application...")


# Create FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    description="""
    A production-grade microservice for handling concurrent voice call processing 
    with AI transcription and sentiment analysis.
    
    ## Features
    
    * **Non-blocking packet ingestion** - Sub-50ms response times
    * **WebSocket support** - Real-time packet streaming
    * **State machine** - Robust call lifecycle management
    * **AI integration** - Transcription and sentiment analysis with retry logic
    * **Race condition handling** - Optimistic locking for concurrent updates
    
    ## Endpoints
    
    * `POST /v1/call/stream/{call_id}` - Stream packets via HTTP
    * `WebSocket /v1/call/ws/{call_id}` - Stream packets via WebSocket
    * `POST /v1/call/{call_id}/complete` - Complete call and trigger AI processing
    * `GET /v1/call/{call_id}` - Get call status and AI results
    * `GET /v1/call/` - List all calls
    """,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(calls_router)


@app.get("/", tags=["health"])
async def root():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.VERSION
    }


@app.get("/health", tags=["health"])
async def health_check():
    """Detailed health check."""
    from app.services.ai_service import ai_service
    
    ai_stats = ai_service.get_stats()
    
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.VERSION,
        "ai_service": {
            "total_calls": ai_stats["total_calls"],
            "failures": ai_stats["failures"],
            "success_rate": ai_stats["success_rate"]
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
