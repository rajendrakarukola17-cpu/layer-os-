"""Celina AI CLI entry point (zipapp-compatible).

Invokes CelinaRouter.main() from router.py.
Usage: python3 -m celina_pkg or ./celina.pyz
"""

from __future__ import annotations

import sys


def _log_backend_status() -> None:
    """One telemetry line recording which Gear 0 backends are real vs fallback.

    Ensures downstream agents' handoffs reflect what was actually exercised.
    File presence or a configuration flag is reported as
    ``configured-unverified``, never as ``real``; only an explicitly verified
    backend may be labelled ``real``. Never raises (telemetry must not break
    startup).
    """
    try:
        from . import gear0, telemetry

        status = gear0.backend_status()
        labels: dict[str, str] = {}
        for name, value in status.items():
            if value in ("onnx", "gguf"):
                # Diagnostic status strings are not proof of a working model.
                labels[name] = "configured-unverified"
            elif value == "configured-unverified":
                labels[name] = value
            else:
                labels[name] = "fallback"
        telemetry.log_event(
            "backend_status",
            {
                "gear0": labels,
                "frozen": False,
            },
        )
    except Exception:
        pass


def main() -> None:
    """Single entry point for `python -m celina_pkg` and the zipapp.

    The zipapp builder (`build-zipapp.sh --main celina_pkg.__main__:main`)
    requires this callable to exist; previously the dispatch lived only
    under the ``__main__`` guard, so every built .pyz failed its start
    gate with AttributeError.
    """
    if len(sys.argv) > 1 and sys.argv[1] == "tail":
        from .tail import main as tail_main

        tail_main(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "doctor":
        from .doctor import main as doctor_main

        raise SystemExit(doctor_main())
    elif len(sys.argv) > 1 and sys.argv[1] == "gear05-latch":
        from .gear05 import main as latch_main

        raise SystemExit(latch_main(sys.argv[2:]))
    elif len(sys.argv) > 1 and sys.argv[1] == "model-health":
        from .model_health import main as model_health_main

        raise SystemExit(model_health_main(sys.argv[2:]))
    else:
        from .router import main

        _log_backend_status()
        main()


if __name__ == "__main__":
    main()
