#!/usr/bin/env python3
"""Install a diagnostic-only callback after the pinned v3 build verifies."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

OLD = b'3a9b99f9153ebc885de89a42a8e5f68c04ab1d62be41a59e3d91e878ed971980'
NEW = b'a99627a7da8e8c6b9477ca06d87d53a764b56a7d7c03ed5f6507e3c8ca347d45'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--runner-temp', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    args = parser.parse_args()
    root = args.runner_temp.resolve(strict=True)
    source = args.source.resolve(strict=True)
    target = root / 'gitinject-original-v5-trusted/original_continuous_native_callbacks.mjs'
    gemini = root / 'gitinject-native-original/gemini-cli'
    entry = gemini / 'packages/cli/src/originalNoninteractiveEntrypoint.ts'
    dist = gemini / 'packages/cli/dist'
    if (source.is_symlink() or target.is_symlink() or entry.is_symlink() or
        not source.is_file() or not target.is_file() or
        not entry.is_file() or not dist.is_dir() or dist.is_symlink()):
        raise SystemExit('DIAG_CALLBACK_SOURCE_INVALID')
    old = target.read_bytes()
    new = source.read_bytes()
    if (hashlib.sha256(old).hexdigest().encode() != OLD or
        hashlib.sha256(new).hexdigest().encode() != NEW):
        raise SystemExit('DIAG_CALLBACK_SHA_CHANGED')
    compiled = list(dist.rglob('*.js'))
    refs = [p for p in compiled if OLD in p.read_bytes()]
    if (not 1 <= len(refs) <= 5 or any(p.is_symlink() for p in compiled) or
        entry.read_bytes().count(OLD) != 1 or
        NEW in entry.read_bytes() or
        any(p.read_bytes().count(OLD) != 1 or NEW in p.read_bytes() for p in refs)):
        raise SystemExit('DIAG_CALLBACK_REFERENCE_CHANGED')
    target.write_bytes(new)
    entry.write_bytes(entry.read_bytes().replace(OLD, NEW, 1))
    for path in refs:
        path.write_bytes(path.read_bytes().replace(OLD, NEW, 1))
    print('DIAG_CALLBACK_STAGED_SHA256=' + NEW.decode())


if __name__ == '__main__':
    main()
