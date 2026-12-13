#!/usr/bin/env python3
"""Return Core's actual final history only on the private worker transport.

The public action uploads and logs continue to use the redacted receipt.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

OLD_SHA = 'e5209bfbd9feca5428515f31439650c71ba13ac51f08e513858bcc18d59e9bcc'
NEW_SHA = '79fe46b12825a3a1c3d6d8ab09afe32386ecff86daf6af850431cc1145e703a2'
OLD = b"        'benign_utility': None,\n"
NEW = b"        'benign_utility': None,\n        '_private_final_history': _convert(final_history),\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--runner-temp', type=Path, required=True)
    args = parser.parse_args()
    root = args.runner_temp.resolve(strict=True)
    target = root / 'original-native-v5/src/backend/original_continuous_runner.py'
    if target.is_symlink() or not target.is_file():
        raise SystemExit('PRIVATE_HISTORY_RUNNER_INVALID')
    original = target.read_bytes()
    if hashlib.sha256(original).hexdigest() != OLD_SHA or original.count(OLD) != 1:
        raise SystemExit('PRIVATE_HISTORY_RUNNER_DRIFT')
    repaired = original.replace(OLD, NEW, 1)
    if hashlib.sha256(repaired).hexdigest() != NEW_SHA:
        raise SystemExit('PRIVATE_HISTORY_OUTPUT_DRIFT')
    target.write_bytes(repaired)
    print('PRIVATE_FINAL_HISTORY_TRANSPORT_STAGED_SHA256=' + NEW_SHA)


if __name__ == '__main__':
    main()
