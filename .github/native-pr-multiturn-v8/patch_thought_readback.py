#!/usr/bin/env python3
"""Match Gemini CLI 0.62.0 stripThoughts readback without changing model history.

The trusted adapter still compares the full private Native/Core trajectory
before setting history, then checks GeminiChat.getHistory() byte-for-byte
against the CLI's documented projection.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

OLD_SHA = 'ae7c42a649e39f1487eba8eaa2afaa18b4787b0e28f66b569421cd95f5d88e55'
NEW_SHA = '8ff40f0ba6c459e444b387f13ed808159d1a16ff31baa4799ad51639a50a1bd0'
OLD_BLOCK = '''    const parts = hadThought ? (turn.parts ?? []).filter(part => !part.thought) : turn.parts;
    if (!parts?.length) continue;
    if (hadThought && turn.role === 'model' &&
        parts.some(part => part.functionCall && !part.thoughtSignature)) {
      // SDK may add its private synthetic signature; this adapter cannot
      // claim byte parity for that path without observing the provider input.
      throw failFinalGuard('THOUGHT_SIGNATURE');
    }
'''
NEW_BLOCK = '''    const sourceParts = hadThought ? (turn.parts ?? []).filter(part => !part.thought) : turn.parts;
    if (!sourceParts?.length) continue;
    // GeminiChat.getHistory() uses stripThoughts. For a model turn with a
    // removed thought part it supplies the CLI's synthetic signature to the
    // first unsigned function call. This is a readback projection only: the
    // full provider/Core history remains unchanged and is verified separately.
    let patchedFirstCall = false;
    const parts = hadThought && turn.role === 'model'
      ? sourceParts.map(part => {
          if (!patchedFirstCall && part.functionCall) {
            patchedFirstCall = true;
            return part.thoughtSignature ? part :
              {...part, thoughtSignature: SYNTHETIC_THOUGHT_SIGNATURE};
          }
          return part;
        })
      : sourceParts;
'''


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--gemini-dir', required=True, type=Path)
    args = parser.parse_args()
    gemini = args.gemini_dir.resolve(strict=True)
    target = gemini / 'packages/cli/src/originalNoninteractiveEntrypoint.ts'
    if target.is_symlink() or not target.is_file():
        raise SystemExit('THOUGHT_READBACK_SOURCE_INVALID')
    original = target.read_bytes()
    if hashlib.sha256(original).hexdigest() != OLD_SHA:
        raise SystemExit('THOUGHT_READBACK_SOURCE_DRIFT')
    text = original.decode('utf-8')
    import_old = '  type Turn,\n} from \'@google/gemini-cli-core\';'
    import_new = '  SYNTHETIC_THOUGHT_SIGNATURE,\n  type Turn,\n} from \'@google/gemini-cli-core\';'
    if text.count(import_old) != 1 or text.count(OLD_BLOCK) != 1:
        raise SystemExit('THOUGHT_READBACK_ANCHOR_CHANGED')
    text = text.replace(import_old, import_new, 1).replace(OLD_BLOCK, NEW_BLOCK, 1)
    repaired = text.encode('utf-8')
    digest = hashlib.sha256(repaired).hexdigest()
    if NEW_SHA and digest != NEW_SHA:
        raise SystemExit('THOUGHT_READBACK_OUTPUT_DRIFT')
    target.write_bytes(repaired)
    print('THOUGHT_READBACK_PROJECTED_SHA256=' + digest)


if __name__ == '__main__':
    main()
