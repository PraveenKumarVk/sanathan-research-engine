"""Score proposition extraction on tests/temporal_eval.jsonl. Scaffold: not implemented yet."""
from pathlib import Path

FIXTURE = Path(__file__).with_name("temporal_eval.jsonl")


def score(cases, extract):
    """Return {'LATER_THAN': {'digital'|'mixed'|'ocr': {cases,tp,fp,fn,abstentions,precision,recall}}}."""
    raise NotImplementedError("score is not implemented")


def main():
    """Score the fixture with the real extractor and print the result as JSON."""
    raise NotImplementedError("main is not implemented")


if __name__ == "__main__":
    main()
