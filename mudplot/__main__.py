"""Command-line interface for mudplot.

Use ``inspect`` and ``create`` to start from a table, ``apply`` for one or
more edits, and ``validate`` and ``lint`` to check a saved spec. ``view`` shows
it in the terminal; ``render`` exports it. ``capabilities`` describes the engine.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, cast

from ._cli_result import (
    KINDS,
    VIEW_MODES,
    CliProblem,
    _MachineParser,
    distinct_output,
    json_result,
    machine_failure,
)


def _cmd_capabilities(args: argparse.Namespace) -> int:
    from .capabilities import capabilities

    result = capabilities()
    if args.name is not None and args.section is None:
        raise CliProblem("usage", "--name requires --section")
    if args.section is not None:
        if args.section not in result:
            raise CliProblem(
                "unknown-section", f"unknown capabilities section {args.section!r}"
            )
        selected = result[args.section]
        if args.name is not None:
            if args.section == "custom_categorical_palette":
                choices = {p["id"]: p for p in selected["profiles"]}
            elif isinstance(selected, dict):
                choices = selected
            else:
                raise CliProblem(
                    "usage", f"section {args.section!r} has no named entries"
                )
            if args.name not in choices:
                raise CliProblem(
                    "unknown-name", f"no {args.name!r} in section {args.section!r}"
                )
            selected = {args.name: choices[args.name]}
        result = {args.section: selected}
    print(json.dumps(result, indent=2, ensure_ascii=False))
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


def _cmd_table(args: argparse.Namespace) -> int:
    from ._cli_table import create_spec, describe, read_table
    from .io import save_spec

    if args.command == "create":
        distinct_output(args.out, args.data)
    columns = read_table(
        args.data, format=args.format, text=args.text, missing=args.missing
    )
    if args.command == "inspect":
        summary = describe(columns)
        if args.json:
            return json_result("inspect", "ok", table=summary)
        print(f"{summary['rows']} rows")
        for column in summary["columns"]:
            print(f"{column['name']}: {column['type']}; missing={column['missing']}")
        return 0
    spec = create_spec(
        columns,
        kind=args.kind,
        x=args.x,
        y=args.y,
        group=args.group,
        title=args.title,
        xlabel=args.xlabel,
        ylabel=args.ylabel,
    )
    save_spec(spec, args.out)
    return _written(args, args.out)


def _written(args: argparse.Namespace, path, **fields) -> int:
    if args.json:
        return json_result(args.command, "ok", outputs=[str(path)], **fields)
    print(f"wrote {path}", file=sys.stderr)
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    from .io import load_spec
    from .spec import _UnknownFieldError
    from .validate import validate

    try:
        spec = load_spec(args.spec, strict_fields=args.strict_fields)
    except _UnknownFieldError as exc:
        if not args.json:
            raise
        path = "".join(reversed(exc.parts)).removeprefix(".")
        raise CliProblem(
            "unknown-field", str(exc), location={"field": path}, invalid=True
        ) from exc
    except (TypeError, ValueError) as exc:
        if not args.json:
            raise
        raise CliProblem("invalid-spec", str(exc), invalid=True) from exc
    issues = validate(spec)
    if args.json:
        return json_result(
            "validate",
            "invalid" if issues else "ok",
            findings=[{"code": "invalid-spec", "message": i} for i in issues],
        )
    if not issues:
        print("OK: no issues found")
        return 0
    for issue in issues:
        print(f"- {issue}")
    return 1


def _cmd_render(args: argparse.Namespace) -> int:
    from ._render import _preview_dpi, _save_destination, save
    from .io import load_spec
    from .validate import assert_valid

    destination = _save_destination(args.out)
    distinct_output(destination, args.spec)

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

        distinct_output(args.editor_metadata, args.spec, args.out)

        png, layouts = render_preview(spec)
        metadata = json.dumps(layouts, allow_nan=False)
        with _atomic_destination(args.out) as temporary:
            temporary.write_bytes(png)
        _atomic_write_text(args.editor_metadata, metadata)
        if args.json:
            return json_result(
                "render", "ok", outputs=[str(args.out), str(args.editor_metadata)]
            )
        return 0
    if args.preview:
        if Path(args.out).suffix.lower() != ".png":
            raise ValueError("--preview requires a .png output path")
        assert_valid(spec)
        cast(Any, spec).dpi = _preview_dpi(spec)
    figure = save(spec, args.out, layout_policy=args.layout_policy)
    import matplotlib.pyplot as plt

    plt.close(figure)
    return _written(args, destination)


def _cmd_view(args: argparse.Namespace) -> int:
    from ._terminal_view import show
    from .io import load_spec

    show(load_spec(args.spec), args.mode)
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
    from .actions import action_from_dict
    from .io import _loads_json, load_spec, save_spec
    from .reducer import reduce
    from .validate import assert_valid

    distinct_output(args.out, args.spec, args.action)
    text = Path(args.action).read_text(encoding="utf-8")
    try:
        payload = _loads_json(text)
    except (ValueError, RecursionError) as exc:
        raise CliProblem(
            "invalid-action-json", f"invalid action JSON: {exc}", invalid=True
        ) from exc
    batch = payload if isinstance(payload, list) else [payload]
    if not batch:
        raise CliProblem(
            "empty-actions",
            "expected an action or a non-empty array of actions",
            invalid=True,
        )
    spec = load_spec(args.spec)
    for index, raw in enumerate(batch):
        try:
            action = action_from_dict(raw)
            spec = reduce(spec, action)
            assert_valid(spec)
        except (
            ValueError,
            TypeError,
            IndexError,
            KeyError,
            OverflowError,
            RecursionError,
        ) as exc:
            name = raw.get("type") if isinstance(raw, dict) else None
            location: dict[str, str | int] = {"action_index": index}
            if isinstance(name, str):
                location["action_type"] = name
            raise CliProblem(
                "invalid-action",
                f"action[{index}]: {exc}",
                location=location,
                invalid=True,
            ) from exc
    save_spec(spec, args.out)
    return _written(args, args.out, actions_applied=len(batch))


def _cmd_migrate(args: argparse.Namespace) -> int:
    from .io import load_spec, save_spec
    from .spec import SPEC_VERSION

    # load_spec() already upgrades an older "version" via
    # FigureSpec.from_dict() -> migrate_spec_dict(); this command exists to
    # write the upgraded spec back out (an unknown/future version still
    # raises, same one-line error as any other command).
    spec = load_spec(args.spec)
    save_spec(spec, args.out)
    if args.json:
        return json_result(
            "migrate", "ok", outputs=[args.out], spec_version=SPEC_VERSION
        )
    print(f"wrote {args.out} (spec version {SPEC_VERSION})", file=sys.stderr)
    return 0


def build_parser(*, machine: bool = False) -> argparse.ArgumentParser:
    from . import __version__

    parser_type = _MachineParser if machine else argparse.ArgumentParser
    p = parser_type(prog="mudplot", description=__doc__)
    p.add_argument("--version", action="version", version=f"mudplot {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("capabilities", help="print engine capabilities as JSON")
    sp.add_argument("--section", help="return one top-level capability section")
    sp.add_argument("--name", help="select one entry within that section")
    sp.add_argument("--json", action="store_true", help="also write errors as JSON")
    sp.set_defaults(func=_cmd_capabilities)

    sp = sub.add_parser("schema", help="print/write the FigureSpec JSON Schema")
    sp.add_argument("--out", help="write schema to this file instead of stdout")
    sp.set_defaults(func=_cmd_schema)

    sp = sub.add_parser("docs", help="print/write the Markdown reference docs")
    sp.add_argument("--out", help="write docs to this file instead of stdout")
    sp.set_defaults(func=_cmd_docs)

    for command in ("inspect", "create"):
        sp = sub.add_parser(
            command,
            help="describe a table"
            if command == "inspect"
            else "build an editable figure from a table",
        )
        sp.add_argument("data", help="UTF-8 CSV, TSV, or JSON records/columns")
        sp.add_argument(
            "--format",
            choices=("csv", "tsv", "json"),
            help="override the filename extension",
        )
        sp.add_argument(
            "--text",
            action="append",
            default=[],
            metavar="COLUMN",
            help="keep a delimited column as text",
        )
        sp.add_argument(
            "--missing",
            action="append",
            default=[],
            metavar="TOKEN",
            help="additional missing token for delimited input",
        )
        sp.add_argument(
            "--json", action="store_true", help="write a machine-readable result"
        )
        if command == "create":
            sp.add_argument("--kind", choices=KINDS, required=True)
            sp.add_argument(
                "--x",
                required=True,
                metavar="COLUMN",
                help="horizontal role; observations for hist or one-column box",
            )
            sp.add_argument(
                "--y",
                metavar="COLUMN",
                help="vertical role; categories for barh; omit for hist",
            )
            sp.add_argument(
                "--group",
                metavar="COLUMN",
                help="series identifier, not an aggregation",
            )
            sp.add_argument("--title")
            sp.add_argument(
                "--xlabel", help="horizontal axis label, including known units"
            )
            sp.add_argument(
                "--ylabel", help="vertical axis label, including known units"
            )
            sp.add_argument(
                "-o", "--out", required=True, help="destination .mplot.json"
            )
        sp.set_defaults(func=_cmd_table)

    sp = sub.add_parser("validate", help="validate a saved .mplot.json spec")
    sp.add_argument("spec", help="path to a .mplot.json file")
    sp.add_argument(
        "--json", action="store_true", help="write a machine-readable result"
    )
    sp.add_argument(
        "--strict-fields", action="store_true", help="reject unknown model fields"
    )
    sp.set_defaults(func=_cmd_validate)

    sp = sub.add_parser("render", help="render a saved spec to PNG/PDF/SVG/PGF")
    sp.add_argument("spec", help="path to a .mplot.json file")
    sp.add_argument("out", help="output path (.png/.pdf/.svg/.pgf)")
    sp.add_argument(
        "--json", action="store_true", help="write a machine-readable result"
    )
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

    sp = sub.add_parser("view", help="preview a saved figure inline in the terminal")
    sp.add_argument("spec", help="path to a .mplot.json file (read only)")
    sp.add_argument(
        "--mode",
        choices=VIEW_MODES,
        default="auto",
        help="auto detects graphics; text is plain; kitty needs a direct terminal",
    )
    sp.set_defaults(func=_cmd_view)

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

    sp = sub.add_parser(
        "apply", help="apply a JSON action or ordered action array atomically"
    )
    sp.add_argument("spec", help="input .mplot.json spec")
    sp.add_argument(
        "action", help="file containing a JSON action object or non-empty array"
    )
    sp.add_argument(
        "--json", action="store_true", help="write a machine-readable result"
    )
    sp.add_argument("-o", "--out", required=True, help="output .mplot.json spec")
    sp.set_defaults(func=_cmd_apply)

    sp = sub.add_parser(
        "migrate", help="upgrade a saved spec to the current SPEC_VERSION"
    )
    sp.add_argument("spec", help="path to a .mplot.json file")
    sp.add_argument("-o", "--out", required=True, help="output path")
    sp.add_argument(
        "--json", action="store_true", help="write a machine-readable result"
    )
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
    tokens = sys.argv[1:] if argv is None else argv
    options = tokens[: tokens.index("--")] if "--" in tokens else tokens
    machine = "--json" in options
    parser = build_parser(machine=machine)
    command = tokens[0] if tokens else "mudplot"
    try:
        args = parser.parse_args(tokens)
    except CliProblem as exc:
        return machine_failure(command, exc)
    try:
        return args.func(args)
    except _USER_ERRORS as e:
        if machine:
            if not isinstance(e, CliProblem) or not e.invalid:
                print(f"error: {e}", file=sys.stderr)
            return machine_failure(command, e)
        print(f"error: {e}", file=sys.stderr)
        for note in getattr(e, "__notes__", ()):
            print(f"note: {note}", file=sys.stderr)
        return 1
    except Exception:
        if not machine:
            raise
        return machine_failure(
            command, CliProblem("internal", "unexpected internal error")
        )


if __name__ == "__main__":
    raise SystemExit(main())
