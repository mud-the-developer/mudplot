"""Terminal viewer arguments; building the parser needs no rendering packages."""

import argparse
from functools import partial

HELP = "preview a saved figure inline in the terminal"
VIEW_MODES = ("auto", "text", "braille", "kitty")
WIDTH = (20, 240)
HEIGHT = (5, 100)


def _bound(value: str, *, limits: tuple[int, int]) -> int:
    try:
        n = int(value)
    except ValueError:
        n = -1
    if not limits[0] <= n <= limits[1]:
        raise argparse.ArgumentTypeError(
            f"expected an integer in {limits[0]}..{limits[1]}"
        )
    return n


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("spec", nargs="+", help="saved .mplot.json file(s), read only")
    parser.add_argument(
        "--browse",
        action="store_true",
        help="browse figures with the keyboard in a POSIX terminal (n/p, arrows, q)",
    )
    parser.add_argument(
        "--width",
        metavar="COLUMNS",
        type=partial(_bound, limits=WIDTH),
        help=f"one-shot width limit in character columns ({WIDTH[0]}..{WIDTH[1]})",
    )
    parser.add_argument(
        "--height",
        metavar="ROWS",
        type=partial(_bound, limits=HEIGHT),
        help=f"one-shot height limit in plot rows ({HEIGHT[0]}..{HEIGHT[1]}); "
        "captions are separate",
    )
    parser.add_argument(
        "--mode",
        choices=VIEW_MODES,
        default="auto",
        help="braille uses coloured text when supported; text never uses colour; "
        "kitty sends the image to a directly connected terminal",
    )
    parser.set_defaults(func=partial(_run, parser))


def _run(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    if args.browse:
        if args.width is not None or args.height is not None or args.mode == "kitty":
            parser.error(
                "--browse uses the terminal size and character modes; "
                "omit --width, --height and --mode kitty"
            )
        from ._terminal_browse import browse

        browse(args.spec, args.mode)
        return 0
    if len(args.spec) != 1:
        parser.error("multiple figures require --browse")
    from ._terminal_view import show
    from .io import load_spec

    show(load_spec(args.spec[0]), args.mode, width=args.width, height=args.height)
    return 0
