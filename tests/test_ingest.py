from __future__ import annotations

from powr.ingest import pricing
from powr.ingest.pipeline import ingest
from powr.ingest.sessions import command_evidence
from powr.util import connect

TOK = "(t.input + t.cache_read + t.cache_write_5m + t.cache_write_1h + t.output)"


def test_units_indexed(fixture):
    con = connect(fixture["profile"].db_path, read_only=True)
    kinds = dict(con.execute("SELECT kind || ':' || actor, count(*) FROM units GROUP BY 1").fetchall())
    assert kinds["pr_merge:me"] == 12  # 1, 3, 4, 6, 7, 8, 12, 20, 21, 22, 24, 26
    assert kinds["pr_merge:other"] == 7  # 2, 5, 9, 10, 15, 23, 25
    assert kinds["pr_squash:me"] == 1  # 13
    assert kinds["pr_merge:bot"] == 1  # 11
    assert kinds["direct_push:me"] == 1
    assert kinds["direct_push:other"] == 23  # initial commit, Cy's bump, readme update, 20 infra commits
    assert con.execute("SELECT ticket FROM units WHERE number = 6").fetchone()[0] == "WID-9"
    assert con.execute("SELECT state FROM unmerged_prs WHERE number = 14").fetchone()[0] == "OPEN"


def test_streaming_duplicates_are_merged(fixture):
    con = connect(fixture["profile"].db_path, read_only=True)
    # s1 has four responses written on seven lines, and its subagent one more.
    assert con.execute("SELECT count(*) FROM turns WHERE session_id = 's1'").fetchone()[0] == 5


def test_attribution_buckets(fixture):
    con = connect(fixture["profile"].db_path, read_only=True)
    got = dict(con.execute(f"SELECT a.bucket, sum({TOK}) FROM turns t JOIN attribution a USING (key) GROUP BY 1").fetchall())
    assert got == {k: v for k, v in fixture["tokens_by_bucket"].items() if v}
    per_unit = dict(
        con.execute(f"SELECT a.unit_id, sum({TOK}) FROM turns t JOIN attribution a USING (key) "
                    "WHERE a.unit_id IS NOT NULL GROUP BY 1").fetchall()
    )
    assert per_unit == fixture["tokens_by_unit"]


def test_subagent_inherits_parent_target(fixture):
    con = connect(fixture["profile"].db_path, read_only=True)
    row = con.execute("SELECT a.unit_id, a.method FROM turns t JOIN attribution a USING (key) WHERE t.agent_id = 'agent-a1'").fetchone()
    assert row == ("widgets#1", "carry")


def test_cross_checks(fixture):
    s = fixture["ingest"]
    assert s["crosscheck_branch_vs_pr_create"]["turns"] == s["crosscheck_branch_vs_pr_create"]["agree"] > 0
    assert s["crosscheck_file_overlap"]["units_overlap_zero"] == 0
    assert s["crosscheck_file_overlap"]["units_with_edits"] == 2  # PR 1 and PR 4


def test_ingest_is_idempotent(fixture):
    again = ingest(fixture["cfg"], fixture["profile"])
    assert again == fixture["ingest"]


def test_pricing_long_context_and_modifiers():
    table = pricing.load()
    assert table is not None
    tokens = {"input": 1_000_000, "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0, "output": 0}
    assert table.usd("claude-opus-5-5", tokens) == 4.0
    assert table.usd("claude-opus-5-5", tokens, speed="fast") == 8.0
    assert round(table.usd("claude-opus-5-5", tokens, geo="us"), 6) == 4.4
    assert table.usd("claude-haiku-5-5", tokens) == 0.5  # prompt over 100k tokens
    assert table.usd("claude-haiku-5-5", {**tokens, "input": 50_000}) == 0.005
    assert table.usd("no-such-model", tokens) is None


def test_worktree_command_forms():
    assert command_evidence("git worktree add ../w-a -b me/a origin/main") == [("wt_add", "w-a", "me/a"), ("dir", "w-a", "")]
    assert ("wt_add", "w-b", "feat/b") in command_evidence("git -C /x worktree add /ws/w-b feat/b && cd /ws/w-b")
    assert ("wt_add", "w-c", "w-c") in command_evidence("git worktree add ../w-c")
    assert ("push", "me/a", "") in command_evidence("git push -u origin me/a")
    assert ("pr_create", "me/a", "") in command_evidence("gh pr create --head me/a --title t")
