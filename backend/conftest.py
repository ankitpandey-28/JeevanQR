"""Keep tests away from the real database/ and uploads/ folders."""

import os
import tempfile

# Must be set before anything imports the app
_folder = tempfile.TemporaryDirectory(prefix="jeevanqr-tests-", ignore_cleanup_errors=True)
os.environ["DATA_DIR"] = _folder.name
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
# Empty beats a real address in backend/.env: tests must never reach real data
for _name in ("DATABASE_URL", "DATABASE_URL_UNPOOLED", "CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"):
    os.environ[_name] = ""
