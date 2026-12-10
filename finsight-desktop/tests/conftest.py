import os
import tempfile
from pathlib import Path

# Keep unit tests isolated from the user's live database/finsight.db
_TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="finsight_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_DIR / 'test_finsight.db'}"
