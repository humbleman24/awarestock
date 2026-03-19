import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1.endpoints import stocks
from backend.app.db.session import db

app = FastAPI(title="AwareStock API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup() -> None:
    await db.connect()


@app.on_event("shutdown")
async def shutdown() -> None:
    await db.disconnect()


app.include_router(stocks.router, prefix="/api/v1/stocks", tags=["stocks"])


@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "AwareStock API is running. Visit /docs for API documentation."}


if __name__ == "__main__":
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=8000, reload=True)
