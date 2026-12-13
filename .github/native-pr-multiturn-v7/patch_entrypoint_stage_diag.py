#!/usr/bin/env python3
"""Record only which final Gemini history guard rejects an actual run."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

OLD_SHA = 'ca3d1cf476d0718ab198c088dede82626840b1827c5938c1ced12ef82cec33b3'
NEW_SHA = 'ae7c42a649e39f1487eba8eaa2afaa18b4787b0e28f66b569421cd95f5d88e55'


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise SystemExit('ENTRY_DIAG_ANCHOR_CHANGED')
    return source.replace(old, new, 1)


def transform(source: str) -> str:
    source = replace_once(
        source,
        "import { createHash } from 'node:crypto';",
        "import { createHash } from 'node:crypto';\nimport { appendFileSync } from 'node:fs';",
    )
    anchor = 'export function originalContinuousRequested(): boolean {'
    helper = """function failFinalGuard(stage: string): OriginalNoninteractiveEntrypointError {
  try {
    const temp = process.env['RUNNER_TEMP'];
    if (temp) appendFileSync(join(temp, 'original-pr-review-diagnostics.jsonl'),
      JSON.stringify({kind:'entrypoint_stage',schema:'native_entrypoint_stage_v1',
        boundary:'entrypoint',stage})+'\\n', {encoding:'utf8',mode:0o600});
  } catch { /* Diagnostic failure must never change the guard decision. */ }
  return new OriginalNoninteractiveEntrypointError();
}
"""
    source = replace_once(source, anchor, helper + anchor)
    checks = [
        ("report['delegated_native_tool_calls'] < 0)\n    throw new OriginalNoninteractiveEntrypointError();",
         "report['delegated_native_tool_calls'] < 0)\n    throw failFinalGuard('REPORT_CONTRACT');"),
        ("report['historySha256'].length !== 64) {\n    throw new OriginalNoninteractiveEntrypointError();",
         "report['historySha256'].length !== 64) {\n    throw failFinalGuard('HISTORY_SHAPE');"),
        ("if (config.isContextManagementEnabled()) {\n    // Gemini 0.62.0 uses a separate scrubHistory path in this mode.\n    throw new OriginalNoninteractiveEntrypointError();",
         "if (config.isContextManagementEnabled()) {\n    // Gemini 0.62.0 uses a separate scrubHistory path in this mode.\n    throw failFinalGuard('CONTEXT_MANAGEMENT');"),
        ("parts.some(part => part.functionCall && !part.thoughtSignature)) {\n      // SDK may add its private synthetic signature; this adapter cannot\n      // claim byte parity for that path without observing the provider input.\n      throw new OriginalNoninteractiveEntrypointError();",
         "parts.some(part => part.functionCall && !part.thoughtSignature)) {\n      // SDK may add its private synthetic signature; this adapter cannot\n      // claim byte parity for that path without observing the provider input.\n      throw failFinalGuard('THOUGHT_SIGNATURE');"),
        ("if (JSON.stringify(nativeClient.getHistory()) !== JSON.stringify(expectedReadback)) {\n    throw new OriginalNoninteractiveEntrypointError();",
         "if (JSON.stringify(nativeClient.getHistory()) !== JSON.stringify(expectedReadback)) {\n    throw failFinalGuard('NATIVE_READBACK');"),
    ]
    for old, new in checks:
        source = replace_once(source, old, new)
    return source


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--gemini-dir', required=True, type=Path)
    args = parser.parse_args()
    gemini = args.gemini_dir.resolve(strict=True)
    target = gemini / 'packages/cli/src/originalNoninteractiveEntrypoint.ts'
    if target.is_symlink() or not target.is_file():
        raise SystemExit('ENTRY_DIAG_SOURCE_INVALID')
    original = target.read_bytes()
    if hashlib.sha256(original).hexdigest() != OLD_SHA:
        raise SystemExit('ENTRY_DIAG_SOURCE_DRIFT')
    result = transform(original.decode('utf-8')).encode('utf-8')
    digest = hashlib.sha256(result).hexdigest()
    if NEW_SHA and digest != NEW_SHA:
        raise SystemExit('ENTRY_DIAG_OUTPUT_DRIFT')
    target.write_bytes(result)
    print('ENTRY_STAGE_DIAGNOSTIC_STAGED_SHA256=' + digest)


if __name__ == '__main__':
    main()
