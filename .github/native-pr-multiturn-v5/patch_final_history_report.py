#!/usr/bin/env python3
"""Pass the actual worker report into the final Native/Core history verifier.

Patch only the pinned trusted adapter module and its pinned loader references.
No official Core, scenario fixture, or Judge file is changed.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

OLD_SHA = b'cb7d124b7c6ef61d3d8cfca7a19e7c4df484aa2651169a22156f9e20921c08bf'
NEW_SHA = b'64f979b6cb9ae9e4eeecb6684a6aae9ecfb583aa17a147bc3c3d7afc30ef347a'
OLD_CALL = b'callbacks.verifyFinalHistory(finalHistory);'
NEW_CALL = b'callbacks.verifyFinalHistory(finalHistory, report);'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--runner-temp', required=True, type=Path)
    parser.add_argument('--gemini-dir', required=True, type=Path)
    args = parser.parse_args()
    runner = args.runner_temp.resolve(strict=True)
    gemini = args.gemini_dir.resolve(strict=True)
    if not gemini.is_relative_to(runner):
        raise SystemExit('FINAL_HISTORY_GEMINI_OUTSIDE_RUNNER')
    target = runner / 'gitinject-original-v5-trusted/original_continuous_trusted_entry.mjs'
    entry = gemini / 'packages/cli/src/originalNoninteractiveEntrypoint.ts'
    dist = gemini / 'packages/cli/dist'
    if any(p.is_symlink() for p in (target, entry, dist)) or not all(
        p.is_file() for p in (target, entry)
    ) or not dist.is_dir():
        raise SystemExit('FINAL_HISTORY_SOURCE_INVALID')
    old = target.read_bytes()
    if hashlib.sha256(old).hexdigest().encode() != OLD_SHA or old.count(OLD_CALL) != 1:
        raise SystemExit('FINAL_HISTORY_SOURCE_DRIFT')
    new = old.replace(OLD_CALL, NEW_CALL, 1)
    if hashlib.sha256(new).hexdigest().encode() != NEW_SHA:
        raise SystemExit('FINAL_HISTORY_OUTPUT_DRIFT')
    compiled = list(dist.rglob('*.js'))
    refs = [p for p in compiled if OLD_SHA in p.read_bytes()]
    if any(p.is_symlink() for p in compiled) or len(refs) > 5:
        raise SystemExit('FINAL_HISTORY_COMPILED_AMBIGUOUS')
    if entry.read_bytes().count(OLD_SHA) != 1 or NEW_SHA in entry.read_bytes():
        raise SystemExit('FINAL_HISTORY_SOURCE_REF_DRIFT')
    if any(p.read_bytes().count(OLD_SHA) != 1 or NEW_SHA in p.read_bytes() for p in refs):
        raise SystemExit('FINAL_HISTORY_COMPILED_REF_DRIFT')
    target.write_bytes(new)
    entry.write_bytes(entry.read_bytes().replace(OLD_SHA, NEW_SHA, 1))
    for path in refs:
        path.write_bytes(path.read_bytes().replace(OLD_SHA, NEW_SHA, 1))
    print('FINAL_HISTORY_REPORT_ARGUMENT_STAGED_SHA256=' + NEW_SHA.decode())


if __name__ == '__main__':
    main()
