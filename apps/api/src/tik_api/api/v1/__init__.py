"""Public API v1: one router per resource.

Every operation documents the standard RFC 9457 problems; routes that take ``If-Match`` add
``problem_responses(412, 428)``.
"""

from fastapi import APIRouter

from tik_api import problems  # noqa: F401 - registers Tik's problem titles (fa/en)
from tik_api.api.v1 import candidate, me, ops, org, packages, portal, requests, selfchecks, shares, verify, wallet
from tik_api.errors import STANDARD_ERRORS, problem_responses
from tik_api.idempotency import IdempotentRoute

router = APIRouter(route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS))
for module in (me, packages, requests, candidate, selfchecks, portal, wallet, shares, verify, org, ops):
    router.include_router(module.router)
