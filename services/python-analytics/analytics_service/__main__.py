import logging
from socketserver import ThreadingMixIn
from wsgiref.simple_server import make_server, WSGIServer, WSGIRequestHandler, ServerHandler

from .api import application
from .correlation import RequestIdLogFilter
from .settings import get_settings


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    """Keep health/catalog requests responsive while an analysis is in flight."""
    daemon_threads = True


class ThreadedWSGIRequestHandler(WSGIRequestHandler):
    def handle(self):
        # Same request parsing/limits as the standard handler, with an accurate
        # wsgi.multithread flag for the concurrent server.
        self.raw_requestline = self.rfile.readline(65537)
        if len(self.raw_requestline) > 65536:
            self.requestline = self.request_version = self.command = ''
            self.send_error(414)
            return
        if not self.parse_request():
            return
        handler = ServerHandler(self.rfile, self.wfile, self.get_stderr(),
                                self.get_environ(), multithread=True)
        handler.request_handler = self
        handler.run(self.server.get_app())


def make_analytics_server(host, port, app=application):
    return make_server(host, port, app, server_class=ThreadedWSGIServer,
                       handler_class=ThreadedWSGIRequestHandler)


def main():
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(levelname)s [requestId=%(request_id)s] %(name)s %(message)s")
    for handler in logging.getLogger().handlers:
        handler.addFilter(RequestIdLogFilter())
    # Development server only; choose a production WSGI server before deployment.
    with make_analytics_server(settings.host, settings.port) as server:
        logging.getLogger(__name__).info("Python analytics (%s): http://%s:%s", settings.mode, settings.host, settings.port)
        server.serve_forever()


if __name__ == "__main__":
    main()
