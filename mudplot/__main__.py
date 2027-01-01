"""Command-line interface for mudplot.

Use ``inspect`` and ``create`` to start from a table, ``apply`` for one or
more edits, ``validate`` and ``lint`` to check a saved spec, and ``render`` to
export it. ``bundle build`` and ``bundle verify`` hand off a paper's figures.
``capabilities`` describes the installed engine.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, cast

from ._cli_result import (
    KINDS,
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
    from ._cli_table import create_spec, date_like, describe, read_styles, read_table
    from .io import save_spec

    if args.command == "create":
        styled = [] if args.series_styles is None else [args.series_styles]
        distinct_output(args.out, args.data, *styled)
    columns = read_table(
        args.data, format=args.format, text=args.text, missing=args.missing
    )
    if args.command == "inspect":
        summary = describe(columns)
        if args.json:
            return json_result("inspect", "ok", table=summary)
        print(f"{summary['rows']} rows")
        for column in summary["columns"]:
            kind = column["type"] + (" (ISO dates)" if "iso_dates" in column else "")
            print(f"{column['name']}: {kind}; missing={column['missing']}")
        return 0
    spec = create_spec(
        columns,
        kind=args.kind,
        x=args.x,
        y=args.y,
        group=args.group,
        lower=args.lower,
        upper=args.upper,
        facet=args.facet,
        date=args.date,
        value_labels=args.value_labels,
        size=args.size,
        legend=args.legend,
        highlight=args.highlight,
        series_styles=(
            None if args.series_styles is None else read_styles(args.series_styles)
        ),
        layout_policy=args.layout_policy,
        style=args.style,
        stroke=args.stroke,
        title=args.title,
        xlabel=args.xlabel,
        ylabel=args.ylabel,
    )
    save_spec(spec, args.out)
    notices = []
    if args.date is None and date_like(columns[args.x]):
        notices.append(
            {
                "code": "iso-dates",
                "message": "--x holds ISO dates, drawn as plain text in table order; "
                "add --date for a time axis",
                "location": {"column": args.x},
            }
        )
    if args.json:
        return json_result(
            "create",
            "ok",
            outputs=[str(args.out)],
            **({"notices": notices} if notices else {}),
        )
    for notice in notices:
        print(f"note: {notice['message']}", file=sys.stderr)
    return _written(args, args.out)


def _written(args: argparse.Namespace, path, **fields) -> int:
    if args.json:
        return json_result(args.command, "ok", outputs=[str(path)], **fields)
    print(f"wrote {path}", file=sys.stderr)
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    from .io import load_spec
    from .validate import validate

    spec = load_spec(args.spec)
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
    from .io import load_spec

    spec = load_spec(args.spec)

    from ._render import _preview_dpi, _save_destination, save
    from .validate import assert_valid

    destination = _save_destination(args.out)
    distinct_output(destination, args.spec)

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


def _cmd_lint(args: argparse.Namespace) -> int:
    from ._lint import LintIssue, LintReport, lint_figure
    from .io import _InvalidSpecError, load_spec
    from .spec import _UnknownFieldError

    field = None
    try:
        spec = load_spec(args.spec)
    except _UnknownFieldError as error:
        field = error.path
        issue = LintIssue(
            "error", str(error), "unknown-field", "Rename or remove this field."
        )
        report = LintReport((issue,))
    except _InvalidSpecError as error:
        raise CliProblem("invalid-spec", str(error)) from error
    else:
        report = lint_figure(
            spec,
            journal=args.journal,
            bib=args.bib,
            visual=args.visual or args.layout_policy is not None,
            layout_policy=args.layout_policy,
        )
    if args.json:
        result = report.to_dict()
        if field is not None:
            result["issues"][0]["location"] = {"field": field}
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(report)
    return 0 if report.ok else 1


def _cmd_apply(args: argparse.Namespace) -> int:
    from .actions import action_from_dict
    from .io import _loads_json, load_spec, save_spec
    from .reducer import reduce
    from .spec import _UnknownFieldError
    from .validate import assert_valid

    distinct_output(args.out, args.spec, args.action)
    spec = load_spec(args.spec)
    try:
        payload = _loads_json(Path(args.action).read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise CliProblem(
            "invalid-action-json", "invalid action JSON: expected UTF-8", invalid=True
        ) from exc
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
            label = f"action[{index}]"
            if isinstance(name, str):
                location["action_type"] = name
                label += f" ({name!r})"
            code = "invalid-action"
            if isinstance(exc, _UnknownFieldError):
                code = "unknown-field"
                location["field"] = exc.path
            raise CliProblem(
                code,
                f"{label}: {exc}",
                location=location,
                invalid=True,
            ) from exc
    save_spec(spec, args.out)
    return _written(args, args.out, actions_applied=len(batch))


def _cmd_migrate(args: argparse.Namespace) -> int:
    from .io import load_spec, save_spec
    from .spec import SPEC_VERSION

    distinct_output(args.out, args.spec)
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
    from ._layout import LAYOUT_POLICIES
    from .theme import AVAILABLE_STROKES, AVAILABLE_STYLES
    from .validate import LEGEND_LOCATIONS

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
                "--style",
                choices=AVAILABLE_STYLES,
                help="paper frame and typeface; leaves colours and data unchanged",
            )
            sp.add_argument(
                "--stroke",
                choices=AVAILABLE_STROKES,
                help="line weights for marks, frame and guides, independent of --style",
            )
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
            sp.add_argument(
                "--lower",
                metavar="COLUMN",
                help="lower bound of each value, on the value axis",
            )
            sp.add_argument(
                "--upper",
                metavar="COLUMN",
                help="upper bound of each value, on the value axis",
            )
            sp.add_argument(
                "--facet",
                metavar="COLUMN",
                help="one panel per value, with common axes",
            )
            sp.add_argument(
                "--date",
                nargs="?",
                const="UTC",
                metavar="ZONE",
                help="read --x as ISO dates; dates without a zone use ZONE "
                "(default UTC)",
            )
            sp.add_argument(
                "--value-labels",
                nargs="?",
                const="g",
                metavar="FORMAT",
                help='write each value at its mark, such as ".1f%%" (default g)',
            )
            sp.add_argument(
                "--size",
                nargs=2,
                type=float,
                metavar=("WIDTH", "HEIGHT"),
                help="size in inches",
            )
            sp.add_argument(
                "--legend",
                choices=(*sorted(LEGEND_LOCATIONS), "none"),
                metavar="PLACE",
                help='such as "upper left", "outside top", "direct" (names beside '
                'the curves) or "none"',
            )
            sp.add_argument(
                "--highlight",
                action="append",
                default=[],
                metavar="NAME",
                help="draw this series in the accent colour and the others in grey",
            )
            sp.add_argument(
                "--series-styles",
                metavar="FILE",
                help="JSON object from series name to color, marker, line_style, hatch",
            )
            sp.add_argument(
                "--layout-policy",
                choices=LAYOUT_POLICIES,
                help="sizing policy to store in the figure",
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
        "--strict-fields",
        action="store_true",
        help="reject unknown model fields (default)",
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
    sp.add_argument(
        "--layout-policy",
        choices=(*LAYOUT_POLICIES, "off"),
        help="sizing policy; the default is the one stored in the figure",
    )
    sp.add_argument(
        "--editor-metadata",
        metavar="FILE",
        help="write renderer-bound panel/handle JSON alongside a PNG preview",
    )
    sp.set_defaults(func=_cmd_render)

    sp = sub.add_parser("lint", help="publication and optional rendered visual QA")
    sp.add_argument("spec", help="path to a .mplot.json spec")
    sp.add_argument(
        "--strict-fields",
        action="store_true",
        help="reject unknown model fields (default)",
    )
    sp.add_argument("--journal")
    sp.add_argument(
        "--bib", metavar="FILE", help="check citation keys against a .bib file"
    )
    sp.add_argument("--visual", action="store_true")
    sp.add_argument(
        "--layout-policy",
        choices=(*LAYOUT_POLICIES, "off"),
        help="sizing policy; the default is the one stored in the figure",
    )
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

    from . import _cli_bundle, _cli_view

    _cli_bundle.configure(
        sub.add_parser("bundle", help="build or verify a portable figure archive")
    )
    _cli_view.configure(sub.add_parser("view", help=_cli_view.HELP))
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
            from .io import _InvalidSpecError
            from .spec import _UnknownFieldError
            from .validate import InvalidSpecError

            if not (
                isinstance(e, (_InvalidSpecError, _UnknownFieldError, InvalidSpecError))
                or (isinstance(e, CliProblem) and e.invalid)
            ):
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
