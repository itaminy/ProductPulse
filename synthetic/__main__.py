import argparse
import json
import shutil
import sys
from datetime import date
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from synthetic.config import END, SEED, SIZES, START, Config
from synthetic.export import DatasetWriter, Defects, write_json
from synthetic.simulation import Simulation


def generate(config, output, *, formats=("csv", "parquet"), mode="both", progress=None, defect_count=1):
    if mode not in ("clean", "dirty", "both") or tuple(formats) not in (
        ("csv",), ("parquet",), ("csv", "parquet")
    ):
        raise ValueError("Invalid mode or export formats.")
    if defect_count < 0:
        raise ValueError("Defect count must be nonnegative.")
    output = Path(output).absolute()
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    parent = output.parent.resolve()
    path = parent / f".dataset-{uuid4().hex}"
    path.mkdir()
    writers = []

    def emit(table, row):
        for writer in writers:
            writer.emit(table, row)

    try:
        if mode in ("both", "clean"):
            writers.append(DatasetWriter(path / "clean", formats, config.batch_size))
        if mode in ("both", "dirty"):
            writers.append(DatasetWriter(
                path / "dirty", formats, config.batch_size, Defects(config.stop, defect_count)
            ))
        simulation = Simulation(config, emit)
        stats = simulation.run(progress)
        for writer in writers:
            manifest = writer.finish(config)
            stats[manifest["mode"]] = {
                "rows": manifest["rows"], "source_rows": manifest["source_rows"],
                "export_bytes": sum(file["bytes"] for file in manifest["files"]),
                "defects": manifest["defects"],
            }
        write_json(path / "ground_truth.json", simulation.truth())
        write_json(path / "summary.json", stats)
        path.rename(output)
    finally:
        for writer in writers:
            writer.close()
        if path.is_dir() and path.resolve() == path:
            shutil.rmtree(path)
    return stats


def main():
    parser = argparse.ArgumentParser(description="Generate a synthetic ProductPulse dataset.")
    parser.add_argument("--size", choices=SIZES, default="small")
    parser.add_argument("--start", type=date.fromisoformat, default=START, help="First UTC date, inclusive.")
    parser.add_argument("--end", type=date.fromisoformat, default=END, help="Last UTC date, inclusive.")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--format", choices=("csv", "parquet", "both"), default="both")
    parser.add_argument("--mode", choices=("clean", "dirty", "both"), default="both")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--defect-count", type=int, default=1, help="Target count per Dirty defect.")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    def progress(done, total):
        print(f"{done:>{len(str(total))}}/{total} users ({done / total:.0%})", file=sys.stderr)

    start = perf_counter()
    try:
        config = Config(args.size, args.start, args.end, args.seed)
        output = args.output if args.output is not None else Path("data/raw") / args.size
        formats = ("csv", "parquet") if args.format == "both" else (args.format,)
        stats = generate(config, output, formats=formats, mode=args.mode,
                         progress=None if args.quiet else progress, defect_count=args.defect_count)
    except (ValueError, FileExistsError) as error:
        parser.error(str(error))
    print(json.dumps({"output": str(output), "elapsed_seconds": round(perf_counter() - start, 3), **stats},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
