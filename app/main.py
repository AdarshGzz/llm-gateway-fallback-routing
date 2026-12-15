import logging
import uuid
from fastapi import FastAPI, Request
from app.api.chat import router as chat_router
from app.api.provider_health import router as health_router

from app.observability.json_formatter import JSONFormatter

# Create console handler
console_handler = logging.StreamHandler()

# Apply JSON formatter
console_handler.setFormatter(JSONFormatter())

# Configure application logger
app_logger = logging.getLogger("app")

app_logger.setLevel(logging.INFO)

app_logger.addHandler(console_handler)

# Prevent duplicate log messages
app_logger.propagate = False

app = FastAPI(
    title = "LLM Gateway",
    description = "Multi-provider LLM Gateway with Fallback Routing",
    version= "1.0.0"
)


app.include_router(chat_router, prefix="/v1")
app.include_router(health_router, prefix="/v1")



@app.middleware("http")
async def request_id_middleware(request: Request, call_next):

    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response




@app.get("/")
async def root():
    return  {
        "message":"Welcome to LLM Gateway",
        "status": "running"
    }


@app.get("/health")
async def health_check():
    return{
        "status":"healthy",
        "service": "llm-gateway"
    }
    
    
    
