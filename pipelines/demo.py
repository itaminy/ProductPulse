"""Seed a dedicated demo database using the existing generator and ETL."""
import argparse
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines.__main__ import run_etl
from synthetic.__main__ import generate
from synthetic.config import Config


def seed(root, size, database_url):
    source = root / size / "clean"
    if not source.exists():
        source.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=source.parent) as temporary:
            generated = Path(temporary) / "generated"
            generate(Config(size=size), generated, formats=("parquet",), mode="clean")
            try:
                (generated / "clean").rename(source)
            except OSError:
                if not (source / "manifest.json").is_file():
                    raise
    return run_etl(source, "parquet", database_url, isolated_demo=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=("small", "medium", "full"), default="small")
    parser.add_argument("--root", type=Path, default=Path("/datasets"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(seed(args.root, args.size, os.environ["DATABASE_URL"]), indent=2))


if __name__ == "__main__":
    main()
