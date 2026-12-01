"""Revivo: `python run.py` opens the window; `python run.py --api [--port N] [--parent-pid P]` starts the local engine API."""
import argparse
import sys

from revivo.paths import app_base


def cli(argv=None):
    p = argparse.ArgumentParser(description="Revivo phone doctor")
    p.add_argument("--api", action="store_true", help="start the local engine API instead of the window")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--parent-pid", type=int, default=None,
                   help="with --api: exit when this process (the desktop app) is gone")
    args = p.parse_args(argv)
    if args.api:
        from revivo.api.server import serve
        serve(app_base(), args.port, args.parent_pid)
    else:
        from revivo.gui.app import main  # Tk is only needed for the window
        main()


if __name__ == "__main__":
    cli(sys.argv[1:])
