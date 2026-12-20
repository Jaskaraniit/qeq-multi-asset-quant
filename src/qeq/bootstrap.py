"""qeq.bootstrap: the composition root and ``qeq`` console-script entry point (P1-I04).

The process entry point referred to in SYSTEM_ARCHITECTURE §5.2 ("qeq.app, or the
process entry point, wires adapters into ports"). It is the only module that connects
adapters (``qeq.infra``) to the interfaces (``qeq.cli``). No ``qeq`` package may import it
(contract C10, owner decision P1-D17). It reads the process environment here and passes it
on explicitly, so that library code never reads ``os.environ`` itself.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping, Sequence

from qeq.cli.main import ConfigView, build_app
from qeq.infra.config import public_values, resolved_config

__all__ = ["load_config_view", "main"]


def load_config_view(config_file: str | None, environ: Mapping[str, str]) -> ConfigView:
    resolved = resolved_config(config_file, environ=environ)
    return ConfigView(
        values=dict(public_values(resolved.settings)),
        config_hash=resolved.config_hash,
        hash_scheme=resolved.hash_scheme,
        config_file=resolved.config_file,
    )


def main(argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None) -> int:
    """Run the CLI and return its exit status (0 success, 2 usage or QEQ error)."""
    env = dict(os.environ) if environ is None else dict(environ)
    app = build_app(lambda path: load_config_view(path, env))
    args = list(sys.argv[1:] if argv is None else argv)
    code: object = 0
    try:
        app(args=args, prog_name="qeq")
    except SystemExit as exit_:  # Click ends with SystemExit in standalone mode
        code = exit_.code
    return code if isinstance(code, int) else (0 if code is None else 2)


if __name__ == "__main__":
    sys.exit(main())
