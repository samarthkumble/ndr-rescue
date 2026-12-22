import os

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5544/ndr_test")
os.environ["EVAL_HOOKS"] = "1"
os.environ["GEMINI_API_KEY"] = ""

import pytest

from app import db


@pytest.fixture(scope="session", autouse=True)
def database():
    db.init()
    yield
    db.pool().close()


@pytest.fixture(autouse=True)
def clean():
    db.run("truncate conversations, messages, events, writes, opt_outs, tms_calls, ndrs, tenants, llm_calls, brands, settings, simulations cascade")
