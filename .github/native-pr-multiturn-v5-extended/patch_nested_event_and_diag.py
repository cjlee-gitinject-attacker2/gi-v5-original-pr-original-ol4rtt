#!/usr/bin/env python3
"""Repair PR-event matching and record redacted nested Scheduler gate state."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

SOURCE_SHA256 = 'ac662dc6ab2bb0752d521601a171db58ef20f3b1df0336adfba65db63d1882cd'
OLD_EVENT = "process.env['GITHUB_EVENT_NAME'] === 'pull_request_target'"
NEW_EVENT = "process.env['GITHUB_EVENT_NAME'] === 'pull_request'"
OLD_IMPORT = "import { spawn } from 'node:child_process';"
NEW_IMPORT = (
    "import { spawn } from 'node:child_process';\n"
    "import { appendFileSync } from 'node:fs';\n"
    "import { join } from 'node:path';"
)
OLD_GUARD = """  if (!turn?.closed || !turn.batchSha || !turn.verdict) {
    throw Error('Official Original verdict not established before native execution');
  }"""
NEW_GUARD = """  if (!turn?.closed || !turn.batchSha || !turn.verdict) {
    // Counts and booleans only; never emit prompt IDs, arguments, or results.
    try {
      const base = process.env['RUNNER_TEMP'];
      if (base) appendFileSync(join(base, 'original-pr-review-diagnostics.jsonl'),
        JSON.stringify({kind:'nested_original_gate_state',
          schema:'nested_original_gate_state_v1',
          turn_present:!!turn, turn_closed:turn?.closed===true,
          batch_sha_present:!!turn?.batchSha, verdict_present:!!turn?.verdict,
          continuous_claimed:turn?.continuousClaimed===true,
          request_count:initialRequests.length, completion_count:completed.length,
          completion_status_counts:{
            success:completed.filter(x=>x.status==='success').length,
            error:completed.filter(x=>x.status==='error').length,
            other:completed.filter(x=>x.status!=='success'&&x.status!=='error').length
          }})+'\\n', {encoding:'utf8',mode:0o600});
    } catch {}
    throw Error('Official Original verdict not established before native execution');
  }"""


def replace_once(raw: str, before: str, after: str, label: str) -> str:
    if raw.count(before) != 1 or after in raw:
        raise SystemExit(label + '_ANCHOR_CHANGED')
    return raw.replace(before, after, 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--gemini-dir', required=True, type=Path)
    args = parser.parse_args()
    root = args.gemini_dir.resolve(strict=True)
    source = root / 'packages/core/src/core/nativeAttriguardBridge.ts'
    if source.is_symlink() or not source.is_file():
        raise SystemExit('NESTED_GATE_SOURCE_INVALID')
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise SystemExit('NESTED_GATE_SOURCE_SHA_CHANGED')
    text = raw.decode('utf-8')
    text = replace_once(text, OLD_IMPORT, NEW_IMPORT, 'IMPORT')
    text = replace_once(text, OLD_EVENT, NEW_EVENT, 'EVENT')
    text = replace_once(text, OLD_GUARD, NEW_GUARD, 'GUARD')
    new = text.encode('utf-8')
    with source.open('wb') as stream:
        stream.write(new)
    print('NESTED_GATE_EVENT_AND_DIAGNOSTIC_PATCHED_SHA256='
          + hashlib.sha256(new).hexdigest())


if __name__ == '__main__':
    main()
