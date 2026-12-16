from app.bootstrap import build_services
from app.database import (
    DatabaseConnectionError,
    get_edit_connection,
    get_read_connection,
    init_db,
)
from app.logging_config import get_logger, setup_logging
from app.user_interface.console_app import ConsoleApp

logger = get_logger(__name__)


def main():
    setup_logging()
    logger.info("Application starting")

    try:
        init_db()

        with get_read_connection() as read_connection, get_edit_connection() as edit_connection:
            services = build_services(read_connection, edit_connection)

            app = ConsoleApp(services.auth, services.catalog, services.purchase, services.admin)
            app.run()

    except DatabaseConnectionError as e:
        logger.error("Startup failed: %s", e)
        print(f"Database connection error: {e}")
    except Exception:
        logger.exception("Unexpected error")
        print("An unexpected error occurred. Details have been recorded in the log.")
    finally:
        logger.info("Application stopped")


if __name__ == "__main__":
    main()
