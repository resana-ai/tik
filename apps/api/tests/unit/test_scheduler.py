"""The scheduler of an installation without CronJobs runs what the Helm chart runs."""

from pathlib import Path

import yaml

from tik_api.jobs.scheduler import SCHEDULE

ROOT = Path(__file__).resolve().parents[4]


def test_it_runs_every_job_of_the_chart_and_compose_starts_it() -> None:
    chart = yaml.safe_load((ROOT / "deploy/helm/tik/values.yaml").read_text())["cronJobs"]
    assert set(SCHEDULE) == {job["args"][-1].removeprefix("tik_api.jobs.") for job in chart}
    services = yaml.safe_load((ROOT / "compose.external.yaml").read_text())["services"]
    assert ["tik_api.jobs.scheduler"] in [service.get("command") for service in services.values()]
