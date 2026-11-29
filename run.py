"""Revivo: `python run.py` opens the window; `python run.py --api [--port N]` starts the local engine API."""
import argparse
import sys

from revivo.gui.app import app_base, main


def cli(argv=None):
    p = argparse.ArgumentParser(description="Revivo phone doctor")
    p.add_argument("--api", action="store_true", help="start the local engine API instead of the window")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args(argv)
    if args.api:
        from revivo.api.server import serve
        serve(app_base(), args.port)
    else:
        main()


if __name__ == "__main__":
    cli(sys.argv[1:])
