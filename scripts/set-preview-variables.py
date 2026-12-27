"""Copy the TEST settings from backend/.env to the Vercel previews of the branch neon-setup.

Sign in first: vercel login. Then, in a normal terminal window:

  python scripts/set-preview-variables.py               the database, and Cloudinary if it is in the file
  python scripts/set-preview-variables.py --cloudinary  only the three Cloudinary values, next to the database already there

It checks everything first, shows what it would do, and sends only after you type yes.
It never links a folder, overwrites a variable, deploys, or sends TOKEN_SECRET, and it shows no values.
.env.local (production) is read only to make sure that nothing from it is sent.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parent.parent
TEAM, PROJECT, REPOSITORY = "ankitpandey-28s-projects", "jeevan-qr-5tb1", "ankitpandey-28/JeevanQR"
ENVIRONMENT, BRANCH = "preview", "neon-setup"
# SHA-256 marks, because this repository is public: of the ids of the two Neon branches, and of the name of the test
# branch's server. The server itself is checked, not only its label
TEST_BRANCH = "bcf9c655423a06678c7f2f71c2353abcc56c2ef66311ac780df71093a51f78ab"
PRODUCTION_BRANCH = "5eb3eaad1f860df712274d9719f925b9402734fda78b49c2af6250e08f758ea4"
TEST_SERVER = "52e43d6f8c22df1192832420c028f545a66cd05dcbd753888728048454b83b74"
REGION = ".ap-southeast-1.aws.neon.tech"
CLOUD_NAME = "dxnr97voo"
DATABASE = ["DATABASE_URL", "DATABASE_URL_UNPOOLED"]
CLOUDINARY = ["CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"]
SECONDS = 60


def mark(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Stop(Exception):
    """A reason to stop. Its text is shown, so it must never contain a value."""


class NoAnswer(Stop):
    """The same, but Vercel may have done what it was asked."""


def read_settings(path: Path) -> dict[str, str]:
    name = path.relative_to(ROOT).as_posix()
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        raise Stop(f"{name} is missing or cannot be read.") from None
    values = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        found = re.fullmatch(r"""\s*(\w+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'#]*))\s*""", line)
        if not found:
            raise Stop(f"{name}, line {number}, cannot be read safely.")
        if found[1] in values:
            raise Stop(f"{name} has {found[1]} more than once.")
        values[found[1]] = next(v for v in found.groups()[1:] if v is not None)
    return values


def read_address(values: dict[str, str], name: str, file: str):
    """The parts of a Neon address, and the name of its server without -pooler."""
    try:
        address = urlsplit(values.get(name, ""))
        port = address.port
    except ValueError:
        raise Stop(f"{name} in {file} is not a valid address.") from None
    host = address.hostname or ""
    if not (address.scheme in ("postgresql", "postgres") and address.username and address.password
            and re.fullmatch(r"/\w+", address.path) and port in (None, 5432) and not address.fragment):
        raise Stop(f"{name} in {file} is missing or not a complete database address.")
    # Other options, such as host=, could lead the connection somewhere else
    if {key for key, _ in parse_qsl(address.query, keep_blank_values=True)} - {"sslmode", "channel_binding"}:
        raise Stop(f"{name} in {file} has an option that is not expected.")
    return address, host.split(".")[0].removesuffix("-pooler"), host


def looks_invented(value: str) -> bool:
    """A placeholder, such as your_api_secret, 123456789012345 or xxxxx. A real one is random."""
    steps = [ord(b) - ord(a) for a, b in zip(value, value[1:])]
    return bool(re.search("your|secret|example|sample|placeholder|dummy|invented|change_?me", value, re.IGNORECASE)) \
        or len(set(value)) <= 3 or max(map(steps.count, steps)) > len(steps) * 2 / 3


def check_cloudinary(values: dict[str, str]) -> None:
    # Cloudinary publishes no rule. This is the form of this account's own key and secret, which check-cloudinary used
    # successfully, and the one that the secret scanner TruffleHog looks for. If Cloudinary changes it, this only stops
    for name, form, words in (("CLOUDINARY_API_KEY", r"[0-9]{15}", "15 digits"),
                              ("CLOUDINARY_API_SECRET", r"[A-Za-z0-9_-]{27}", "27 letters, digits, - or _")):
        if not re.fullmatch(form, values[name]):
            raise Stop(f"{name} in backend/.env is not {words}.")
        if looks_invented(values[name]):
            raise Stop(f"{name} in backend/.env looks like a placeholder.")


def check_settings(test: dict[str, str], production: dict[str, str]) -> dict[str, str]:
    """The variables to send, or Stop if they are not certainly those of the test database."""
    if mark(test.get("NEON_BRANCH_ID", "")) != TEST_BRANCH:
        raise Stop("backend/.env is not on the Neon test branch.")
    if mark(production.get("NEON_BRANCH_ID", "")) != PRODUCTION_BRANCH:
        raise Stop(".env.local is not on the Neon production branch, so nothing can be compared with it.")
    pairs = [read_address(test, name, "backend/.env") for name in DATABASE]
    live = [read_address(production, name, ".env.local") for name in DATABASE]
    for (_, server, host), name in zip(pairs, DATABASE):
        if server in {s for _, s, _ in live}:
            raise Stop(f"{name} in backend/.env is the PRODUCTION database.")
        if mark(server) != TEST_SERVER or not host.endswith(REGION):
            raise Stop(f"{name} in backend/.env is not the Singapore test database.")
        if ("-pooler." in host) != (name == "DATABASE_URL"):
            raise Stop("DATABASE_URL must be the pooled address and DATABASE_URL_UNPOOLED the direct one.")
    (one, _, _), (two, _, _) = pairs
    if (one.username, one.password, one.path) != (two.username, two.password, two.path):
        raise Stop("The two addresses in backend/.env do not belong together.")
    if one.password in {a.password for a, _, _ in live}:
        raise Stop("The test database has the same password as PRODUCTION. Give the test branch its own password\n"
                   "in Neon first, and put the new addresses in backend/.env.")

    given = [name for name in CLOUDINARY if test.get(name)]
    if given and given != CLOUDINARY:
        raise Stop("Only some of the three Cloudinary values are in backend/.env.")
    if given and test["CLOUDINARY_CLOUD_NAME"] != CLOUD_NAME:
        raise Stop(f"CLOUDINARY_CLOUD_NAME in backend/.env is not {CLOUD_NAME}.")
    if given:
        check_cloudinary(test)
    return {name: test[name] for name in DATABASE + given}


def end(process: subprocess.Popen) -> None:
    """Stop our own Vercel process. On Windows it has a second one below it, which would go on."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    process.kill()
    process.communicate()


def remove(folder: str) -> None:
    """Remove our folder. Windows refuses while a program still uses it: wait, and never let that hide the result.

    rmdir removes only an empty folder, so nothing that somebody else put there can be lost.
    """
    try:
        for attempt in range(20):
            try:
                os.rmdir(folder)
                return
            except FileNotFoundError:
                return
            except OSError:
                if attempt < 19:
                    time.sleep(0.5)
    except KeyboardInterrupt:
        pass  # only the waiting ends: the result is still reported
    print(f"Note: the temporary folder {folder} is still in use or not empty. It holds no secrets from this script; delete it later.")


class Vercel:
    def __init__(self, folder: str):
        self.program = shutil.which("vercel")
        if not self.program:
            raise Stop("The Vercel command line is not installed.")
        self.folder = folder  # empty: no project files can be read or changed from here
        # Settings that could lead to another account, team or project are left out
        self.environment = {k: v for k, v in os.environ.items() if not k.upper().startswith(("VERCEL_", "NOW_"))}
        # Otherwise every command leaves a process behind that keeps the folder in use for some seconds
        self.environment["VERCEL_TELEMETRY_DISABLED"] = "1"

    def run(self, what: str, *arguments: str, value: str = "", **extra: str) -> str:
        try:
            process = subprocess.Popen([self.program, *arguments, "--scope", TEAM], cwd=self.folder, text=True,
                                       encoding="utf-8", errors="replace", env=self.environment | extra,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError:
            raise Stop(f"{what}: the Vercel command line could not be started.") from None
        try:
            output, _ = process.communicate(value, timeout=SECONDS)
        except BaseException as err:
            end(process)
            if isinstance(err, subprocess.TimeoutExpired):
                raise NoAnswer(f"{what}: no answer from Vercel within {SECONDS} seconds.") from None
            raise
        if process.returncode:  # its own text is not shown: it could contain a value
            raise Stop(f"{what}: Vercel refused (exit code {process.returncode}).")
        return output

    def read(self, what: str, path: str) -> dict:
        try:
            answer = json.loads(self.run(what, "api", path, "--method", "GET", "--raw"))
        except ValueError:
            raise Stop(f"{what}: the answer from Vercel could not be understood.") from None
        # The command line ends with 0 even if the server answers with an error
        if not isinstance(answer, dict) or "error" in answer:
            raise Stop(f"{what}: Vercel answered with an error.")
        return answer

    def project(self) -> tuple[str, str]:
        found = self.read("Project", f"/v9/projects/{PROJECT}")
        project, team, link = found.get("id"), found.get("accountId"), found.get("link") or {}
        if found.get("name") != PROJECT or not re.fullmatch(r"prj_\w+", str(project)) or not re.fullmatch(r"team_\w+", str(team)):
            raise Stop(f"The project {PROJECT} was not found.")
        if self.read("Team", f"/v2/teams/{team}").get("slug") != TEAM:
            raise Stop(f"The project does not belong to the team {TEAM}.")
        if link.get("type") != "github" or f"{link.get('org')}/{link.get('repo')}" != REPOSITORY:
            raise Stop(f"The project is not connected to {REPOSITORY} on GitHub.")
        if not link.get("productionBranch") or link["productionBranch"] == BRANCH:
            raise Stop(f"{BRANCH} must not be the production branch of the project.")
        return project, team

    def variables(self, project: str) -> list[dict]:
        answer = self.read("Variables", f"/v10/projects/{project}/env")
        records = answer.get("envs")
        if not isinstance(records, list) or not all(isinstance(r, dict) for r in records) or (answer.get("pagination") or {}).get("next"):
            raise Stop("The list of variables is not complete.")
        return records


def targets(record: dict) -> list[str]:
    target = record.get("target") or []
    return [target] if isinstance(target, str) else list(target)


def as_intended(records: list[dict], name: str) -> bool:
    """There is exactly one with this name, and it is only for the previews of our branch."""
    found = [r for r in records if r.get("key") == name]
    return len(found) == 1 and targets(found[0]) == [ENVIRONMENT] and found[0].get("gitBranch") == BRANCH \
        and found[0].get("type") == "sensitive" and not found[0].get("customEnvironmentIds")


def others(records: list[dict], names) -> list[str]:
    """Everything that must stay as it is, in a form that can be compared."""
    return sorted(json.dumps([r.get(k) for k in ("id", "key", "target", "gitBranch", "type", "updatedAt")])
                  for r in records if r.get("key") not in names)


def certain(vercel: Vercel, project: str, before: list[dict], values: dict[str, str], accepted: list[str], tried: str,
            refused: bool) -> str:
    """What is certain after a failure. It only asks Vercel again: nothing is sent a second time, and nothing is deleted."""
    now = None
    for _ in range(2):
        try:
            now = vercel.variables(project)
            break
        except Stop:
            continue
        except KeyboardInterrupt:
            break
    sent, not_sent, unknown = [], [], []
    for name in values:
        there = any(r.get("key") == name for r in now or [])
        if name not in accepted and name != tried:
            not_sent.append(name)
        elif now is None:
            unknown.append(f"{name} (Vercel could not be asked again)")
        elif name in accepted:
            if as_intended(now, name):
                sent.append(name)
            else:
                unknown.append(f"{name} (accepted, but not there exactly as intended)")
        elif there:
            unknown.append(f"{name} (there now, but it is not certain that this run made it)")
        elif refused:
            not_sent.append(name)
        else:
            unknown.append(f"{name} (not there when asked again, but it may still appear)")
    rest = "not checked" if now is None else "unchanged" if others(before, values) == others(now, values) else "CHANGED, look at it"
    lines = [f"NOT COMPLETE. Sent: {', '.join(sent) or 'none for certain'}."]
    for title, names in (("CONFIRMED SENT", sent), ("CONFIRMED NOT SENT", not_sent), ("UNKNOWN", unknown)):
        lines += [f"  {title:20}{name}" for name in names or ["-"]]
    return "\n".join([*lines, f"  {'Other variables':20}{rest}", "Nothing was sent twice or deleted. Before you try again, look at the project's variables in Vercel.",
                      "Delete there only what is CONFIRMED SENT. For UNKNOWN, first look when and by whom it was made."])


def transfer(values: dict[str, str]) -> None:
    folder = tempfile.mkdtemp(prefix="jeevanqr-vercel-")
    try:
        vercel = Vercel(folder)
        try:
            vercel.run("Sign-in", "whoami")
        except Stop as stop:
            raise Stop(f"{stop}\nIf you are not signed in, run: vercel login") from None
        project, team = vercel.project()
        before = vercel.variables(project)
        # In any environment: an existing one makes it unclear what is meant
        present = sorted({r.get("key") for r in before if r.get("key") in values})
        if present:
            hint = "\nTo add only Cloudinary, use --cloudinary." if set(present) <= set(DATABASE) else ""
            raise Stop(f"Already in Vercel: {', '.join(present)}. This script does not overwrite.{hint}")
        kept = [name for name in DATABASE if name not in values]
        for name in kept:
            if not as_intended(before, name):
                raise Stop(f"{name} is not in Vercel exactly once, for {ENVIRONMENT} and {BRANCH} only. Look at that first.")

        print(f"Team         {TEAM}\nProject      {PROJECT}\nRepository   {REPOSITORY}")
        print(f"Environment  {ENVIRONMENT} only, branch {BRANCH} only")
        print(f"Kept         {', '.join(kept)}" if kept else "Database     Neon Singapore, test branch")
        print("New          " + ", ".join(values))
        if not set(CLOUDINARY) & set(values):
            print("Cloudinary   not in backend/.env, so protected photos stay off")
        try:
            agreed = input("Type yes to send these to Vercel: ").strip() == "yes"
        except EOFError:
            print()
            raise Stop("There was no way to ask you. Run this in a normal terminal window.") from None
        if not agreed:
            raise Stop("You did not type yes.")

        sent, tried = [], ""
        try:
            for name, value in values.items():
                tried = name
                vercel.run(name, "env", "add", name, ENVIRONMENT, BRANCH, "--sensitive", value=value,
                           VERCEL_ORG_ID=team, VERCEL_PROJECT_ID=project)
                sent.append(name)
                print("sent        ", name)
            after = vercel.variables(project)
            for name in values:
                if not as_intended(after, name):
                    raise Stop(f"{name} is not in Vercel as intended.")
            if others(before, values) != others(after, values):
                raise Stop("Another variable changed at the same time.")
        except (Stop, KeyboardInterrupt) as stop:
            refused = isinstance(stop, Stop) and not isinstance(stop, NoAnswer)
            raise Stop(f"{str(stop) or 'Interrupted.'}\n{certain(vercel, project, before, values, sent, tried, refused)}") from None
    finally:
        remove(folder)
    print(f"DONE: {len(values)} variables, {ENVIRONMENT} only, branch {BRANCH} only. A new preview is needed before they work.")


def main(arguments: list[str] | None = None) -> int:
    local = ROOT / ".env.local"
    try:
        if arguments not in (None, [], ["--cloudinary"]):  # not repeated: it could be a value
            raise Stop("The only option is --cloudinary. Values come from backend/.env, never from the command line.")
        before = local.read_bytes() if local.is_file() else None
        values = check_settings(read_settings(ROOT / "backend" / ".env"), read_settings(local))
        if arguments:
            values = {name: values[name] for name in CLOUDINARY if name in values}
            if not values:
                raise Stop("The three Cloudinary values are not in backend/.env.")
        try:
            transfer(values)
        finally:
            if local.read_bytes() != before:
                print("WARNING: .env.local changed while this ran. Check it.")
    except Stop as stop:
        print(f"STOPPED: {stop}")
        return 1
    except KeyboardInterrupt:
        print("\nSTOPPED: interrupted. Nothing was sent.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
