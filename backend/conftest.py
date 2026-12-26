"""Keep tests away from the real database/ and uploads/ folders."""

import os
import tempfile

# Must be set before anything imports the app
_folder = tempfile.TemporaryDirectory(prefix="jeevanqr-tests-", ignore_cleanup_errors=True)
os.environ["DATA_DIR"] = _folder.name
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
