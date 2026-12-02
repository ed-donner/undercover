"""Serve the backend on an isolated port until the browser fixture closes stdin."""

import argparse
import sys
from threading import Thread

import uvicorn


def main() -> None:
    """Start a real Uvicorn server that can be restarted by the browser tests."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    server = uvicorn.Server(
        uvicorn.Config("backend.main:app", host="127.0.0.1", port=args.port)
    )

    def watch_stdin() -> None:
        sys.stdin.buffer.read(1)
        server.should_exit = True

    Thread(target=watch_stdin, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
