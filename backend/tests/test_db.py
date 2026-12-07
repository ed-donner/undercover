from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from backend import db


def test_a_connection_works_from_another_thread(client):
    # FastAPI can open a request's connection on one worker thread and use it on
    # another, which happens under concurrent requests, such as parallel tool calls.
    with closing(db.connect()) as connection, ThreadPoolExecutor(1) as pool:
        rows = pool.submit(connection.execute, "SELECT COUNT(*) FROM claims").result()
        assert rows.fetchone()[0] == 25
