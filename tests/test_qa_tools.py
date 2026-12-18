import pandas as pd
import pytest

from reliability import qa_tools as q


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    c = q.open_db(tmp_path_factory.mktemp("qa") / "qa.duckdb")
    yield c
    c.close()


def test_every_table_loads_with_csv_row_count(con):
    for name, t in q.TABLES.items():
        expected = len(pd.read_csv(q.ROOT / t["path"]))
        assert con.execute(f"SELECT count(*) FROM {name}").fetchone()[0] == expected, name


def test_list_tables_names_every_table(con):
    lines = q.list_tables(con).splitlines()
    assert [line.split(" (")[0] for line in lines] == list(q.TABLES)  # one line per table, starting with its name


def test_describe_table_columns_and_sample(con):
    out = q.describe_table(con, "ew_lead_times")
    assert "serial_number VARCHAR" in out
    assert "Sample rows:" in out
    assert len(out.split("Sample rows:\n")[1].splitlines()) == 1 + q.SAMPLE_ROWS  # header + rows


def test_describe_unknown_table_is_error(con):
    assert q.describe_table(con, "drive_stats").startswith("ERROR: unknown table")


def test_run_sql_caps_rows_and_says_so(con):
    out = q.run_sql(con, "SELECT * FROM model_quarter_afr").splitlines()
    assert len(out) == 1 + q.MAX_ROWS + 1  # header + rows + truncation note
    assert out[-1].startswith("(truncated")


def test_run_sql_exact_cap_is_not_truncated(con):
    out = q.run_sql(con, f"SELECT * FROM model_quarter_afr LIMIT {q.MAX_ROWS}").splitlines()
    assert len(out) == 1 + q.MAX_ROWS
    assert "truncated" not in out[-1]


def test_run_sql_matches_pandas(con):
    df = pd.read_csv(q.ROOT / q.TABLES["model_quarter_afr"]["path"])
    out = q.run_sql(con, "SELECT sum(failures) AS f FROM model_quarter_afr WHERE quarter = 'Q2_2026'")
    assert out.splitlines()[1] == str(df.loc[df["quarter"] == "Q2_2026", "failures"].sum())


def test_run_sql_returns_error_text(con):
    out = q.run_sql(con, "SELECT no_such_column FROM fleet_reliability")
    assert out.startswith("ERROR:") and "no_such_column" in out


@pytest.mark.parametrize("sql", [
    "SELECT * FROM read_csv_auto('pyproject.toml')",  # read a file outside the tables
    "COPY fleet_reliability TO 'leak.csv'",  # write a file
    "SET enable_external_access = true",  # undo the lockdown
    "DROP TABLE fleet_reliability",
    "INSERT INTO ew_tradeoff SELECT * FROM ew_tradeoff",
    "CREATE TABLE x AS SELECT 1",
    "ATTACH 'other.duckdb'",
])
def test_run_sql_is_read_only(con, sql, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert q.run_sql(con, sql).startswith("ERROR:")
    assert list(tmp_path.iterdir()) == []
    assert con.execute("SELECT count(*) FROM fleet_reliability").fetchone()[0] == 66
