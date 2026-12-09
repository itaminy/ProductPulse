import json
from types import SimpleNamespace

import pytest

from cases.ga4_ecommerce.bigquery_run import REPORTS, budget, dry_run


def test_dry_runs_are_read_only_and_budget_checks_total_and_sql_hash(tmp_path):
    class Client:
        def __init__(self):
            self.queries = []

        def query(self, sql, *, job_config, job_retry):
            assert job_config.dry_run
            assert not job_config.use_query_cache
            assert job_retry is None
            self.queries.append(sql)
            return SimpleNamespace(total_bytes_processed=1000)

    client = Client()
    plan_path = tmp_path / "plan.json"
    dry_run(client, SimpleNamespace, plan_path)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    assert len(client.queries) == len(REPORTS) == 12
    assert plan["estimated_bytes"] == 12_000
    cap = plan["sum_of_caps"]
    assert sum(budget(plan, cap).values()) == cap
    with pytest.raises(ValueError, match="exceeds"):
        budget(plan, cap - 1)
    plan["reports"]["quality"]["sql_sha256"] = "stale"
    with pytest.raises(ValueError, match="SQL has changed"):
        budget(plan, cap)
