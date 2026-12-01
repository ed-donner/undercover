"""The detective: chooses the sections of the wording and the manual a claim needs.

One model call per claim. Every section goes in the system prompt, which is the
same for every claim, so the provider can cache it; the claim's file is the user
message; the reply is section ids only, so it costs few output tokens.
"""

import json
import re
from typing import Any, cast

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import Runnable

SECTION_ID = re.compile(r"\b[WM]\d+(?:\.\d+)?\b")


def library(sections: list[dict[str, Any]]) -> str:
    """Set out every section, each headed by its id, for the system prompt."""
    return "\n\n".join(
        f"[{s['section_id']}] {s['document']}, {s['title']}\n{s['text']}"
        for s in sections
    )


def choose(
    llm: Runnable[Any, Any],
    instructions: str,
    sections: list[dict[str, Any]],
    file: dict[str, Any],
) -> tuple[list[str], AIMessage]:
    """Ask the detective for the sections a claim needs; return them and the reply.

    Ids that are not sections are dropped, and each id appears once, in the
    order the detective gave them.
    """
    known = {s["section_id"] for s in sections}
    claim = {key: value for key, value in file.items() if key != "contents"}
    reply = cast(
        AIMessage,
        llm.invoke(
            [
                SystemMessage(
                    f"{instructions}\n\n# The sections\n\n{library(sections)}"
                ),
                HumanMessage(f"The claim's file:\n{json.dumps(claim)}"),
            ]
        ),
    )
    found = SECTION_ID.findall(str(reply.text))
    return list(dict.fromkeys(s for s in found if s in known)), reply
