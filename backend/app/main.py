from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.api.routes.availability import router as availability_router
from app.api.routes.context import router as context_router
from app.api.routes.context_links import router as context_links_router
from app.api.routes.events import router as events_router
from app.api.routes.goals import router as goals_router
from app.api.routes.health import router as health_router
from app.api.routes.intelligence import router as intelligence_router
from app.api.routes.planning import router as planning_router
from app.api.routes.preferences import router as preferences_router
from app.api.routes.profile import router as profile_router
from app.api.routes.recommendations import router as recommendations_router
from app.api.routes.reminders import router as reminders_router
from app.api.routes.resources import router as resources_router
from app.api.routes.tasks import router as tasks_router
from app.core.config import settings


app = FastAPI(title=settings.app_name)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(availability_router)
app.include_router(tasks_router)
app.include_router(events_router)
app.include_router(goals_router)
app.include_router(reminders_router)
app.include_router(resources_router)
app.include_router(context_router)
app.include_router(context_links_router)
app.include_router(intelligence_router)
app.include_router(planning_router)
app.include_router(profile_router)
app.include_router(preferences_router)
app.include_router(recommendations_router)


@app.get("/")
def read_root():
    return {
        "message": "Welcome to Ahead",
        "status": "backend is running",
        "environment": settings.environment,
    }