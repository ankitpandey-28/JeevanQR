"""Try protected photos against the real Cloudinary account, with one invented picture that is deleted again."""

import io
import json
import secrets
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.config import settings
from app.services import cloudinary_service as cloudinary
from PIL import Image


def picture(kind: str = "JPEG", color: str = "gray") -> bytes:
    file = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(file, kind)
    return file.getvalue()


def send(form: dict, contents: bytes) -> tuple[int, dict]:
    """Upload as the browser does it."""
    line = secrets.token_hex(16)
    parts = [f'--{line}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode() for name, value in form["fields"].items()]
    parts.append(f'--{line}\r\nContent-Disposition: form-data; name="file"; filename="emergency.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode())
    body = b"".join(parts) + contents + f"\r\n--{line}--\r\n".encode()
    try:
        with urlopen(Request(form["url"], data=body, headers={"Content-Type": f"multipart/form-data; boundary={line}"}), timeout=20) as answer:
            return answer.status, json.load(answer)
    except HTTPError as err:
        return err.code, {}


def opens(url: str) -> bool:
    try:
        with urlopen(url, timeout=10) as answer:
            return answer.status == 200
    except HTTPError:
        return False


def run() -> list[tuple[str, bool]]:
    """Every check with its result. Leaves nothing behind if deletion works."""
    results, photo, other = [], f"jeevanqr/check-{secrets.token_hex(8)}", f"jeevanqr/check-{secrets.token_hex(8)}"
    form = cloudinary.sign_upload(photo)
    try:
        status, answer = send(form, picture())
        results.append(("a signed photo is accepted as protected", status == 200 and answer.get("type") == "authenticated" and answer.get("public_id") == photo))
        if not results[0][1]:
            return results
        before = cloudinary.fetch_protected(photo)
        results.append(("this server can read it", before is not None))
        plain = f"https://res.cloudinary.com/{settings.CLOUDINARY_CLOUD_NAME}/image"
        results.append(("nobody can open it without a signature", not any(opens(f"{plain}/{kind}/{photo}.jpg") for kind in ("authenticated", "upload"))))
        status, again = send(form, picture(color="red"))
        results.append(("the same permission cannot replace it", status != 200 or again.get("etag") == answer.get("etag")))
        changed = {**form, "fields": {**form["fields"], "public_id": other}}
        results.append(("a changed permission is refused", send(changed, picture())[0] in (400, 401)))
        results.append(("a PNG named .jpg is refused", send(cloudinary.sign_upload(other), picture("PNG"))[0] == 400))
        results.append(("deleting it is confirmed", cloudinary.delete_photo(photo, protected=True)))
        for _ in range(10):  # Copies in the delivery network go a little later
            gone = cloudinary.fetch_protected(photo) is None
            if gone:
                break
            time.sleep(3)
        results.append(("after that nobody can read it", gone))
        return results
    finally:
        for name in (photo, other):
            cloudinary.delete_photo(name, protected=True)
