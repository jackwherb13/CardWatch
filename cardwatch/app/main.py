from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

app = FastAPI()
app.mount("/static", StaticFiles(directory="cardwatch/app/static"), name="static")
templates = Jinja2Templates(directory="cardwatch/app/templates")

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/")
def collection_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="base.html", context={"active": "collection"}
    )