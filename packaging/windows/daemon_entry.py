"""Frozen Windows entry point: dispatches CLI commands or runs the daemon."""
from __future__ import annotations

import sys

_COMMANDS = {"toggle", "settings", "quit", "start", "ping"}


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] in _COMMANDS:
        from voxpop.cli import main as cli_main

        cli_main()
        return 0
    from voxpop.daemon import main as daemon_main

    return daemon_main()


if __name__ == "__main__":
    raise SystemExit(main())
