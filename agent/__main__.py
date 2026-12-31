"""Run the UnderCover claims agent from the command line."""

from importlib import import_module

from dotenv import load_dotenv


def start() -> None:
    """Load local settings before importing the CLI and starting a run."""
    load_dotenv(override=True)
    import_module("agent.main").main()


start()
