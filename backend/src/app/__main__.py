"""Process entrypoint: ``python -m app``."""

import uvicorn

from app.settings import AppSettings
from kernel.core.logging import setup_logging


def main() -> None:
    """Configure logging, then run uvicorn without replacing handlers."""
    settings = AppSettings()
    setup_logging(
        settings.log_level,
        json_output=settings.log_json or settings.environment == "prod",
    )
    uvicorn.run(
        "app.factory:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_config=None,
    )


if __name__ == "__main__":
    main()
