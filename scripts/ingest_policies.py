"""Build the policy index from the checked-in fictional corpus."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import knowledge  # noqa: E402


if __name__ == "__main__":
    knowledge.ingest()
    print(
        json.dumps({"version": knowledge.version(), "documents": knowledge.documents()}, indent=2)
    )
