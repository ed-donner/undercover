"""Work the claims queue: uv run -m agent, or one claim: uv run -m agent CLM-1001"""

import sys

from agent.main import waiting_claims, work_queue

work_queue(sys.argv[1:] or waiting_claims())
