"""Every test runs offline, on the sample data, with output in a temporary folder."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "weekly")]

# Set before any project import: paths and the .env loader read the environment once.
# Empty values also stop a developer's own .env from switching a live connector on.
os.environ["AEO_OUT"] = tempfile.mkdtemp(prefix="aeo-tests-")
for name in ("AEO_LIVE_SOURCES", "AEO_AS_OF", "AEO_DB_URL", "AEO_REPLACE_PLAN", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "AUTHOR_BACKEND",
             "AUTHOR_MODEL", "SIGNAL_WINDOW_DAYS", "REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USER_AGENT"):
    os.environ[name] = ""


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import socket

    def refuse(*_args, **_kwargs):
        raise AssertionError("a test tried to use the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)


def signal(content, source="forums", kind="forum_question", day="2025-05-30", **meta):
    return {"signal_id": f"{source}:{content}", "signal_type": kind, "content": content, "source_type": "x",
            "source_name": source, "date": day, "url": None, "weight": meta.pop("weight", 1), "metadata": meta}


class FakeGemini:
    """Stands in for the Gemini client. Answers in order; an exception in the list is raised."""

    def __init__(self, *answers):
        self.answers, self.prompts, self.models = list(answers), [], self

    def generate_content(self, model, contents, config=None):
        self.prompts.append(contents)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return type("Response", (), {"text": answer})()
