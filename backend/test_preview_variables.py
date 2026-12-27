"""scripts/set-preview-variables.py against a fake Vercel. Nothing here reaches the internet or a real settings file.

Each test copies the script into an invented project. PATH holds only the fake, so the real command line cannot be found.
"""

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "set-preview-variables.py"
TEST, LIVE = "ep-invented-test-a1", "ep-invented-live-b2"
REGION = "c-7.ap-southeast-1.aws.neon.tech"
TEST_ID, LIVE_ID = "br-invented-test-a1", "br-invented-live-b2"
MARKS = {"TEST_BRANCH": TEST_ID, "PRODUCTION_BRANCH": LIVE_ID, "TEST_SERVER": TEST}  # the real ones are replaced in the copy
SECRETS = ["invented-test-pw", "invented-live-pw", "invented-api-key", "invented-api-secret", "invented-token-secret", TEST, LIVE]

FAKE = r'''
import json, os, subprocess, sys, time
from pathlib import Path
home = Path(__file__).parent
state = json.loads((home / "state.json").read_text())
args = sys.argv[1:]
value = sys.stdin.read()
with open(home / "calls.jsonl", "a") as log:
    log.write(json.dumps({"args": args, "value": value, "files": os.listdir("."), "cwd": os.getcwd(),
                          "env": {k: v for k, v in os.environ.items() if k.startswith(("VERCEL_", "NOW_"))}}) + "\n")
if args[0] == state.get("hang"):
    time.sleep(25)
if state.get("leaves_a_process"):  # as Vercel's telemetry does: it stays in the folder after the command has ended
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
if args[0] == "whoami":
    sys.exit(0 if state["signed_in"] else 1)
if args[0] == "api":
    path = args[1]
    answer = state["project"] if path.startswith("/v9/") else state["team"] if path.startswith("/v2/") else state["env"]
    print(answer if isinstance(answer, str) else json.dumps(answer))
    sys.exit(0)
if args[:2] == ["env", "add"]:
    if args[2] == state.get("refuse"):
        print("refused, value was " + value)
        print("refused, value was " + value, file=sys.stderr)
        sys.exit(1)
    state["env"]["envs"].append({"id": args[2], "key": args[2], "target": state.get("saves_as", [args[3]]), "gitBranch": args[4], "type": "sensitive"})
    if state.get("also_changes"):
        state["env"]["envs"][0]["updatedAt"] = 2
    (home / "state.json").write_text(json.dumps(state))
    sys.exit(0)
sys.exit(9)
'''


def address(server, password, pooled, options="?sslmode=require&channel_binding=require", region=REGION):
    return f"postgresql://invented_user:{password}@{server}{'-pooler' if pooled else ''}.{region}/neondb{options}"


def settings(server, password, branch, **more):
    values = {"DATABASE_URL": address(server, password, True), "DATABASE_URL_UNPOOLED": address(server, password, False),
              "NEON_BRANCH_ID": branch} | more
    return "".join(f'{k}="{v}"\n' for k, v in values.items() if v is not None)


CLOUDINARY = {"CLOUDINARY_CLOUD_NAME": "dxnr97voo", "CLOUDINARY_API_KEY": "invented-api-key",
              "CLOUDINARY_API_SECRET": "invented-api-secret"}


class Project:
    def __init__(self, folder: Path):
        self.root, self.bin = folder / "project", folder / "bin"
        for part in (self.root / "scripts", self.root / "backend", self.bin):
            part.mkdir(parents=True)
        code = SCRIPT.read_text(encoding="utf-8")
        assert code.count("SECONDS = 60") == 1
        code = code.replace("SECONDS = 60", "SECONDS = 4")
        for name, value in MARKS.items():
            code, found = re.subn(rf'(?m)^{name} = "[0-9a-f]{{64}}"$', f'{name} = "{hashlib.sha256(value.encode()).hexdigest()}"', code)
            assert found == 1, name
        (self.root / "scripts" / SCRIPT.name).write_text(code, encoding="utf-8")
        self.test = settings(TEST, "invented-test-pw", TEST_ID)
        self.live = settings(LIVE, "invented-live-pw", LIVE_ID)
        (self.bin / "fake.py").write_text(FAKE)
        if os.name == "nt":
            (self.bin / "vercel.cmd").write_text(f'@"{sys.executable}" "%~dp0fake.py" %*\n')
        else:
            (self.bin / "vercel").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{self.bin / "fake.py"}" "$@"\n')
            (self.bin / "vercel").chmod(0o755)
        self.state = {
            "signed_in": True, "team": {"slug": "ankitpandey-28s-projects"}, "env": {"envs": []},
            "project": {"id": "prj_invented", "accountId": "team_invented", "name": "jeevan-qr-5tb1",
                        "link": {"type": "github", "org": "ankitpandey-28", "repo": "JeevanQR", "productionBranch": "main"}},
        }

    def run(self, answer="yes\n", **environment):
        env_file, local = self.root / "backend" / ".env", self.root / ".env.local"
        for path, text in ((env_file, self.test), (local, self.live)):
            if text is not None:
                path.write_bytes(text.encode())
        (self.bin / "state.json").write_text(json.dumps(self.state))
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        clean = {k: v for k, v in os.environ.items() if not k.upper().startswith(("VERCEL_", "NOW_")) and k.upper() != "PATH"}
        done = subprocess.run([sys.executable, "-B", str(self.root / "scripts" / SCRIPT.name)], input=answer, text=True,
                              capture_output=True, cwd=self.root, env=clean | {"PATH": str(self.bin)} | environment)
        # True for every run, whatever happened: no file changed, and nothing secret was shown
        assert {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()} == before
        self.output = done.stdout + done.stderr
        assert not [s for s in SECRETS if s in self.output]
        assert "Traceback" not in self.output
        log = self.bin / "calls.jsonl"
        self.calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        for call in self.calls:
            args = call["args"]
            assert args[0] in ("whoami", "api") or args[:2] == ["env", "add"], args
            assert args[0] != "api" or args[2:5] == ["--method", "GET", "--raw"]
            assert not {"--force", "--yes", "-y", "link", "production", "development"} & set(args)
            assert args[-2:] == ["--scope", "ankitpandey-28s-projects"]
            assert not [s for s in SECRETS if s in " ".join(args)]
            assert call["files"] == [] and not Path(call["cwd"]).exists()
            assert "invented-live-pw" not in call["value"] and LIVE not in call["value"]
        self.added = {c["args"][2]: c for c in self.calls if c["args"][0] == "env"}
        assert "TOKEN_SECRET" not in self.added
        return done.returncode

    def stops(self, reason, **more):
        assert self.run(**more) == 1
        assert "STOPPED" in self.output and reason in self.output, self.output
        assert not self.added


def test_this_public_repository_names_no_neon_branch_or_server():
    assert not re.search(r"\b(br|ep)-[a-z]+-[a-z]+-[a-z0-9]{6,}", SCRIPT.read_text(encoding="utf-8"))


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path)


def test_sends_only_the_two_test_addresses_to_the_preview_branch(project):
    assert project.run() == 0, project.output
    assert list(project.added) == ["DATABASE_URL", "DATABASE_URL_UNPOOLED"]
    for name, call in project.added.items():
        assert call["args"][:6] == ["env", "add", name, "preview", "neon-setup", "--sensitive"]
        assert call["value"] == address(TEST, "invented-test-pw", name == "DATABASE_URL")
        assert call["env"] == {"VERCEL_ORG_ID": "team_invented", "VERCEL_PROJECT_ID": "prj_invented",
                               "VERCEL_TELEMETRY_DISABLED": "1"}
    assert "DONE: 2 variables" in project.output


def test_cloudinary_is_sent_if_complete_and_token_secret_never(project):
    project.test = settings(TEST, "invented-test-pw", TEST_ID, TOKEN_SECRET="invented-token-secret", **CLOUDINARY)
    assert project.run() == 0, project.output
    assert list(project.added) == ["DATABASE_URL", "DATABASE_URL_UNPOOLED", *CLOUDINARY]


@pytest.mark.parametrize("answer", ["", "\n", "no\n", "y\n", "YES\n"])
def test_nothing_is_sent_without_yes(project, answer):
    project.stops("", answer=answer)
    assert "Type yes" in project.output


def test_settings_on_the_computer_cannot_redirect_it(project):
    assert project.run(VERCEL_ORG_ID="team_other", VERCEL_PROJECT_ID="prj_other", VERCEL_TOKEN="other") == 0
    assert "other" not in json.dumps([c["env"] for c in project.calls])


OTHER = "ep-invented-other-c3"
BAD_SETTINGS = {
    "wrong label": (settings(TEST, "invented-test-pw", LIVE_ID), "not on the Neon test branch"),
    "production under the test label": (settings(LIVE, "invented-live-pw", TEST_ID), "PRODUCTION database"),
    "another server": (settings(OTHER, "invented-test-pw", TEST_ID), "not the Singapore test database"),
    "same password as production": (settings(TEST, "invented-live-pw", TEST_ID), "same password as PRODUCTION"),
    "one address of production": (settings(TEST, "invented-test-pw", TEST_ID, DATABASE_URL_UNPOOLED=address(LIVE, "invented-live-pw", False)), "PRODUCTION database"),
    "different passwords": (settings(TEST, "invented-test-pw", TEST_ID, DATABASE_URL_UNPOOLED=address(TEST, "x", False)), "do not belong together"),
    "another region": (settings(TEST, "invented-test-pw", TEST_ID, DATABASE_URL=address(TEST, "invented-test-pw", True, region="us-east-2.aws.neon.tech")), "not the Singapore"),
    "swapped": (settings(TEST, "invented-test-pw", TEST_ID, DATABASE_URL=address(TEST, "invented-test-pw", False)), "must be the pooled"),
    "hidden host": (settings(TEST, "invented-test-pw", TEST_ID, DATABASE_URL=address(TEST, "invented-test-pw", True, f"?host={LIVE}")), "not expected"),
    "missing address": (settings(TEST, "invented-test-pw", TEST_ID, DATABASE_URL=None), "missing or not a complete"),
    "duplicate name": (settings(TEST, "invented-test-pw", TEST_ID) + 'DATABASE_URL="x"\n', "more than once"),
    "unclear line": (settings(TEST, "invented-test-pw", TEST_ID) + "invented-test-pw\n", "line 4, cannot be read"),
    "part of Cloudinary": (settings(TEST, "invented-test-pw", TEST_ID, CLOUDINARY_API_KEY="invented-api-key"), "Only some"),
    "other Cloudinary account": (settings(TEST, "invented-test-pw", TEST_ID, **CLOUDINARY | {"CLOUDINARY_CLOUD_NAME": "n5vwxjef"}), "is not dxnr97voo"),
    "no file": (None, "backend/.env is missing"),
}


@pytest.mark.parametrize("case", BAD_SETTINGS)
def test_unclear_settings_stop_before_vercel_is_started(project, case):
    project.test, reason = BAD_SETTINGS[case]
    project.stops(reason)
    assert not project.calls


@pytest.mark.parametrize("live", [None, settings(LIVE, "invented-live-pw", TEST_ID), "NEON_BRANCH_ID=" + LIVE_ID])
def test_without_a_production_address_to_compare_it_stops(project, live):
    project.live = live
    project.stops(".env.local")
    assert not project.calls


@pytest.mark.parametrize("change, reason", [
    ({"name": "jeevanqr"}, "was not found"),
    ({"id": None}, "was not found"),
    ({"accountId": "someone"}, "was not found"),
    ({"link": None}, "not connected to"),
    ({"link": {"type": "github", "org": "someone", "repo": "JeevanQR", "productionBranch": "main"}}, "not connected to"),
    ({"link": {"type": "github", "org": "ankitpandey-28", "repo": "JeevanQR", "productionBranch": "neon-setup"}}, "production branch"),
])
def test_wrong_project_stops(project, change, reason):
    project.state["project"] |= change
    project.stops(reason)


@pytest.mark.parametrize("change, reason", [
    ({"signed_in": False}, "vercel login"),
    ({"team": {"slug": "another-team"}}, "does not belong to the team"),
    ({"project": {"error": {"code": "not_found", "message": "invented-test-pw"}}}, "answered with an error"),
    ({"project": "not json"}, "could not be understood"),
    ({"env": {}}, "not complete"),
    ({"env": {"envs": [], "pagination": {"next": 5}}}, "not complete"),
])
def test_unclear_answers_stop(project, change, reason):
    project.state |= change
    project.stops(reason)


@pytest.mark.parametrize("target", [["production"], ["preview"], ["development"], "preview"])
def test_an_existing_variable_is_never_overwritten(project, target):
    project.state["env"]["envs"] = [{"id": "1", "key": "DATABASE_URL", "target": target}]
    project.stops("Already in Vercel: DATABASE_URL.")


def test_a_refusal_halfway_is_reported_without_the_value(project):
    project.state["refuse"] = "DATABASE_URL_UNPOOLED"
    assert project.run() == 1
    assert "NOT COMPLETE. Sent: DATABASE_URL." in project.output and "DONE" not in project.output


@pytest.mark.parametrize("change", [{"saves_as": ["production", "preview"]}, {"also_changes": True}])
def test_a_wrong_result_is_noticed(project, change):
    project.state |= change
    project.state["env"]["envs"] = [{"id": "1", "key": "OTHER", "target": ["production"], "updatedAt": 1}]
    assert project.run() == 1
    assert "NOT COMPLETE" in project.output and "DONE" not in project.output


def test_a_silent_vercel_is_stopped(project):
    project.state["hang"] = "whoami"
    start = time.monotonic()
    project.stops("no answer from Vercel within 4 seconds")
    assert time.monotonic() - start < 15


def test_without_the_command_line_it_stops(project):
    for name in ("vercel", "vercel.cmd"):
        (project.bin / name).unlink(missing_ok=True)
    project.stops("not installed")


def test_a_process_that_stays_in_the_folder_does_not_break_it(project):
    project.state["leaves_a_process"] = True
    assert project.run() == 0, project.output  # run() also checks that the folder is gone
    assert "DONE: 2 variables" in project.output and "Note:" not in project.output


@pytest.fixture
def script(monkeypatch):
    spec = importlib.util.spec_from_file_location("set_preview_variables", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    return module


def locked(times):
    """os.rmdir as on Windows while another program uses the folder (WinError 32)."""
    real, tries = os.rmdir, []

    def rmdir(path):
        tries.append(path)
        if len(tries) <= times:
            raise PermissionError(13, "The process cannot access the file because it is being used by another process", path)
        real(path)
    return rmdir, tries


def test_a_locked_folder_is_removed_as_soon_as_it_is_free(script, monkeypatch, tmp_path, capsys):
    folder = tmp_path / "work"
    folder.mkdir()
    rmdir, tries = locked(3)
    monkeypatch.setattr(script.os, "rmdir", rmdir)
    script.remove(str(folder))
    assert len(tries) == 4 and not folder.exists() and capsys.readouterr().out == ""


@pytest.mark.parametrize("refused, code, said", [(False, 0, "DONE: 2 variables"), (True, 1, "STOPPED: Sign-in: refused")])
def test_a_folder_that_stays_locked_never_hides_the_result(script, monkeypatch, tmp_path, capsys, refused, code, said):
    class FakeVercel:
        def __init__(self, folder):
            self.records = []

        def run(self, what, *arguments, value="", **extra):
            if refused:
                raise script.Stop("Sign-in: refused")
            if arguments[0] == "env":
                self.records.append({"key": arguments[2], "target": ["preview"], "gitBranch": "neon-setup", "type": "sensitive"})

        def project(self):
            return "prj_invented", "team_invented"

        def variables(self, project):
            return list(self.records)

    (tmp_path / ".env.local").write_text("invented")
    rmdir, tries = locked(1000)
    monkeypatch.setattr(script, "ROOT", tmp_path)
    monkeypatch.setattr(script, "Vercel", FakeVercel)
    monkeypatch.setattr(script, "read_settings", lambda path: {})
    monkeypatch.setattr(script, "check_settings", lambda test, live: {"DATABASE_URL": "a", "DATABASE_URL_UNPOOLED": "b"})
    monkeypatch.setattr(script.tempfile, "mkdtemp", lambda prefix: str(tmp_path / "work"))
    monkeypatch.setattr("builtins.input", lambda question: "yes")
    monkeypatch.setattr(script.os, "rmdir", rmdir)
    (tmp_path / "work").mkdir()
    assert script.main() == code
    output = capsys.readouterr().out
    assert said in output and "Note: the temporary folder" in output and len(tries) == 20


def test_a_folder_with_something_in_it_is_left_alone(script, tmp_path, capsys):
    (tmp_path / "somebody.txt").write_text("keep")
    script.remove(str(tmp_path))
    assert (tmp_path / "somebody.txt").read_text() == "keep" and "Note:" in capsys.readouterr().out
