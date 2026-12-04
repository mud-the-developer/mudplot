"""Terminal viewer arguments; building the parser needs no rendering packages."""

import argparse

HELP = "preview a saved figure inline in the terminal"
VIEW_MODES = ("auto", "text", "kitty")


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("spec", help="path to a .mplot.json file (read only)")
    parser.add_argument(
        "--mode",
        choices=VIEW_MODES,
        default="auto",
        help="auto detects graphics; text is plain; kitty needs a direct terminal",
    )
    parser.set_defaults(func=_run)


def _run(args: argparse.Namespace) -> int:
    from ._terminal_view import show
    from .io import load_spec

    show(load_spec(args.spec), args.mode)
    return 0
