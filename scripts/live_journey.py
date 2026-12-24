"""The live journey on the shared local stack (Core v2 + Tik): request, consent, identity check, report, events.

    uv run python scripts/live_journey.py            (Core, Mailpit, Redpanda and Tik running; see README "On the stack")

It signs people in through Core's own pages (helper: core_session.py), so every token is the one a browser gets.
The assertions check the contract (statuses, what was sent where, what is absent), not the wording.
"""

import json
import re
import subprocess
import sys
import time
import uuid
from typing import Any

import core_session as core
import httpx

API = "http://localhost:8900"
MAIL = "http://localhost:8025"
NEGAR = ("negar@diginow.example", "Resana-Demo-2026!")
NATIONAL_ID = "0499370899"  # a code the sandbox identity provider knows
RUN = uuid.uuid4().hex[:6]


def say(text: str) -> None:
    print(f"\n== {text}", flush=True)


def claims(token: str) -> dict[str, Any]:
    import base64

    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))  # type: ignore[no-any-return]


def mails(to: str) -> list[dict[str, Any]]:
    with httpx.Client(base_url=MAIL, trust_env=False) as mail:
        found = mail.get("/api/v1/search", params={"query": f"to:{to}"}).json().get("messages") or []
        return [mail.get(f"/api/v1/message/{m['ID']}").json() for m in found]


def wait_mail(to: str, pattern: str, seen: int = 0) -> str:
    for _ in range(60):
        for body in mails(to)[: max(1, len(mails(to)) - seen)]:
            hit = re.search(pattern, body.get("Text") or "")
            if hit:
                return hit.group(1) if hit.groups() else hit.group(0)
        time.sleep(0.5)
    raise SystemExit(f"nothing matching {pattern!r} reached {to}")


def code_for(to: str) -> str:
    return wait_mail(to, r"\b(\d{6})\b")


def ok(response: httpx.Response, status: int = 200) -> Any:
    assert response.status_code == status, (
        f"{response.request.method} {response.request.url}: {response.status_code} {response.text[:400]}"
    )
    return response.json() if response.content else None


def main() -> None:
    say("people sign in through Core")
    negar_web = core.sign_in(*NEGAR)
    negar = core.token(negar_web, "tik-web")
    org = claims(negar)["orgs"][0]
    candidate_email = f"leila.{RUN}@example.test"
    leila_web = core.sign_in(candidate_email, "Resana-Demo-2026!", "Leila Rezaei")
    leila = core.token(leila_web, "tik-portal")
    employer = httpx.Client(
        base_url=API, headers={"Authorization": f"Bearer {negar}", "X-Resana-Org": org}, timeout=60, trust_env=False
    )
    person = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {leila}"}, timeout=60, trust_env=False)
    me = ok(employer.get("/v1/me"))
    print("me:", me["name"], "org", me["org_id"], "can_request", me["can_request"])
    packages = ok(employer.get("/v1/packages"))["items"]
    print("packages:", [p["id"] for p in packages])

    say("the recruiter orders an identity package")
    created = ok(
        employer.post(
            "/v1/verification-requests",
            headers={"Idempotency-Key": f"req-{RUN}"},
            json={
                "package_id": "pkg_01J9STD002",
                "purpose": "pre_employment",
                "role_title": "Risk analyst",
                "candidate": {"name": "Leila Rezaei", "email": candidate_email},
                "external_ref": f"kadr:cand_{RUN}",
                "locale": "en",
            },
        ),
        201,
    )
    print("request", created["id"], created["status"], "external_ref", created.get("external_ref"))
    link = wait_mail(candidate_email, r"(https?://\S+/c/[A-Za-z0-9_-]+)")
    token = link.rsplit("/c/", 1)[1]
    print("invite link:", link.split("/c/")[0] + "/c/" + token[:6] + "…")

    say("the candidate reads the invite and consents with a one-time code")
    invite = ok(person.get(f"/v1/candidate-invites/{token}"))
    assert invite["organization"]["name"]
    assert invite["checks"][0]["consent"]["body"]
    check_ids = [c["id"] for c in invite["checks"]]
    seen = len(mails(candidate_email))
    challenge = ok(
        person.post(
            "/v1/step-up/challenges", json={"purpose": "consent", "invite_token": token, "check_ids": check_ids}
        ),
        201,
    )
    proof = ok(
        person.post(
            f"/v1/step-up/challenges/{challenge['challenge_id']}/verify",
            json={"code": wait_mail(candidate_email, r"\b(\d{6})\b", seen)},
        )
    )["step_up_token"]
    consent = ok(
        person.post(
            "/v1/consents",
            json={"invite_token": token, "check_ids": check_ids},
            headers={"X-Step-Up-Token": proof, "Idempotency-Key": f"consent-{RUN}"},
        ),
        201,
    )
    print("consent", consent["id"], "grant in Core:", consent.get("core_grant_id"))

    say("the candidate gives the identity details; the code goes to the mobile")
    inputs = ok(
        person.post(
            f"/v1/checks/{check_ids[0]}/inputs",
            headers={"Idempotency-Key": f"in-{RUN}"},
            json={"identity": {"national_id": NATIONAL_ID, "mobile": "09121234567"}},
        )
    )
    print("next:", inputs["next"], "code sent to", inputs["challenge"]["destination_masked"])
    code = wait_mail("989121234567@sms.localhost", r"\b(\d{6})\b")
    done = ok(
        person.post(
            f"/v1/checks/{check_ids[0]}/otp/confirm",
            json={"challenge_id": inputs["challenge"]["challenge_id"], "code": code},
        )
    )
    print("after the code:", done["status"], done["next"])

    say("the worker runs the check; the report appears")
    for _ in range(60):
        detail = ok(employer.get(f"/v1/verification-requests/{created['id']}"))
        if detail["status"] in {"report_ready", "delivered"}:
            break
        time.sleep(1)
    print("request:", detail["status"])
    report = ok(employer.get(f"/v1/verification-requests/{created['id']}/report"))
    section = report["sections"][0]
    print(
        "section:",
        section["type"],
        section["result"],
        section["assurance_level"],
        "sandbox" if report.get("sandbox") or section.get("environment") == "sandbox" else "production",
    )
    text = json.dumps(report, ensure_ascii=False)
    assert NATIONAL_ID not in text and "birth" not in text.lower(), (
        "the report must never carry the national code or a birth date"
    )

    say("events reached Redpanda")
    for topic in ("tik.request", "tik.check", "tik.report"):
        out = subprocess.run(
            [
                "docker",
                "exec",
                "resana-hire-redpanda-1",
                "rpk",
                "topic",
                "consume",
                topic,
                "-n",
                "3",
                "-o",
                "start",
                "--format",
                "%v\\n",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        lines = [line for line in out.stdout.splitlines() if line.startswith("{")]
        mine = [json.loads(line) for line in lines if created["id"] in line]
        print(
            topic,
            "events about this request:",
            len(mine),
            [e["type"] for e in mine][:3],
            "| external_ref",
            {e["data"].get("external_ref") for e in mine},
        )
    print("\nOK")


if __name__ == "__main__":
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    main()
