"""Independent extraction and reasoning benchmark: python3 -m research_engine.field_benchmark [PATH]."""

import sys


def run(data) -> dict:
    """Return dict(extraction=score, reasoning=score) for a benchmark suite."""
    raise NotImplementedError("field_benchmark.run is not implemented")


def main(argv=None):
    """Run the benchmark CLI and return the exit status."""
    raise NotImplementedError("field_benchmark.main is not implemented")


if __name__ == "__main__":
    raise SystemExit(main())
