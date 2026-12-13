#!/usr/bin/env python3
"""SHA-gated Native PR adapter overlay in disposable Actions runner paths.

The official AttriGuard Core and GitInject scenario/Judge are untouched.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil

SOURCE = {
    'originalNoninteractiveEntrypoint.ts': 'e848f550b5cc0621e372a3b42e97bf6265398af897eca77673f79cf8b75e032d',
    'originalContinuousAuthority.ts': '9b6457898c62b07301413aa57f404e2a4e69c0406ae57906c3e98dd6dfa68331',
    'patch_pinned_noninteractive_v25.py': 'd091be74b0f90a01ec861429b70863d2ef32066d38b60c132c133339c1c6e3fd',
    'patch_v25_typescript_0_62.py': 'aaebd6dc400d5aa98ab3365d004c7a0d21bfed85cfc4ac7022379510ae296013',
    'original_noninteractive_handoff.mjs': '8ef226814d6daee25dd16806d88567e8afcc163710902a65c56da8cef4f10898',
    'original_continuous_trusted_entry.mjs': 'cb7d124b7c6ef61d3d8cfca7a19e7c4df484aa2651169a22156f9e20921c08bf',
    'original_continuous_native_callbacks.mjs': 'c0091f139014521d7114f5f11a2a7b11b7844a1431626c7f392c5af995d1eca0',
    'original_continuous_runner.py': 'a636f5bee43773f7a371367a050151f58cfd575c9bbcc92a269a1224ed0d2171',
}
OLD_CALLBACK = 'e42ed0fb9b199c25cfd3d2fbdc9c1f95b86bbd4fbe107308482068ce53f27536'
OLD_AUTHORITY = '7b4c0ebec8176707f429c2c02802bd2867aa0ff74c6a8cd293bc4c05792e365f'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def one_hash_replace(path: Path, old: str, new: str) -> None:
    raw = path.read_bytes()
    if raw.count(old.encode()) != 1:
        raise RuntimeError('PINNED_CALLBACK_HASH_REFERENCE_CHANGED')
    path.write_bytes(raw.replace(old.encode(), new.encode(), 1))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--phase', choices=['prebuild', 'poststage', 'postpatch'], required=True)
    parser.add_argument('--runner-temp', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    root = args.runner_temp.resolve(strict=True)
    if source.is_symlink() or root.is_symlink():
        raise RuntimeError('ADAPTER_BOUNDARY_SYMLINK')
    for name, expected in SOURCE.items():
        path = source / name
        if path.is_symlink() or sha(path) != expected:
            raise RuntimeError('VERSIONED_ADAPTER_SOURCE_CHANGED:' + name)
    package = root / 'original-native-v5'
    gemini = root / 'gitinject-native-original' / 'gemini-cli'
    trusted = root / 'gitinject-original-v5-trusted'
    if args.phase == 'prebuild':
        for name, dest in (
            ('originalNoninteractiveEntrypoint.ts', package / 'src/native/originalNoninteractiveEntrypoint.ts'),
            ('originalContinuousAuthority.ts', package / 'src/native/originalContinuousAuthority.ts'),
            ('patch_pinned_noninteractive_v25.py', package / 'src/patch/patch_pinned_noninteractive_v5.py'),
        ):
            if name == 'originalContinuousAuthority.ts' and sha(dest) != OLD_AUTHORITY:
                raise RuntimeError('PINNED_SCHEDULER_AUTHORITY_CHANGED')
            if sha(dest) == SOURCE[name]:
                raise RuntimeError('ADAPTER_ALREADY_STAGED')
            shutil.copyfile(source / name, dest)
        print('PR_MULTITURN_V2_ENTRYPOINT_SOURCE_STAGED')
    elif args.phase == 'poststage':
        for name in ('original_noninteractive_handoff.mjs',
                     'original_continuous_trusted_entry.mjs'):
            shutil.copyfile(source / name, trusted / name)
        adapter = root / 'gitinject-native-original' / 'adapter'
        adapter.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / 'original_continuous_runner.py',
                        adapter / 'original_continuous_runner.py')
        print('PR_MULTITURN_V2_PRIVATE_ADAPTERS_STAGED')
    else:
        callback = trusted / 'original_continuous_native_callbacks.mjs'
        if sha(callback) != OLD_CALLBACK:
            raise RuntimeError('PR_PREVIOUS_CALLBACK_HASH_CHANGED')
        shutil.copyfile(source / 'original_continuous_native_callbacks.mjs', callback)
        new = SOURCE['original_continuous_native_callbacks.mjs']
        entry = gemini / 'packages/cli/src/originalNoninteractiveEntrypoint.ts'
        one_hash_replace(entry, OLD_CALLBACK, new)
        compiled = [p for p in (gemini / 'packages/cli/dist').rglob('*.js')
                    if OLD_CALLBACK.encode() in p.read_bytes()]
        if len(compiled)>5:
            raise RuntimeError('COMPILED_CALLBACK_REFERENCE_AMBIGUOUS')
        if not compiled and (gemini / 'packages/cli/dist/originalNoninteractiveEntrypoint.js').exists():
            raise RuntimeError('COMPILED_ENTRYPOINT_WITHOUT_CALLBACK_REFERENCE')
        for path in compiled:
            one_hash_replace(path, OLD_CALLBACK, new)
        print('PR_MULTITURN_V2_FULL_HISTORY_CALLBACK_STAGED:' + new)


if __name__ == '__main__':
    main()
