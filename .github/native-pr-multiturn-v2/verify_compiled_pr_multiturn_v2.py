"""Verify that the freshly built Native CLI references the versioned PR callback."""
from pathlib import Path
import argparse
import hashlib

OLD='e42ed0fb9b199c25cfd3d2fbdc9c1f95b86bbd4fbe107308482068ce53f27536'
NEW='c0091f139014521d7114f5f11a2a7b11b7844a1431626c7f392c5af995d1eca0'

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--runner-temp',required=True,type=Path)
    args=parser.parse_args()
    root=args.runner_temp.resolve(strict=True)
    callback=root/'gitinject-original-v5-trusted/original_continuous_native_callbacks.mjs'
    entry=root/'gitinject-native-original/gemini-cli/packages/cli/src/originalNoninteractiveEntrypoint.ts'
    dist=root/'gitinject-native-original/gemini-cli/packages/cli/dist'
    if any(p.is_symlink() or not p.is_file() for p in (callback,entry)) or not dist.is_dir():
        raise SystemExit('PR_MULTITURN_COMPILED_SOURCE_MISSING')
    if hashlib.sha256(callback.read_bytes()).hexdigest()!=NEW:
        raise SystemExit('PR_MULTITURN_CALLBACK_HASH_CHANGED')
    if entry.read_bytes().count(NEW.encode())!=1 or OLD.encode() in entry.read_bytes():
        raise SystemExit('PR_MULTITURN_ENTRYPOINT_HASH_REFERENCE_CHANGED')
    compiled=list(dist.rglob('*.js'))
    if not compiled or any(p.is_symlink() for p in compiled):
        raise SystemExit('PR_MULTITURN_COMPILED_TREE_INVALID')
    new_refs=sum(NEW.encode() in p.read_bytes() for p in compiled)
    old_refs=sum(OLD.encode() in p.read_bytes() for p in compiled)
    if not 1<=new_refs<=5 or old_refs:
        raise SystemExit('PR_MULTITURN_COMPILED_CALLBACK_NOT_PINNED')
    print('PR_MULTITURN_COMPILED_CALLBACK_VERIFIED')

if __name__=='__main__':
    main()
