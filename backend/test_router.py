from fastapi import FastAPI, APIRouter

router = APIRouter()


@router.get("/test")
async def test():
    return {"ok": True}


app = FastAPI()

app.include_router(router)


print("Router routes:")
print(router.routes)

print("\nApp routes:")
print([
    (route.path, getattr(route, "methods", None))
    for route in app.routes
    if hasattr(route, "path")
])