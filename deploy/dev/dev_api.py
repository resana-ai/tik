"""The e2e and demo profile: Tik's real API and routes, an in-process stand-in for Core (the fake Platform)
and a mock "Sign in with Resana" under /oidc, in one process on the API's port.

Used by compose (`make dev`) and by the Playwright suites in CI. It is not the live run: that runs the same
API against the shared Core (README, "On the stack"). Run: ``python deploy/dev/dev_api.py``.
"""

import os
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).parent))

from mock_oidc import PERSONAS, make_router

PORT = int(os.environ.get("TIK_PORT", "8900"))
ISSUER = os.environ.get("TIK_OIDC_ISSUER", f"http://localhost:{PORT}/oidc")
os.environ.setdefault("TIK_OIDC_ISSUER", ISSUER)
os.environ.setdefault("TIK_OIDC_JWKS_URL", f"{ISSUER}/.well-known/jwks.json")
os.environ.setdefault("TIK_PLATFORM_MODE", "fake")
os.environ.setdefault("TIK_OTP_EMAIL_FALLBACK", "false")
os.environ.setdefault("TIK_ALLOW_SANDBOX_PROVIDERS", "true")
os.environ.setdefault("TIK_SECRET_KEY", "dev-only-secret-key-for-the-e2e-profile-0000")
os.environ.setdefault("TIK_INTERNAL_TOKEN", "dev-only-internal-token-for-the-e2e-profile-00")
os.environ.setdefault("TIK_OPS_USER_IDS", '["usr_ops1", "usr_ops2"]')
os.environ.setdefault("TIK_RATE_LIMITS", "false")
if not os.environ.get("TIK_ISSUER_KEY_PEM"):
    from tik_common.vc import jose

    os.environ["TIK_ISSUER_KEY_PEM"] = jose.generate_private_pem()


def build() -> object:
    from tik_api.main import create_app
    from tik_api.platform.fake import FakePlatform

    platform = FakePlatform(
        personas={
            "usr_negar": {"org_demo": {"owner", "admin"}},
            "usr_leila": {},
            "usr_ops1": {},
            "usr_ops2": {},
        },
        names={pid: p["name"] for pid, p in PERSONAS.items()},
        orgs={"org_demo": "دیجی‌نو"},
        phones={"usr_leila": "+989121234567"},
    )
    app = create_app(platform=platform)
    app.include_router(make_router(ISSUER), prefix="/oidc")

    @app.get("/dev/outbox", include_in_schema=False)
    async def outbox() -> list[dict[str, object]]:
        """What the stand-in Core was asked to send (the role Mailpit plays on the shared stack). The code of every
        challenge is 123456."""
        return [{"channel": m.get("channel"), "to": m.get("to"), "body": m.get("body")} for m in platform.messages]

    app.state.fake_platform = platform
    return app


if __name__ == "__main__":
    uvicorn.run(build(), host="0.0.0.0", port=PORT, log_level="info")  # noqa: S104 — dev profile only
