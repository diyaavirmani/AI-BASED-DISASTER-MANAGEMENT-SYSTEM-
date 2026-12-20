"""Shared test setup.

The database engine is created when src.database.connection is first
imported, so DATABASE_URL must point at a throwaway file before any test
module imports the app.
"""

import os
import tempfile

_tmp_dir = tempfile.mkdtemp(prefix="disasterai-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_tmp_dir, 'test.db')}"
