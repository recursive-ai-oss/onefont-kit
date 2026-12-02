"""Adapter process: JSON Lines over stdin/stdout (docs/adapter-protocol.md).

One process serves a run. A timeout, a crash or a garbled line fails that request only: the
process is killed and a fresh one is started for the next request.
"""

from __future__ import annotations

import json
import os
import queue
import signal
import subprocess
import threading
from pathlib import Path

PROTOCOL = 2
HELLO_SECONDS = 60.0
_EOF = object()


class AdapterError(Exception):
    """The adapter could not be started or did not say hello."""


class RequestFailed(Exception):
    """One request got no usable answer: a timeout, an exit or a line that is not JSON."""


def load_manifest(directory: Path) -> dict:
    m = json.loads((directory / "adapter.json").read_text("utf-8"))
    if m.get("format") != "onefont-kit-adapter/1":
        raise AdapterError(f"{directory}: unknown manifest format {m.get('format')!r}")
    for key in ("name", "command"):
        if key not in m:
            raise AdapterError(f"{directory}: adapter.json lacks {key!r}")
    return m


def missing_env(manifest: dict, env=os.environ) -> list[str]:
    return [k for k in manifest.get("requires_env", []) if not env.get(k)]


class Adapter:
    def __init__(self, manifest: dict, directory: Path, log: Path | None = None):
        self.manifest, self.dir = manifest, directory
        self.timeout = float(manifest.get("timeout_seconds", 10))
        self.log = log
        self.proc: subprocess.Popen | None = None
        self.lines: queue.Queue = queue.Queue()
        self.hello: dict = {}

    # -- lifecycle ---------------------------------------------------------------------
    def start(self) -> dict:
        limit = self.manifest.get("memory_limit_mb")

        def prepare():
            if limit:
                import resource
                cap = int(limit) * 1024 * 1024
                resource.setrlimit(resource.RLIMIT_AS, (cap, cap))

        stderr = open(self.log, "ab") if self.log else subprocess.DEVNULL
        try:
            self.proc = subprocess.Popen(
                self.manifest["command"], cwd=self.dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=stderr, start_new_session=True, preexec_fn=prepare if limit else None)
        except OSError as e:
            raise AdapterError(f"cannot start {self.manifest['command']}: {e}") from None
        finally:
            if self.log:
                stderr.close()
        self.lines = queue.Queue()
        threading.Thread(target=self._read, args=(self.proc, self.lines), daemon=True).start()
        try:
            hello = self._exchange({"type": "hello", "protocol": PROTOCOL}, HELLO_SECONDS)
        except RequestFailed as e:
            self.kill()
            raise AdapterError(f"no hello: {e}") from None
        if hello.get("type") != "hello" or hello.get("protocol") != PROTOCOL:
            self.kill()
            raise AdapterError(f"bad hello: {str(hello)[:200]}")
        self.hello = hello
        return hello

    @staticmethod
    def _read(proc, q):
        # Lines can be long (a large input is one line), so read whole lines.
        for line in iter(proc.stdout.readline, b""):
            q.put(line)
        q.put(_EOF)

    def kill(self):
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        p.wait()
        for f in (p.stdin, p.stdout):
            try:
                f.close()
            except OSError:
                pass

    def close(self):
        if self.proc is None:
            return
        try:
            self.proc.stdin.write(b'{"type":"bye"}\n')
            self.proc.stdin.flush()
            self.proc.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        self.kill()

    # -- requests ----------------------------------------------------------------------
    def _exchange(self, msg: dict, timeout: float) -> dict:
        data = json.dumps(msg, separators=(",", ":")).encode("utf-8") + b"\n"
        try:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()
        except OSError:
            raise RequestFailed("the adapter closed its input") from None
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            raise RequestFailed(f"no answer within {timeout:g} s") from None
        if line is _EOF:
            raise RequestFailed("the adapter exited")
        try:
            answer = json.loads(line)
        except ValueError as e:
            raise RequestFailed(f"answer is not JSON: {e}") from None
        if not isinstance(answer, dict):
            raise RequestFailed("answer is not an object")
        return answer

    def run(self, request_id: str, op: str, payload: dict, args: dict) -> dict:
        """Send one `run` request; always returns a response dict. `payload` holds the request's input
        fields (`input`, `text` or `codepoints`, `fonts`). A failed exchange becomes a `crash` response
        and the process is replaced before the next request."""
        if self.proc is None:
            self.start()
        msg = {"type": "run", "id": request_id, "op": op, **payload, "args": args}
        try:
            answer = self._exchange(msg, self.timeout)
        except RequestFailed as e:
            self.kill()
            return {"status": "crash", "detail": str(e), "id": request_id, "by_kit": True}
        if answer.get("id") != request_id or "status" not in answer:
            self.kill()
            return {"status": "crash", "detail": "answer lacks the request id or a status",
                    "id": request_id, "by_kit": True}
        return answer
