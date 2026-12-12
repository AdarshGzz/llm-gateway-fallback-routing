from fastapi import FastAPI

app = FastAPI(
    title = "LLM Gateway",
    description = "Multi-provider LLM Gateway with Fallback Routing",
    version= "1.0.0"
)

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