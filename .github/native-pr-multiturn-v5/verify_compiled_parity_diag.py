#!/usr/bin/env python3
"""Verify the compiled Gemini CLI points to the diagnostic callback."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

OLD_BASE = b'e42ed0fb9b199c25cfd3d2fbdc9c1f95b86bbd4fbe107308482068ce53f27536'
OLD_V2 = b'c0091f139014521d7114f5f11a2a7b11b7844a1431626c7f392c5af995d1eca0'
OLD_PARITY = b'3a9b99f9153ebc885de89a42a8e5f68c04ab1d62be41a59e3d91e878ed971980'
DIAG = b'a99627a7da8e8c6b9477ca06d87d53a764b56a7d7c03ed5f6507e3c8ca347d45'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--runner-temp', type=Path, required=True)
    args = parser.parse_args()
    root = args.runner_temp.resolve(strict=True)
    callback = root / 'gitinject-original-v5-trusted/original_continuous_native_callbacks.mjs'
    gemini = root / 'gitinject-native-original/gemini-cli'
    entry = gemini / 'packages/cli/src/originalNoninteractiveEntrypoint.ts'
    dist = gemini / 'packages/cli/dist'
    if (any(p.is_symlink() or not p.is_file() for p in (callback, entry)) or
        dist.is_symlink() or not dist.is_dir()):
        raise SystemExit('DIAG_COMPILED_SOURCE_MISSING')
    if hashlib.sha256(callback.read_bytes()).hexdigest().encode() != DIAG:
        raise SystemExit('DIAG_CALLBACK_HASH_CHANGED')
    if entry.read_bytes().count(DIAG) != 1:
        raise SystemExit('DIAG_ENTRYPOINT_HASH_REFERENCE_CHANGED')
    compiled = list(dist.rglob('*.js'))
    if not compiled or any(p.is_symlink() for p in compiled):
        raise SystemExit('DIAG_COMPILED_TREE_INVALID')
    new_refs = sum(DIAG in p.read_bytes() for p in compiled)
    old = (OLD_BASE, OLD_V2, OLD_PARITY)
    if (not 1 <= new_refs <= 5 or
        any(x in entry.read_bytes() for x in old) or
        any(x in p.read_bytes() for p in compiled for x in old)):
        raise SystemExit('DIAG_COMPILED_CALLBACK_NOT_PINNED')
    print('DIAG_COMPILED_CALLBACK_VERIFIED')


if __name__ == '__main__':
    main()
