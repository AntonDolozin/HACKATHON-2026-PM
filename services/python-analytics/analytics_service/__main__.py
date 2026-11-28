import logging
from wsgiref.simple_server import make_server

from .api import application
from .correlation import RequestIdLogFilter
from .settings import get_settings


def main():
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(levelname)s [requestId=%(request_id)s] %(name)s %(message)s")
    for handler in logging.getLogger().handlers:
        handler.addFilter(RequestIdLogFilter())
    # Development server only; choose a production WSGI server before deployment.
    with make_server(settings.host, settings.port, application) as server:
        logging.getLogger(__name__).info("Python analytics (%s): http://%s:%s", settings.mode, settings.host, settings.port)
        server.serve_forever()


if __name__ == "__main__":
    main()
