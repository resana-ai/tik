"""``python -m tik_checks``: the runner and the references loop, with /livez, /readyz and /metrics."""

import signal
from contextlib import suppress

import anyio
import structlog
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from tik_checks.api import InternalApi
from tik_checks.core import Core
from tik_checks.providers import registry
from tik_checks.references.loop import ReferencesLoop
from tik_checks.runner import Runner
from tik_checks.settings import get_settings
from tik_common.logs import configure_logging

log = structlog.get_logger()


async def serve_probes(port: int, ready: anyio.Event) -> None:
    """A tiny HTTP server for the probes and Prometheus (no framework needed for three routes)."""

    async def handle(stream: anyio.abc.SocketStream) -> None:
        async with stream:
            with suppress(anyio.BrokenResourceError, anyio.EndOfStream):
                request = (await stream.receive(2048)).decode("latin-1", "ignore").split(" ")
                path = request[1] if len(request) > 1 else "/"
                if path == "/metrics":
                    body, kind, status = generate_latest(), CONTENT_TYPE_LATEST, "200 OK"
                elif path == "/readyz" and not ready.is_set():
                    body, kind, status = b'{"status":"starting"}', "application/json", "503 Service Unavailable"
                else:
                    body, kind, status = b'{"status":"ok"}', "application/json", "200 OK"
                head = f"HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
                await stream.send(head.encode() + body)

    listener = await anyio.create_tcp_listener(local_host="0.0.0.0", local_port=port)  # noqa: S104 - container port
    await listener.serve(handle)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    api, core = InternalApi(settings), Core(settings)
    runner = Runner(api, core, registry.build(settings), settings)
    references = ReferencesLoop(api, core)
    stop, ready = anyio.Event(), anyio.Event()

    async def loop(name: str, step: object) -> None:
        ready.set()
        while not stop.is_set():
            try:
                busy = await step()  # type: ignore[operator]
            except Exception:
                log.exception("loop_error", loop=name)
                busy = False
            if not busy:
                with anyio.move_on_after(settings.poll_seconds):
                    await stop.wait()

    async def watch() -> None:
        with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
            async for _ in signals:
                stop.set()
                return

    async with anyio.create_task_group() as tg:
        tg.start_soon(watch)
        tg.start_soon(serve_probes, settings.metrics_port, ready)
        tg.start_soon(loop, "runner", runner.run_once)
        tg.start_soon(loop, "references", references.run_once)
        await stop.wait()
        tg.cancel_scope.cancel()
    await api.aclose()
    await core.aclose()


if __name__ == "__main__":
    anyio.run(main)
