"""Check a Vercel preview from outside, with invented data only.

  python check_preview.py https://jeevan-qr-5tb1-git-neon-setup-....vercel.app

Run it from the backend folder, with backend/.env on the TEST branch. It first makes sure
that the preview uses that same database, and writes nothing if it does not.
If the preview is protected, put Vercel's "Protection Bypass for Automation" secret
in VERCEL_AUTOMATION_BYPASS_SECRET.
"""

import base64
import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from app.config import settings
from app.db.engine import database_mark
from app.services.cloudinary_check import opens, picture, send

LIVE = {"jeevan-qr-5tb1.vercel.app", "jeevanqr.vercel.app", "jeevan-qr-main.vercel.app"}
PERSON = {
    "fullName": "Invented Preview Test", "bloodGroup": "O+",
    "emergencyContacts": [{"name": "Contact One", "phone": "9876543210"}],
    "governmentHelplines": [{"name": "Emergency", "number": "112"}],
}
failed = blocked = 0


def show(what: str, ok: bool | None, detail: object = "") -> bool:
    global failed, blocked
    failed += ok is False
    blocked += ok is None
    print(f"{'BLOCKED' if ok is None else 'PASS' if ok else 'FAIL':8} {what} {detail}".rstrip(), flush=True)
    return bool(ok)


def main(site: str) -> int:
    host = urlsplit(site).hostname or ""
    if host in LIVE or settings.VERCEL_PROJECT_PRODUCTION_URL == host:
        print("FAIL: this is the live site. Give the address of a preview.")
        return 1
    secret = os.environ.get("VERCEL_AUTOMATION_BYPASS_SECRET")

    def call(method, path, body=None, **headers):
        if secret:
            headers["x-vercel-protection-bypass"] = secret
        request = Request(site.rstrip("/") + path, method=method, data=json.dumps(body).encode() if body else None,
                          headers={"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}})
        start = time.perf_counter()
        try:
            with urlopen(request, timeout=30) as answer:
                status, contents, sent = answer.status, answer.read(), answer.headers
        except HTTPError as err:
            status, contents, sent = err.code, err.read(), err.headers
        try:
            data = json.loads(contents)
        except ValueError:
            data = {}
        return status, data if isinstance(data, dict) else {}, sent, (time.perf_counter() - start) * 1000, contents

    try:
        status, health, headers, first, _ = call("GET", "/api/health")
    except URLError as err:
        print(f"FAIL: the preview cannot be reached ({err.reason})")
        return 1
    if status == 401 or "vercel.com" in headers.get("location", ""):
        show("open the preview", None, "Vercel asks for a login: set VERCEL_AUTOMATION_BYPASS_SECRET")
        return 1
    if not show("health", status == 200 and health.get("storage") == "postgresql", health):
        return 1
    if not show("the preview uses the test database", health.get("database") == database_mark()):
        print("Nothing was written.")
        return 1

    for path in ("/", "/qr.html", "/privacy.html", "/emergency-contacts.html", "/js/scan.js"):
        status, _, headers, _, _ = call("GET", path)
        good = status == 200 and headers.get("x-frame-options") == "DENY" and "frame-ancestors 'none'" in headers.get("content-security-policy", "")
        show(f"page and security headers {path}", good, "" if good else status)
    if urlsplit(site).scheme == "https":
        show("two-year HTTPS rule", "max-age=63072000" in headers.get("strict-transport-security", ""))

    status, user, *_ = call("POST", "/api/register", PERSON)
    if not show("register", status == 200 and str(user.get("token", "")).startswith("v2.")):
        return 1
    token, code = user["token"], {"X_Manage_Key": user["manageKey"]}
    show("the QR holds no personal data", len(token) == 25)
    show("the QR link keeps its code behind #", user["publicUrl"] == f"/scan#{token}" and str(user["qrImageUrl"]).startswith("data:image/png;base64,"))
    status, _, headers, _, contents = call("POST", "/api/scan/qr", {"token": token})
    show("QR picture", status == 200 and contents.startswith(b"\x89PNG"), "" if status == 200 else status)

    times = []
    for _ in range(15):
        status, data, _, took, _ = call("POST", "/api/scan", {"token": token})
        times.append(took)
    show("scan shows the details", status == 200 and data["fullName"] == PERSON["fullName"] and data["verified"] is True)
    show("scan page", call("GET", "/scan")[0] == 200)
    show("a printed QR with the older kind of link", call("GET", f"/scan/{token}")[0] == 200 and call("GET", f"/api/users/{token}/public")[0] == 200)
    with ThreadPoolExecutor(20) as pool:
        many = list(pool.map(lambda _: call("POST", "/api/scan", {"token": token})[0::3], range(60)))
    show("60 scans, 20 at once", {s for s, _ in many} == {200})
    show("location", call("POST", "/api/scan/location", {"token": token, "latitude": 28.6, "longitude": 77.2})[0] == 200)
    show("unknown code refused", call("POST", "/api/scan", {"token": f"v2.{'A' * 22}"})[0] == 404)
    old = base64.urlsafe_b64encode(json.dumps({"n": "Forged", "b": "O+", "e": [{"n": "X", "p": "9876543210"}], "g": [{"n": "P", "p": "100"}], "t": 1}).encode()).decode().rstrip("=")
    status, data, *_ = call("POST", "/api/scan", {"token": old})
    show("an older QR opens, marked as not confirmed", status == 200 and data["verified"] is False)
    show("wrong delete code refused", call("POST", "/api/scan/delete", {"token": token}, X_Manage_Key="wrong")[0] == 403)

    status, ticket, *_ = call("POST", "/api/scan/photos/sign", {"token": token})
    photo = None
    if ticket.get("protected"):
        sent, answer = send(ticket, picture())
        show("protected upload to Cloudinary", sent == 200 and answer.get("type") == "authenticated")
        photo = f"/api/photos/{ticket['viewPath'].rsplit('/', 1)[-1]}/image"
        status, _, _, _, contents = call("GET", photo)
        show("the photo opens through this site", status == 200 and contents.startswith(b"\xff\xd8\xff"))
        show("the photo does not open at Cloudinary", not opens(f"{ticket['url'].replace('api.cloudinary.com/v1_1', 'res.cloudinary.com').replace('/upload', '/authenticated')}/{ticket['fields']['public_id']}.jpg"))
    else:
        show("protected photos", None, "the Cloudinary secret is not set on the preview")

    status, data, *_ = call("POST", "/api/scan/delete", {"token": token}, **code)
    show("delete", status == 200 and data.get("photosPending") == 0, "" if status == 200 else status)
    show("scan after deletion", {call("POST", "/api/scan", {"token": token})[0], call("GET", f"/api/users/{token}/public")[0]} == {410})
    if photo:
        show("photo link after deletion", call("GET", photo)[0] == 404)
    fast = sorted(times)
    print(f"First answer {first:.0f} ms. Scan: median {statistics.median(times):.0f} ms, slowest {fast[-1]:.0f} ms. "
          f"With 20 at once: median {statistics.median(t for _, t in many):.0f} ms. Measured from this computer, so its internet is included.")
    print(f"{failed} failed, {blocked} blocked")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
