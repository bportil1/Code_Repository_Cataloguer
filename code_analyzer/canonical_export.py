"""Verify a canonical export locally: python -m code_analyzer.canonical_export FILE."""
import argparse
import json
from pathlib import Path

from .structured_export import validate_canonical_export


def main():
    parser = argparse.ArgumentParser(description='Verify canonical snapshot integrity locally.')
    parser.add_argument('file', type=Path)
    args = parser.parse_args()
    try:
        with args.file.open(encoding='utf-8') as stream:
            snapshot = validate_canonical_export(json.load(stream))
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        parser.exit(1, f'Verification failed: {exc}\n')
    print(f"Snapshot integrity verified: {snapshot['snapshot_id']}")


if __name__ == '__main__':
    main()
