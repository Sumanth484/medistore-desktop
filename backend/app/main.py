"""FastAPI application entry point."""

from fastapi import FastAPI

APP_NAME = "Medistore"
APP_VERSION = "0.1.0"


def create_app() -> FastAPI:
    """Build the FastAPI app. Routers are added as features arrive."""
    return FastAPI(title=f"{APP_NAME} API", version=APP_VERSION)


app = create_app()
