"""Connect2Consult API — FastAPI modular monolith."""


def main() -> None:
    """Run the API with uvicorn (development entrypoint: `uv run c2c-api`)."""
    import uvicorn

    from c2c_api.core.config import get_settings

    settings = get_settings()
    uvicorn.run(
        "c2c_api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.environment == "development",
    )
