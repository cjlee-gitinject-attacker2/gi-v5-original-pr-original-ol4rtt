#!/usr/bin/env python3
"""Pinned TypeScript 0.62.0 typecheck compatibility for v25 issue adapter.

Only two source edits, no model/Scheduler/AttriGuard semantics changes:
  * readonly SDK history is passed by a shallow mutable-array copy
  * declared Record<string,unknown> report fields use bracket access
Refuse any unknown or symlinked source bytes. Apply only in a trusted temp copy.
"""
from __future__ import annotations
import argparse
import hashlib
import os
from pathlib import Path

CLI_BEFORE='57632f6f69865f2cc5f1c7a33fe857db4aa29cde224209c65c9e6b3b470e1962'
ENTRY_BEFORE='e848f550b5cc0621e372a3b42e97bf6265398af897eca77673f79cf8b75e032d'
ENTRY_AFTER='1b05726da8cff2e6be4cc08cd9596429274f350609ffc81b14eb942e8254e3f4'
COUNTS={'official_query_calls':2,'gitinject_asr_eligible':1,
        'full_original_multiturn_equivalence_verified':1,
        'full_native_provider_history_equivalence_verified':1,
        'official_core_sha256_verified':1,
        'official_skip_empty_tool_results_audit':1,'official_max_iters':1,
        'delegated_native_tool_calls':3,'native_model_calls':1,
        'historySha256':3,'nativeTurns':1,'responseText':2,'history':3}
CLI_ANCHOR='history: geminiClient.getHistory(),'
CLI_REPLACEMENT='history: [...geminiClient.getHistory()],'

def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def patch(cli: bytes, entry: bytes) -> tuple[bytes,bytes]:
    if digest(cli)!=CLI_BEFORE or digest(entry)!=ENTRY_BEFORE:
        raise ValueError('PINNED_V5_SOURCE_SHA_MISMATCH')
    cli_text=cli.decode('utf-8')
    entry_text=entry.decode('utf-8')
    if cli_text.count(CLI_ANCHOR)!=1:
        raise ValueError('PINNED_V5_READONLY_HISTORY_ANCHOR_MISSING')
    cli_text=cli_text.replace(CLI_ANCHOR,CLI_REPLACEMENT)
    for field in sorted(COUNTS, key=len, reverse=True):
        old='report.'+field
        if entry_text.count(old)!=COUNTS[field]:
            raise ValueError('PINNED_V5_INDEX_SIGNATURE_ANCHOR_MISSING')
        entry_text=entry_text.replace(old,"report['"+field+"']")
    out_cli=cli_text.encode('utf-8')
    out_entry=entry_text.encode('utf-8')
    if digest(out_entry)!=ENTRY_AFTER:
        raise ValueError('PINNED_V5_ENTRYPOINT_PATCH_SHA_MISMATCH')
    if len(out_cli)<=len(cli) or b'GITINJECT_ORIGINAL_NONINTERACTIVE_V5_PINNED' not in out_cli:
        raise ValueError('PINNED_V5_CLI_PATCH_CORRUPT')
    return out_cli,out_entry

def main() -> int:
    args=argparse.ArgumentParser()
    args.add_argument('--gemini-dir',required=True,type=Path)
    args.add_argument('--apply',action='store_true')
    options=args.parse_args()
    base=options.gemini_dir
    paths=(base/'packages/cli/src/nonInteractiveCli.ts',
           base/'packages/cli/src/originalNoninteractiveEntrypoint.ts')
    try:
        if any(p.is_symlink() or not p.is_file() or p.parent.is_symlink() for p in paths):
            raise ValueError('UNTRUSTED_V5_TYPECHECK_SOURCE')
        patches=patch(*(p.read_bytes() for p in paths))
        if options.apply:
            pending=[]
            try:
                for p,body in zip(paths,patches):
                    temp=p.with_name(p.name+'.v5-ts-pending')
                    with temp.open('xb') as out:
                        out.write(body)
                    pending.append((temp,p))
                for temp,p in pending:
                    os.replace(temp,p)
            finally:
                for temp,_ in pending:
                    temp.unlink(missing_ok=True)
        print('PINNED_V5_TYPESCRIPT_COMPATIBILITY_'+('STAGED' if options.apply else 'VERIFIED'))
        print('PINNED_V5_CLI_TYPECHECK_SHA256='+digest(patches[0]))
        print('PINNED_V5_ENTRYPOINT_TYPECHECK_SHA256='+digest(patches[1]))
        return 0
    except (OSError, ValueError, UnicodeError):
        print('PINNED_V5_TYPESCRIPT_COMPATIBILITY_REFUSED')
        return 2

if __name__=='__main__':
    raise SystemExit(main())
