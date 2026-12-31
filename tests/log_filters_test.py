import logging

import pytest

from src.log_filters import StaticFileFilter


@pytest.mark.parametrize(
    ('path', 'status', 'expected'),
    [
        pytest.param('/static/img/a.png', 200, False, id='static_ok'),
        pytest.param('/static/img/a.png', 304, False, id='static_not_modified'),
        pytest.param('/static/img/a.png', 404, True, id='static_not_found'),
        pytest.param('/items', 200, True, id='page'),
    ],
)
def test_static_file_filter(path: str, status: int, expected: bool) -> None:
    record = logging.LogRecord(
        name='uvicorn.access',
        level=logging.INFO,
        pathname='',
        lineno=0,
        msg='%s - "%s %s HTTP/%s" %d',
        args=('127.0.0.1:55300', 'GET', path, '1.1', status),
        exc_info=None,
    )
    assert StaticFileFilter().filter(record) is expected
