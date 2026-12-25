"""In-process dispatch of an already reserved claim to the shared agent."""

import logging
import sqlite3
from collections.abc import Callable
from uuid import uuid4

from fastapi import BackgroundTasks
from langchain_core.language_models import BaseChatModel

from agent.main import failure_description, model, run_reserved
from backend.models import ActivityInput, ProcessAccepted, Start
from backend.store import Store
from backend.workflow import ConflictError, Workflow, require

ModelFactory = Callable[[str], BaseChatModel]
logger = logging.getLogger(__name__)


class ProcessingUnavailableError(Exception):
    """Processing could not be configured or scheduled."""


def configured_model(_claim_id: str) -> BaseChatModel:
    return model()


def record_failure(
    store: Store, claim_id: str, thread_id: str, error: Exception
) -> None:
    try:
        Workflow(store).add_activity(
            claim_id,
            ActivityInput(
                thread_id=thread_id,
                kind="run_failure",
                summary=(
                    f"Agent run failed ({failure_description(error)}); "
                    "investigate before continuing."
                ),
            ),
        )
    except ConflictError:
        pass
    except sqlite3.Error as persistence_error:
        logger.error(
            "Could not record failure for %s (%s)",
            claim_id,
            type(persistence_error).__name__,
        )


class ClaimProcessor:
    def __init__(self, model_factory: ModelFactory):
        self.model_factory = model_factory

    def accept(
        self, claim_id: str, store: Store, background: BackgroundTasks
    ) -> ProcessAccepted:
        claim = store.claim(claim_id)
        require(claim.state == "waiting", "Claim is not waiting")
        try:
            llm = self.model_factory(claim_id)
        except (KeyError, ValueError) as error:
            raise ProcessingUnavailableError(
                "Agent configuration is unavailable. "
                "Check the backend's model settings."
            ) from error
        thread_id = str(uuid4())
        Workflow(store).start(claim_id, Start(thread_id=thread_id))
        try:
            background.add_task(self.run, store, claim_id, thread_id, llm)
        except Exception as error:
            record_failure(store, claim_id, thread_id, error)
            raise ProcessingUnavailableError(
                "Agent execution could not be scheduled. Inspect claim activity."
            ) from error
        return ProcessAccepted(
            claim_id=claim_id, thread_id=thread_id, state="in_progress"
        )

    @staticmethod
    def run(store: Store, claim_id: str, thread_id: str, llm: BaseChatModel) -> None:
        try:
            run_reserved(claim_id, thread_id, llm)
        except Exception as error:
            record_failure(store, claim_id, thread_id, error)
