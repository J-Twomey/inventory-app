import logging
from http import HTTPStatus


class StaticFileFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn.access args: (client_addr, method, path, http_version, status_code)
        match record.args:
            case (_, _, str(path), _, int(status)):
                return not path.startswith('/static/') or status >= HTTPStatus.BAD_REQUEST
            case _:
                return True
