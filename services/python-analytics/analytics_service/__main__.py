import os
from wsgiref.simple_server import make_server
from .api import application


def main():
    host = os.environ.get("ANALYTICS_HOST", "127.0.0.1")
    port = int(os.environ.get("ANALYTICS_PORT", "8001"))
    # Development server only; choose a production WSGI server before deployment.
    with make_server(host, port, application) as server:
        print(f"Python analytics skeleton: http://{host}:{port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
