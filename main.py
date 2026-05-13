from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from database import Base, engine
import models  # noqa

from auth import router as auth_router
from contacts import router as contacts_router
from chat import router as chat_router
from groups import router as groups_router
from websocket import router as websocket_router

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Cipher API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(contacts_router)
app.include_router(chat_router)
app.include_router(groups_router)
app.include_router(websocket_router)

# Serve frontend
app.mount("/app", StaticFiles(directory="frontend", html=True), name="frontend")

@app.get("/")
def root():
    return {"message": "Cipher API is running"}