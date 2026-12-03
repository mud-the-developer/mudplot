"""Command-line interface for mudplot.

Subcommands:
    mudplot capabilities              print the engine's capabilities (JSON)
    mudplot schema [--out FILE]        print/write the FigureSpec JSON Schema
    mudplot docs [--out FILE]          print/write the Markdown reference docs
    mudplot validate SPEC.json         validate a saved spec, print issues
    mudplot render SPEC.json OUT.png   render a saved spec to PNG/PDF/SVG/PGF
    mudplot apply SPEC.json ACTION.json -o OUT
                                       apply one validated JSON action
    mudplot migrate SPEC.json -o OUT   upgrade an old spec to the current version

``capabilities``, ``schema``, ``docs``, ``validate``, ``apply`` and
``migrate`` need only the dependency-free core. ``render`` needs the
``[render]`` extra (numpy + matplotlib).
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, cast


def _cmd_capabilities(args: argparse.Namespace) -> int:
    from .capabilities import capabilities

    print(json.dumps(capabilities(), indent=2, ensure_ascii=False))
    return 0


def _cmd_schema(args: argparse.Namespace) -> int:
    from .schema import json_schema

    text = json.dumps(json_schema(), indent=2, ensure_ascii=False)
    if args.out:
        from .io import _atomic_write_text

        _atomic_write_text(args.out, text)
        print(f"wrote {args.out}", file=sys.stderr)
    else:
        print(text)
    return 0


def _cmd_docs(args: argparse.Namespace) -> int:
    from .docs import reference_markdown

    text = reference_markdown()
    if args.out:
        from .io import _atomic_write_text

        _atomic_write_text(args.out, text)
        print(f"wrote {args.out}", file=sys.stderr)
    else:
        print(text)
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    from .io import load_spec
    from .validate import validate

    spec = load_spec(args.spec, strict_fields=args.strict_fields)
    issues = validate(spec)
    if not issues:
        print("OK: no issues found")
        return 0
    for issue in issues:
        print(f"- {issue}")
    return 1


def _cmd_render(args: argparse.Namespace) -> int:
    from pathlib import Path

    from ._render import _preview_dpi, _save_destination, save
    from .io import load_spec
    from .validate import assert_valid

    spec = load_spec(args.spec)
    if args.editor_metadata:
        if Path(args.out).suffix.lower() != ".png" or args.layout_policy:
            raise ValueError(
                "--editor-metadata requires a PNG preview without layout policy"
            )
        if not args.preview:
            raise ValueError("--editor-metadata requires --preview")
        from ._editor import render_preview
        from .io import _atomic_destination, _atomic_write_text

        destinations = [
            Path(name).resolve() for name in (args.spec, args.out, args.editor_metadata)
        ]
        if len(set(destinations)) != len(destinations):
            raise ValueError("spec, PNG and editor metadata paths must be distinct")
        png, layouts = render_preview(spec)
        metadata = json.dumps(layouts, allow_nan=False)
        with _atomic_destination(args.out) as temporary:
            temporary.write_bytes(png)
        _atomic_write_text(args.editor_metadata, metadata)
        return 0
    if args.preview:
        if Path(args.out).suffix.lower() != ".png":
            raise ValueError("--preview requires a .png output path")
        assert_valid(spec)
        cast(Any, spec).dpi = _preview_dpi(spec)
    figure = save(spec, args.out, layout_policy=args.layout_policy)
    import matplotlib.pyplot as plt

    plt.close(figure)
    print(f"wrote {_save_destination(args.out)}", file=sys.stderr)
    return 0


def _cmd_lint(args: argparse.Namespace) -> int:
    from ._lint import LintIssue, LintReport, lint_figure
    from .io import load_spec
    from .spec import _UnknownFieldError

    try:
        spec = load_spec(args.spec, strict_fields=args.strict_fields)
    except _UnknownFieldError as error:
        issue = LintIssue(
            "error", str(error), "unknown-field", "Rename or remove this field."
        )
        report = LintReport((issue,))
    else:
        report = lint_figure(
            spec,
            journal=args.journal,
            bib=args.bib,
            visual=args.visual or args.layout_policy is not None,
            layout_policy=args.layout_policy,
        )
    print(json.dumps(report.to_dict(), ensure_ascii=False) if args.json else report)
    return 0 if report.ok else 1


def _cmd_apply(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .actions import action_from_dict
    from .io import _loads_json, load_spec, save_spec
    from .reducer import reduce
    from .validate import assert_valid

    try:
        data = _loads_json(Path(args.action).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        raise ValueError(f"invalid action JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("action JSON must be an object")
    spec = reduce(load_spec(args.spec), action_from_dict(data))
    assert_valid(spec)
    save_spec(spec, args.out)
    print(f"wrote {args.out}", file=sys.stderr)
    return 0


def _cmd_migrate(args: argparse.Namespace) -> int:
    from .io import load_spec, save_spec
    from .spec import SPEC_VERSION

    # load_spec() already upgrades an older "version" via
    # FigureSpec.from_dict() -> migrate_spec_dict(); this command exists to
    # write the upgraded spec back out (an unknown/future version still
    # raises, same one-line error as any other command).
    spec = load_spec(args.spec)
    save_spec(spec, args.out)
    print(f"wrote {args.out} (spec version {SPEC_VERSION})", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mudplot", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("capabilities", help="print engine capabilities as JSON")
    sp.set_defaults(func=_cmd_capabilities)

    sp = sub.add_parser("schema", help="print/write the FigureSpec JSON Schema")
    sp.add_argument("--out", help="write schema to this file instead of stdout")
    sp.set_defaults(func=_cmd_schema)

    sp = sub.add_parser("docs", help="print/write the Markdown reference docs")
    sp.add_argument("--out", help="write docs to this file instead of stdout")
    sp.set_defaults(func=_cmd_docs)

    sp = sub.add_parser("validate", help="validate a saved .mplot.json spec")
    sp.add_argument("spec", help="path to a .mplot.json file")
    sp.add_argument(
        "--strict-fields", action="store_true", help="reject unknown model fields"
    )
    sp.set_defaults(func=_cmd_validate)

    sp = sub.add_parser("render", help="render a saved spec to PNG/PDF/SVG/PGF")
    sp.add_argument("spec", help="path to a .mplot.json file")
    sp.add_argument("out", help="output path (.png/.pdf/.svg/.pgf)")
    sp.add_argument(
        "--preview",
        action="store_true",
        help="bound PNG output to 2000 pixels per axis",
    )
    sp.add_argument("--layout-policy", choices=("smart", "smart-print"))
    sp.add_argument(
        "--editor-metadata",
        metavar="FILE",
        help="write renderer-bound panel/handle JSON alongside a PNG preview",
    )
    sp.set_defaults(func=_cmd_render)

    sp = sub.add_parser("lint", help="publication and optional rendered visual QA")
    sp.add_argument("spec", help="path to a .mplot.json spec")
    sp.add_argument(
        "--strict-fields", action="store_true", help="reject unknown model fields"
    )
    sp.add_argument("--journal")
    sp.add_argument(
        "--bib", metavar="FILE", help="check citation keys against a .bib file"
    )
    sp.add_argument("--visual", action="store_true")
    sp.add_argument("--layout-policy", choices=("smart", "smart-print"))
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_lint)

    sp = sub.add_parser("apply", help="apply one JSON action to a saved spec")
    sp.add_argument("spec", help="input .mplot.json spec")
    sp.add_argument("action", help="JSON action object")
    sp.add_argument("-o", "--out", required=True, help="output .mplot.json spec")
    sp.set_defaults(func=_cmd_apply)

    sp = sub.add_parser(
        "migrate", help="upgrade a saved spec to the current SPEC_VERSION"
    )
    sp.add_argument("spec", help="path to a .mplot.json file")
    sp.add_argument("-o", "--out", required=True, help="output path")
    sp.set_defaults(func=_cmd_migrate)

    return p


# Exceptions expected from ordinary user mistakes (bad path, malformed JSON,
# invalid spec/action content) get a clean stderr message + exit
# code 1 instead of a raw Python traceback -- much friendlier for shell
# scripts and agents parsing the output. Anything else still raises normally
# (through --debug or when not caught), since that indicates a real bug
# worth a full traceback rather than a swallowed one-liner.
_USER_ERRORS = (
    OSError,
    ImportError,
    RuntimeError,
    ValueError,
    TypeError,
    OverflowError,
    RecursionError,
)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except _USER_ERRORS as e:
        print(f"error: {e}", file=sys.stderr)
        for note in getattr(e, "__notes__", ()):
            print(f"note: {note}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
