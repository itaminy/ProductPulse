"""Provision fresh CI databases on a dedicated runner PostgreSQL service."""
import argparse
import os
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import make_url

from pipelines.demo import seed

TEST_DATABASES = {
    "TEST_DATABASE_URL": "pp_ci_structure",
    "TEST_ETL_DATABASE_URL": "pp_ci_etl",
    "TEST_ANALYTICS_DATABASE_URL": "pp_ci_analytics",
    "TEST_API_DATABASE_URL": "pp_ci_medium",
    "TEST_API_EMPTY_DATABASE_URL": "pp_ci_empty",
    "TEST_API_UNMIGRATED_DATABASE_URL": "pp_ci_unmigrated",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("backend", "e2e"))
    args = parser.parse_args()
    if os.getenv("GITHUB_ACTIONS") != "true":
        parser.error("This helper expects a disposable GitHub Actions service database.")
    base = make_url(os.environ["CI_DATABASE_URL"])
    databases = TEST_DATABASES if args.suite == "backend" else {"SMALL_DB": "pp_ci_small", "MEDIUM_DB": "pp_ci_medium"}
    dsn = base.set(drivername="postgresql").render_as_string(hide_password=False)
    urls = {}
    with psycopg.connect(dsn, autocommit=True) as connection:
        for variable, name in databases.items():
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            url = base.set(database=name).render_as_string(hide_password=False)
            urls[variable] = url
            if name != "pp_ci_unmigrated":
                os.environ["DATABASE_URL"] = url
                command.upgrade(Config("alembic.ini"), "head")
            if name in ("pp_ci_small", "pp_ci_medium"):
                seed(Path(".tmp-db/ci-datasets"), name.removeprefix("pp_ci_"), url)
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as stream:
        for variable, url in urls.items():
            stream.write(f"{variable}={url}\n")
        if args.suite == "backend":
            stream.write(f"DATABASE_URL={urls['TEST_DATABASE_URL']}\n")


if __name__ == "__main__":
    main()
