"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from powr import __version__, config


def _ok(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'ok' if ok else 'FAIL'}] {label}{': ' + detail if detail else ''}")
    return ok


def cmd_doctor(args: argparse.Namespace) -> int:
    """Check tools, flags, retention and configuration."""
    good = True
    print("tools")
    for tool in ("git", "gh", "npx", "uvx"):
        good &= _ok(tool, shutil.which(tool) is not None)
    gh = subprocess.run(["gh", "auth", "status"], capture_output=True)
    good &= _ok("gh authenticated", gh.returncode == 0)
    helptext = subprocess.run(["npx", "-y", "jscpd@5.4.4", "--help"], capture_output=True).stdout.decode()
    for flag in ("--baseline-from-ref", "--new-only", "--kind", "--reporters"):
        good &= _ok(f"jscpd {flag}", flag in helptext)
    ots = subprocess.run(
        ["uvx", "--python", "3.12", "--from", "opentimestamps-client==0.8.0", "ots", "--version"], capture_output=True
    )
    good &= _ok("opentimestamps client", ots.returncode == 0, ots.stdout.decode().strip())

    print("log retention")
    settings = Path("~/.claude/settings.json").expanduser()
    days = json.loads(settings.read_text()).get("cleanupPeriodDays") if settings.exists() else None
    good &= _ok("cleanupPeriodDays >= 365", isinstance(days, int) and days >= 365, str(days))

    print("configuration")
    cfg_path = config.vault() / "config.toml"
    if not _ok("vault config", cfg_path.exists(), str(cfg_path)):
        return 1
    cfg = config.load()
    for name, prof in cfg.profiles.items():
        for repo in prof.repos:
            good &= _ok(f"{name}/{repo.key} clone", (repo.path / ".git").exists() or repo.path.suffix == ".git")
        for src in prof.session_sources:
            good &= _ok(f"{name} session source", src.exists(), src.name)
    print("all checks passed" if good else "some checks failed")
    return 0 if good else 1


def cmd_archive(args: argparse.Namespace) -> int:
    from powr.ingest.pipeline import archive_sessions

    cfg = config.load()
    print(json.dumps(archive_sessions(cfg.profile(args.profile)), indent=2))
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    from powr.ingest.pipeline import ingest

    cfg = config.load()
    print(json.dumps(ingest(cfg, cfg.profile(args.profile), fetch=not args.no_fetch, refresh_prs=args.refresh_prs), indent=2))
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    from powr.durability.metrics import analyze

    cfg = config.load()
    print(json.dumps(analyze(cfg, cfg.profile(args.profile), with_duplication=not args.no_duplication), indent=2))
    return 0


def cmd_ownership(args: argparse.Namespace) -> int:
    from powr.ownership.pipeline import run

    cfg = config.load()
    print(json.dumps(run(cfg, cfg.profile(args.profile), online=not args.offline), indent=2))
    return 0


def cmd_seal(args: argparse.Namespace) -> int:
    from powr.seal.epoch import seal

    cfg = config.load()
    print(json.dumps(seal(cfg, cfg.profile(args.profile), stamp=not args.no_stamp), indent=2))
    return 0


def cmd_upgrade(args: argparse.Namespace) -> int:
    from powr.seal.epoch import upgrade_timestamps

    cfg = config.load()
    print(json.dumps(upgrade_timestamps(cfg.profile(args.profile)), indent=2))
    return 0


def cmd_anchor_eas(args: argparse.Namespace) -> int:
    from powr.seal import anchor_eas

    cfg = config.load()
    profile = cfg.profile(args.profile)
    result = {"attest": anchor_eas.attest(profile, args.network)}
    if args.timestamp:
        result["timestamp"] = anchor_eas.timestamp(profile, args.network)
    print(json.dumps(result, indent=2))
    return 0


def cmd_attach_zktls(args: argparse.Namespace) -> int:
    from powr.seal import zktls

    cfg = config.load()
    print(json.dumps(zktls.attach(cfg.profile(args.profile), Path(args.file), args.provider, args.claim), indent=2))
    return 0


def cmd_present(args: argparse.Namespace) -> int:
    from powr.seal.epoch import present

    cfg = config.load()
    print(json.dumps(present(cfg.profile(args.profile), Path(args.out), args.disclose, args.unit), indent=2))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    from powr.verify.verifier import verify_bundle

    report, _ = verify_bundle(Path(args.bundle), check_ots_status=args.ots_status)
    print(report.render())
    return 0 if report.ok else 1


def cmd_publish(args: argparse.Namespace) -> int:
    from powr.deliver.publish import publish

    cfg = config.load()
    base_url = args.base_url or cfg.publish_base_url
    if not base_url:
        raise SystemExit("set [publish] base_url in the vault config or pass --base-url")
    result = publish(cfg, cfg.profile(args.profile), Path(args.out), base_url.rstrip("/"), dry_run=args.dry_run)
    print(json.dumps(result, indent=2))
    return 1 if result["leak_hits"] else 0


def cmd_serve(args: argparse.Namespace) -> int:
    import tempfile

    from powr.deliver.mcp_server import build_server
    from powr.seal.epoch import present

    if args.bundle:
        bundle = Path(args.bundle)
    else:  # serve a profile straight from the vault, with nothing disclosed
        cfg = config.load()
        bundle = Path(tempfile.mkdtemp(prefix="powr-bundle-"))
        present(cfg.profile(args.profile), bundle)
    build_server(bundle).run()
    return 0


def cmd_leak_check(args: argparse.Namespace) -> int:
    from powr.deliver import leak_guard

    repo_root = Path.cwd()
    if args.install_hook:
        hook_path = leak_guard.install_hook(repo_root, args.install_hook, force=args.force)
        print(json.dumps({"installed_hook": str(hook_path)}, indent=2))
        return 0
    terms = leak_guard.load_vault_terms(require_vault=args.require_vault)
    if args.staged:
        result = leak_guard.scan_staged(repo_root, terms)
    elif args.paths:
        result = leak_guard.scan_paths([Path(p) for p in args.paths], repo_root, terms)
    else:
        result = leak_guard.scan_tracked(repo_root, terms)
    print(json.dumps(result, indent=2))
    return 1 if result["hits"] else 0


def cmd_ontology(args: argparse.Namespace) -> int:
    from datetime import date

    from powr.ontology import coverage, schema

    action = args.ontology_cmd
    if action == "validate":
        errors = schema.validate()
        print(json.dumps({"ok": not errors, "errors": errors}, indent=2))
        return 0 if not errors else 1
    if action == "coverage":
        if args.profile:
            cfg = config.load()
            result = coverage.analyze_profile(cfg.profile(args.profile))
        else:
            result = coverage.analyze_repo(Path(args.repo).resolve())
        print(json.dumps(result, indent=2))
        return 0
    if action == "distance":
        ont = schema.load()
        res = ont.distance(args.tech_a, args.tech_b)
        if res is None:
            print(json.dumps({"error": "unknown_technology", "a": args.tech_a, "b": args.tech_b}, indent=2))
            return 1
        print(json.dumps(res.to_dict(), indent=2))
        return 0
    if action == "check-years":
        ont = schema.load()
        as_of: date | None = None
        if args.as_of:
            parts = args.as_of.split("-")
            as_of = date(int(parts[0]), int(parts[1]) if len(parts) > 1 else 1, int(parts[2]) if len(parts) > 2 else 1)
        res = ont.check_years(args.tech, args.years, as_of=as_of)
        if res is None:
            print(json.dumps({"error": "unknown_technology", "technology": args.tech}, indent=2))
            return 1
        print(json.dumps(res.to_dict(), indent=2))
        return 0 if res.possible else 1
    if action == "export-json":
        ont = schema.load()
        payload = json.dumps(ont.to_json_dict(), indent=2, sort_keys=True) + "\n"
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(payload, encoding="utf-8")
            print(json.dumps({"written": str(out_path), "technologies": len(ont.technologies)}, indent=2))
        else:
            print(payload, end="")
        return 0
    return 1


def cmd_inspect(args: argparse.Namespace) -> int:
    from powr.ownership.working_style import inspect_repo

    emails = {e.lower() for e in args.email} if args.email else None
    dossier = inspect_repo(Path(args.repo), author_emails=emails)
    payload = json.dumps(dossier, indent=2, sort_keys=True) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")
        print(json.dumps({"written": str(out_path), "schema": dossier["schema"]}, indent=2))
    else:
        print(payload, end="")
    return 0


def _parse_as_of(value: str | None):
    from datetime import date

    if not value:
        return None
    parts = value.split("-")
    return date(int(parts[0]), int(parts[1]) if len(parts) > 1 else 1, int(parts[2]) if len(parts) > 2 else 1)


def cmd_check_jd(args: argparse.Namespace) -> int:
    from powr.demand.translator import translate_jd

    if args.file and args.file != "-":
        text = Path(args.file).read_text(encoding="utf-8")
    else:
        text = sys.stdin.read()
    spec = translate_jd(text, as_of=_parse_as_of(args.as_of), title=args.title)
    payload = json.dumps(spec, indent=2, sort_keys=True) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")
        print(json.dumps({
            "written": str(out_path),
            "schema": spec["schema"],
            "problems": spec["problems"],
            "impossibleAsks": len(spec["impossibleAsks"]),
            "diagnostics": len(spec["diagnostics"]),
        }, indent=2))
    else:
        print(payload, end="")
    return 0


def cmd_match(args: argparse.Namespace) -> int:
    from powr.match.ats_baseline import compare_ats_vs_powr
    from powr.match.engine import rank_dossiers
    from powr.match.interview_brief import generate_brief

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    candidates = []
    for idx, p in enumerate(args.dossier, start=1):
        fp = Path(p)
        dossier = json.loads(fp.read_text(encoding="utf-8"))
        cid = fp.stem or f"candidate_{idx}"
        candidates.append({"id": cid, "label": cid, "dossier": dossier})

    if args.ats_compare:
        if not args.jd_file:
            raise SystemExit("--ats-compare requires --jd-file pointing to the raw posting text")
        jd_text = Path(args.jd_file).read_text(encoding="utf-8")
        output = compare_ats_vs_powr(jd_text, spec, candidates)
    else:
        output = {
            "schema": "powr-match-batch/1",
            "matches": rank_dossiers(spec, [(c["id"], c["dossier"]) for c in candidates]),
        }

    if args.brief:
        output["interviewBriefs"] = {c["id"]: generate_brief(c["dossier"], spec=spec) for c in candidates}
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


def cmd_brief(args: argparse.Namespace) -> int:
    from powr.match.interview_brief import generate_brief

    dossier = json.loads(Path(args.dossier).read_text(encoding="utf-8"))
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8")) if args.spec else None
    print(json.dumps(generate_brief(dossier, spec=spec, max_prompts=args.max_prompts), indent=2, sort_keys=True))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    from powr.match.demo_fixtures import DEMO_JDS, build_demo_bundle, run_demo_scenario

    if args.export_json:
        bundle = build_demo_bundle()
        out_path = Path(args.export_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(bundle, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({"written": str(out_path), "scenarios": sorted(DEMO_JDS), "personas": len(bundle["personas"])}, indent=2))
        return 0
    result = run_demo_scenario(args.scenario)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="powr", description="Verifiable developer proof-of-work")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="check tools, flags, retention and configuration").set_defaults(fn=cmd_doctor)

    p = sub.add_parser("archive", help="copy agent session logs into the vault and write a manifest")
    p.add_argument("--profile", default="private")
    p.set_defaults(fn=cmd_archive)

    p = sub.add_parser("ingest", help="index delivery units and attribute session turns")
    p.add_argument("--profile", default="private")
    p.add_argument("--no-fetch", action="store_true", help="do not fetch the mirrors from the forge")
    p.add_argument("--refresh-prs", action="store_true", help="re-download pull request metadata")
    p.set_defaults(fn=cmd_ingest)

    p = sub.add_parser("analyze", help="measure rework, cascades and duplication; write unit records and epochs")
    p.add_argument("--profile", default="private")
    p.add_argument("--no-duplication", action="store_true", help="skip clone detection (the slowest step)")
    p.set_defaults(fn=cmd_analyze)

    p = sub.add_parser("ownership", help="technology ownership (commit share, DOA, active quarters) and shipping signals")
    p.add_argument("--profile", default="private")
    p.add_argument("--offline", action="store_true", help="skip forge API calls (deployments, reviews)")
    p.set_defaults(fn=cmd_ownership)

    p = sub.add_parser("seal", help="sign and timestamp every closed, unsealed monthly epoch")
    p.add_argument("--profile", default="private")
    p.add_argument("--no-stamp", action="store_true", help="do not submit hashes to OpenTimestamps calendars")
    p.set_defaults(fn=cmd_seal)

    p = sub.add_parser("upgrade-timestamps", help="fetch completed Bitcoin attestations for pending timestamp proofs")
    p.add_argument("--profile", default="private")
    p.set_defaults(fn=cmd_upgrade)

    p = sub.add_parser("anchor-eas", help="sign an Ethereum (EAS on Base) attestation chain for sealed epochs")
    p.add_argument("--profile", default="private")
    p.add_argument("--network", default="base-sepolia", choices=["base-sepolia", "base"])
    p.add_argument("--timestamp", action="store_true", help="also put the attestation UIDs on chain (needs a funded wallet)")
    p.set_defaults(fn=cmd_anchor_eas)

    p = sub.add_parser("attach-zktls", help="record a zkTLS proof you generated next to the sealed chain")
    p.add_argument("--profile", default="private")
    p.add_argument("--file", required=True)
    p.add_argument("--provider", required=True, choices=["tlsnotary", "reclaim"])
    p.add_argument("--claim", default="github_contribution_totals", choices=["github_contribution_totals", "provider_usage_total"])
    p.set_defaults(fn=cmd_attach_zktls)

    p = sub.add_parser("present", help="export a presentation bundle with only the chosen disclosures")
    p.add_argument("--profile", default="private")
    p.add_argument("--out", required=True)
    p.add_argument("--disclose", action="append", default=[], help="concealed claim to reveal (repeatable)")
    p.add_argument("--unit", action="append", default=[], help="unit id to reveal with an inclusion proof (repeatable)")
    p.set_defaults(fn=cmd_present)

    p = sub.add_parser("verify", help="verify a presentation bundle; needs no vault or repository access")
    p.add_argument("bundle")
    p.add_argument("--ots-status", action="store_true", help="also ask the OpenTimestamps client for attestation status")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("publish", help="build the public site for a public profile, refusing on any private string")
    p.add_argument("--profile", default="public")
    p.add_argument("--out", default="site")
    p.add_argument("--base-url")
    p.add_argument("--dry-run", action="store_true", help="build and leak-check without writing the site")
    p.set_defaults(fn=cmd_publish)

    p = sub.add_parser("serve", help="run the read-only MCP server over stdio")
    p.add_argument("--bundle", help="a presentation bundle directory")
    p.add_argument("--profile", default="private", help="serve this profile from the vault when no bundle is given")
    p.set_defaults(fn=cmd_serve)

    p = sub.add_parser("leak-check", help="scan repository files for private terms, secrets, emails, and local paths")
    p.add_argument("paths", nargs="*", help="files or directories to scan (defaults to git-tracked files)")
    p.add_argument("--staged", action="store_true", help="scan git-staged blobs from the index")
    p.add_argument("--require-vault", action="store_true", help="fail if $POWR_HOME/config.toml is missing")
    p.add_argument("--install-hook", choices=["pre-commit", "pre-push"], help="install a git hook in this repository")
    p.add_argument("--force", action="store_true", help="overwrite an existing non-powr git hook")
    p.set_defaults(fn=cmd_leak_check)

    ont_p = sub.add_parser("ontology", help="validate, query, export, or check coverage against the shared ontology")
    ont_sub = ont_p.add_subparsers(dest="ontology_cmd", required=True)
    ont_sub.add_parser("validate", help="validate rules/*.toml referential integrity and fingerprinter coverage")
    cov_p = ont_sub.add_parser("coverage", help="report ontology coverage and untagged third-party imports")
    cov_p.add_argument("--repo", default=".", help="local repository path to inspect (default: current directory)")
    cov_p.add_argument("--profile", help="configured vault profile to inspect instead of --repo")
    dist_p = ont_sub.add_parser("distance", help="compute semantic distance between two technologies")
    dist_p.add_argument("tech_a")
    dist_p.add_argument("tech_b")
    yr_p = ont_sub.add_parser("check-years", help="check whether a requested years-of-experience ask is possible")
    yr_p.add_argument("tech")
    yr_p.add_argument("years", type=float)
    yr_p.add_argument("--as-of", help="reference date YYYY-MM or YYYY-MM-DD (default: today)")
    exp_p = ont_sub.add_parser("export-json", help="export the shared ontology as JSON for browser or external tools")
    exp_p.add_argument("--out", help="output JSON path (defaults to stdout)")
    ont_p.set_defaults(fn=cmd_ontology)

    p = sub.add_parser("inspect", help="zero-config local repo inspection emitting a powr-dossier/1 JSON")
    p.add_argument("--repo", default=".", help="local git repository path (default: current directory)")
    p.add_argument("--email", action="append", default=[], help="filter attribution to commit email(s) (repeatable)")
    p.add_argument("--out", help="write dossier JSON to this file instead of stdout")
    p.set_defaults(fn=cmd_inspect)

    p = sub.add_parser("check-jd", help="translate a raw job posting or problem statement into a powr-problem-spec/1 JSON")
    p.add_argument("file", nargs="?", default="-", help="path to JD text file, or '-' / omit to read stdin")
    p.add_argument("--title", help="explicit job title override for diagnostic role-mismatch checks")
    p.add_argument("--as-of", help="reference date YYYY-MM or YYYY-MM-DD for impossible-ask checks")
    p.add_argument("--out", help="write problem spec JSON to this file instead of stdout")
    p.set_defaults(fn=cmd_check_jd)

    p = sub.add_parser("match", help="match one or more powr-dossier/1 JSONs against a powr-problem-spec/1")
    p.add_argument("--spec", required=True, help="path to powr-problem-spec/1 JSON")
    p.add_argument("--dossier", action="append", required=True, help="path to powr-dossier/1 JSON (repeatable)")
    p.add_argument("--jd-file", help="raw JD text file (required with --ats-compare)")
    p.add_argument("--ats-compare", action="store_true", help="include side-by-side plain Keyword ATS comparison")
    p.add_argument("--brief", action="store_true", help="include Explain-Your-Work interview prompts per candidate")
    p.set_defaults(fn=cmd_match)

    p = sub.add_parser("brief", help="generate deterministic Explain-Your-Work interview prompts from a dossier")
    p.add_argument("--dossier", required=True, help="path to powr-dossier/1 JSON")
    p.add_argument("--spec", help="optional path to powr-problem-spec/1 JSON for problem context")
    p.add_argument("--max-prompts", type=int, default=3, help="maximum prompts to emit (default: 3)")
    p.set_defaults(fn=cmd_brief)

    p = sub.add_parser("demo", help="run the 4-persona Keyword ATS vs. powr Kill-Shot demo or export demo JSON")
    p.add_argument(
        "--scenario",
        default="misdiagnosed_data_scientist",
        choices=["misdiagnosed_data_scientist", "impossible_ai_platform", "wishlist_k8s_backend"],
        help="demo scenario to run",
    )
    p.add_argument("--export-json", help="write full demo bundle JSON (all personas + scenarios) to this path")
    p.set_defaults(fn=cmd_demo)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
