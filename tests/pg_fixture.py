import os
from unittest.mock import patch
from uuid import uuid4
import psycopg


def isolate(test):
    base = os.getenv("TEST_POSTGRES_URL")
    if not base:
        test.skipTest("requires TEST_POSTGRES_URL")
    schema = "test_loom_" + uuid4().hex
    test.enterContext(patch.dict(os.environ, RESEARCH_DATABASE_URL=base))
    test.enterContext(patch("project_schema.SCHEMA", schema))

    def cleanup():
        with psycopg.connect(base) as db:
            db.execute("DROP SCHEMA IF EXISTS "+schema+" CASCADE")
    test.addCleanup(cleanup)
