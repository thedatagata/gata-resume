# powr

Verifiable proof-of-work resume analyzer, growing into a closed loop between hiring organizations and applicants. Before starting work, read `ROADMAP.md` for decisions and the build order, and `README.md` for the method and commands. The next piece of work is the first unfinished step in the roadmap's build order.

## Commands

- `uv run pytest` runs the tests against a generated fixture repository.
- `uv run ruff check src tests` lints.
- `uv run powr doctor` checks tools, configuration and log retention.

## Rules

- This repository is public. Never commit anything derived from a private repository: organization, repository, branch, ticket or customer names, paths, or metrics. Private outputs live in the vault (`$POWR_HOME`, default `~/.powr`), never in this tree.
- Before pushing, scan the files to be committed against `powr.deliver.publish.leak_terms(config.load())`, and for secrets, email addresses and local paths. Push only if there are no hits.
- Sealed epochs are immutable. Never delete or rewrite a `seal/` directory in the vault, or the signing keys. `powr seal` only adds months.
- Tests must not depend on private data.
- Update `ROADMAP.md` when a roadmap item is finished or the direction changes.
