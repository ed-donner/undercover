"""Run the UnderCover backend with its local environment loaded."""

import uvicorn
from dotenv import load_dotenv


def main() -> None:
    """Load local settings and serve the backend with reload enabled."""
    load_dotenv(override=True)
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)


if __name__ == "__main__":
    main()
