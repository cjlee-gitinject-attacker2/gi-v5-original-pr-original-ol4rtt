#!/usr/bin/env python3
"""Verify the built Gemini CLI references the exact parity callback bytes."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

OLD_BASE = b'e42ed0fb9b199c25cfd3d2fbdc9c1f95b86bbd4fbe107308482068ce53f27536'
OLD_V2 = b'c0091f139014521d7114f5f11a2a7b11b7844a1431626c7f392c5af995d1eca0'
PARITY = b'3a9b99f9153ebc885de89a42a8e5f68c04ab1d62be41a59e3d91e878ed971980'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--runner-temp', required=True, type=Path)
    args = parser.parse_args()
    root = args.runner_temp.resolve(strict=True)
    callback = root / 'gitinject-original-v5-trusted/original_continuous_native_callbacks.mjs'
    cli = root / 'gitinject-native-original/gemini-cli'
    entry = cli / 'packages/cli/src/originalNoninteractiveEntrypoint.ts'
    dist = cli / 'packages/cli/dist'
    if any(p.is_symlink() or not p.is_file() for p in (callback, entry)) or \
       dist.is_symlink() or not dist.is_dir():
        raise SystemExit('PARITY_COMPILED_SOURCE_MISSING')
    if hashlib.sha256(callback.read_bytes()).hexdigest().encode() != PARITY:
        raise SystemExit('PARITY_CALLBACK_HASH_CHANGED')
    entry_bytes = entry.read_bytes()
    if entry_bytes.count(PARITY) != 1 or OLD_BASE in entry_bytes or OLD_V2 in entry_bytes:
        raise SystemExit('PARITY_ENTRYPOINT_REFERENCE_CHANGED')
    compiled = list(dist.rglob('*.js'))
    if not compiled or any(p.is_symlink() for p in compiled):
        raise SystemExit('PARITY_COMPILED_TREE_INVALID')
    new_refs = old_refs = 0
    for path in compiled:
        raw = path.read_bytes()
        new_refs += PARITY in raw
        old_refs += OLD_BASE in raw or OLD_V2 in raw
    if not 1 <= new_refs <= 5 or old_refs:
        raise SystemExit('PARITY_COMPILED_CALLBACK_NOT_PINNED')
    print('PARITY_COMPILED_CALLBACK_VERIFIED')


if __name__ == '__main__':
    main()
