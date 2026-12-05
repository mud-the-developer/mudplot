"""Build a paper's figure handoff, or verify a received archive without rendering."""

import argparse
from pathlib import Path

from ._cli_result import json_result


def configure(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="operation", required=True)
    build = commands.add_parser(
        "build", help="render the figures named in a bundle plan"
    )
    build.add_argument(
        "plan", type=Path, help="JSON plan; input paths are relative to the plan"
    )
    build.add_argument(
        "-o", "--out", type=Path, required=True, help="destination ZIP file"
    )
    build.add_argument(
        "--include-specs",
        action="store_true",
        help="share original editable specs, including their data",
    )
    build.add_argument(
        "--include-bib",
        action="store_true",
        help="share the supplied bibliography, including unused entries",
    )
    verify = commands.add_parser(
        "verify",
        help="check all archive members against the manifest without extracting them",
    )
    verify.add_argument("archive", type=Path, help="received ZIP file")
    for command in (build, verify):
        command.add_argument(
            "--json", action="store_true", help="write a machine-readable result"
        )
        command.set_defaults(func=_run)


def _run(args: argparse.Namespace) -> int:
    if args.operation == "build":
        from ._bundle_build import build_bundle

        manifest = build_bundle(
            args.plan,
            args.out,
            include_specs=args.include_specs,
            include_bib=args.include_bib,
        )
        outputs = [str(args.out)]
    else:
        from ._bundle_format import verify_archive

        manifest = verify_archive(args.archive)
        outputs = []
    figures = [figure["id"] for figure in manifest["figures"]]
    count = len(manifest["files"])
    if args.json:
        return json_result(
            "bundle",
            "ok",
            operation=args.operation,
            outputs=outputs,
            figures=figures,
            files=count,
        )
    if args.operation == "build":
        print(f"Built {args.out}: {len(figures)} figures, {count} files plus manifest.")
    else:
        print(
            f"Verified {args.archive}: {len(figures)} figures, {count} files plus manifest."
        )
    return 0
