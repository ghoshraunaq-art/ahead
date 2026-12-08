from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
from app.core.config import Settings, settings


ALLOWED_METHODS = ["GET", "POST", "PATCH", "DELETE"]
ALLOWED_HEADERS = ["Authorization", "Content-Type"]


class _CORSFastAPI(FastAPI):
    """FastAPI app with CORS outside its server-error middleware."""

    def __init__(self, *, cors_origins: list[str], **kwargs):
        super().__init__(**kwargs)
        self._cors_asgi = CORSMiddleware(
            self._dispatch_fastapi,
            allow_origins=cors_origins,
            allow_methods=ALLOWED_METHODS,
            allow_headers=ALLOWED_HEADERS,
            allow_credentials=False,
        )

    async def _dispatch_fastapi(self, scope, receive, send):
        await super().__call__(scope, receive, send)

    async def __call__(self, scope, receive, send):
        await self._cors_asgi(scope, receive, send)


def create_app(app_settings: Settings) -> FastAPI:
    application = _CORSFastAPI(
        title=app_settings.app_name,
        cors_origins=app_settings.cors_origins,
    )

    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(availability_router)
    application.include_router(tasks_router)
    application.include_router(events_router)
    application.include_router(goals_router)
    application.include_router(reminders_router)
    application.include_router(resources_router)
    application.include_router(context_router)
    application.include_router(context_links_router)
    application.include_router(intelligence_router)
    application.include_router(planning_router)
    application.include_router(profile_router)
    application.include_router(preferences_router)
    application.include_router(recommendations_router)

    @application.get("/")
    def read_root():
        return {
            "message": "Welcome to Ahead",
            "status": "backend is running",
            "environment": app_settings.environment,
        }

    return application


app = create_app(settings)
