from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

app = FastAPI()
app.mount("/static", StaticFiles(directory="cardwatch/app/static"), name="static")

@app.get("/api/health")
def health():
    return {"status": "ok"}