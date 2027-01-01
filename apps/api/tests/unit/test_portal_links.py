import pytest
from pydantic import AnyHttpUrl

from tik_api.services.messaging import portal_link
from tik_api.settings import get_settings


@pytest.mark.parametrize(
    "path",
    [
        "/c/candidate_link",
        "/c/candidate_link/checks/chk_work?correction=1",
        "/e/employer_link",
        "/r/reference_link",
    ],
)
def test_portal_link_preserves_the_configured_base_and_complete_destination(path: str) -> None:
    base = "https://invite.example.test/portal"
    settings = get_settings().model_copy(update={"portal_url": AnyHttpUrl(base + "/")})
    assert portal_link(settings, path) == base + path
    assert portal_link(settings, path, lang="fa") == base + path
    assert portal_link(settings, path, lang="en") == base + "/en" + path
    assert portal_link(settings, "/en" + path, lang="en") == base + "/en" + path
