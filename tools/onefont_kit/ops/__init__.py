"""One module per operation. A module defines:

    NAME   the operation name used in case.json and in the `run` request
    judge(case, response, args) -> None | str
           compares one adapter response (to the request made with `args`) with the case's
           expectation and returns None when it holds, else a short reason. All comparison lives
           here; adapters never compare.

Adding an operation is adding a module here and a directory under suites/; no registry is edited.
"""

import importlib
import pkgutil


def handlers() -> dict:
    found = {}
    for m in pkgutil.iter_modules(__path__):
        mod = importlib.import_module(f"{__name__}.{m.name}")
        if hasattr(mod, "NAME") and hasattr(mod, "judge"):
            found[mod.NAME] = mod
    return found


def not_ok(response: dict) -> str | None:
    """The failure reason when a response is not `ok`; None when it is."""
    status = response.get("status")
    if status == "ok":
        return None
    err = response.get("error")
    detail = err.get("message") if isinstance(err, dict) else response.get("detail")
    return f"{status}: {detail or ''}".strip()


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)
