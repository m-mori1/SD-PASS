from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.wrappers import Response

from app import app as flask_app


def not_found(environ, start_response):
    return Response("Not Found", status=404)(environ, start_response)


# Entry point for IIS FastCGI via wfastcgi.py
application = DispatcherMiddleware(
    not_found,
    {"/process_approval": flask_app},
)
