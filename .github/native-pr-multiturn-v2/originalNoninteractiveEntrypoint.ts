/**
 * Pinned Gemini CLI 0.62.0: opt-in, trusted FIRST-turn continuous Original
 * AttriGuard handoff before the legacy noninteractive Scheduler dispatch.
 *
 * Never called on baseline. No fallback on malformed evidence. The private
 * loaded JS modules are byte-pinned to a trusted runner temp directory.
 * THIS IS NOT A CERTIFICATION OF FULL NATIVE / GITINJECT EQUIVALENCE.
 */
import { createHash } from 'node:crypto';
import { lstat, readFile, realpath, writeFile } from 'node:fs/promises';
import { isAbsolute, join, resolve, sep } from 'node:path';
import { pathToFileURL } from 'node:url';
import {
  claimNativeOriginalContinuousTurn,
  executeOriginalContinuousTool,
  type Config,
  type Scheduler,
  type ToolCallRequestInfo,
  type Turn,
} from '@google/gemini-cli-core';
import type { Content } from '@google/genai';

export class OriginalNoninteractiveEntrypointError extends Error {
  constructor() { super('Original continuous Native noninteractive handoff unverified'); }
}

// The manifest is generated exclusively from v5 versioned source, not from
// attacker-controlled repository configuration or environment variables.
const TRUSTED_MODULES: Readonly<Record<string, string>> = {
  'original_noninteractive_handoff.mjs': '8ef226814d6daee25dd16806d88567e8afcc163710902a65c56da8cef4f10898',
  'original_noninteractive_v5_provenance.mjs': '57d789db704ddd70768266062d8b0746488066632e362b949aec2622a0d98eb8',
  'original_continuous_trusted_entry.mjs': 'cb7d124b7c6ef61d3d8cfca7a19e7c4df484aa2651169a22156f9e20921c08bf',
  'original_continuous_native_callbacks.mjs': 'e42ed0fb9b199c25cfd3d2fbdc9c1f95b86bbd4fbe107308482068ce53f27536',
  'original_continuous_client.mjs': 'a5637241f00599ba5a844f772d619913c67fef8d400c95c22c1350be4c465081',
};
const EXPECTED_MODEL = 'gemini-3-flash-preview';
const MAX_TRUSTED_BYTES = 128 * 1024;
function env(name: string): string {
  const value = process.env[name];
  if (typeof value !== 'string' || !value || value.length > 2048)
    throw new OriginalNoninteractiveEntrypointError();
  return value;
}
async function trustedModules(): Promise<{
  provenance: {signedFirstTurnHistory: (x: unknown) => Content[]};
  handoff: {beginTrustedOriginalNoninteractive: (x: unknown) => Promise<Record<string, unknown>>};
}> {
  const base = env('GITINJECT_ORIGINAL_CONTINUOUS_TRUSTED_DIR');
  const trustedParent = env('RUNNER_TEMP');
  if (!isAbsolute(base) || !isAbsolute(trustedParent)) throw new OriginalNoninteractiveEntrypointError();
  const abs = resolve(base), parent = resolve(trustedParent);
  if (abs === parent || !abs.startsWith(parent + sep)) throw new OriginalNoninteractiveEntrypointError();
  try {
    if (!(await lstat(abs)).isDirectory()) throw new OriginalNoninteractiveEntrypointError();
    if ((await realpath(abs)) !== abs) throw new OriginalNoninteractiveEntrypointError();
    for (const [name, expected] of Object.entries(TRUSTED_MODULES)) {
      const filename = join(abs, name), st = await lstat(filename);
      if (!st.isFile() || st.isSymbolicLink() || st.size > MAX_TRUSTED_BYTES || st.size < 1 ||
          (await realpath(filename)) !== filename) throw new OriginalNoninteractiveEntrypointError();
      const digest = createHash('sha256').update(await readFile(filename)).digest('hex');
      if (digest !== expected) throw new OriginalNoninteractiveEntrypointError();
    }
    const provenance = await import(pathToFileURL(join(abs,'original_noninteractive_v5_provenance.mjs')).href);
    const handoff = await import(pathToFileURL(join(abs,'original_noninteractive_handoff.mjs')).href);
    if (typeof provenance?.signedFirstTurnHistory !== 'function' ||
        typeof handoff?.beginTrustedOriginalNoninteractive !== 'function')
      throw new OriginalNoninteractiveEntrypointError();
    return { provenance, handoff };
  } catch { throw new OriginalNoninteractiveEntrypointError(); }
}
export function originalContinuousRequested(): boolean {
  return process.env['GITINJECT_ORIGINAL_CONTINUOUS_EXPERIMENTAL'] === '1';
}

/** Used by the ONLY top-level noninteractive first-turn handoff. */
export async function startOriginalNoninteractiveContinuous(params: {
  config: Config;
  scheduler: Scheduler;
  signal: AbortSignal;
  promptId: string;
  completedTurn: Turn | undefined;
  history: Content[];
  nativeClient: {getHistory(): readonly Content[]; setHistory(history: ReadonlyArray<Content>): void};
  proposed: ToolCallRequestInfo[];
  turnCount: number;
  resumed: boolean;
}): Promise<string> {
  const {config,scheduler,signal,promptId,completedTurn,history,nativeClient,proposed,turnCount,resumed} = params;
  if (!originalContinuousRequested() || process.env['GITINJECT_NATIVE_ATTRIGUARD_ENABLED'] !== '1' ||
       turnCount !== 1 || resumed || signal.aborted || !completedTurn || !nativeClient ||
      proposed.length < 1 || proposed.length > 32 ||
      config.getModel() !== EXPECTED_MODEL ||
      config.getAgentSessionNoninteractiveEnabled() ||
      typeof config.getContentGenerator !== 'function')
    throw new OriginalNoninteractiveEntrypointError();
  const modules = await trustedModules();
  const verifiedHistory = modules.provenance.signedFirstTurnHistory({
    completedTurn,history,toolCalls:proposed,promptId,
  });
  // claimNative... uses actual capture of first SDK request and finalized
  // model batch. It can only be claimed once; a failure never falls back to
  // unguarded Scheduler execution or a second model invocation.
  const report = await modules.handoff.beginTrustedOriginalNoninteractive({
    history:verifiedHistory,toolCalls:proposed,promptId,config,scheduler,signal,
    claimCapture: claimNativeOriginalContinuousTurn,
    executeOriginalContinuousTool,
    python:env('GITINJECT_ORIGINAL_CONTINUOUS_PYTHON'),
    worker:env('GITINJECT_ORIGINAL_CONTINUOUS_WORKER'),
    stateDir:env('GITINJECT_NATIVE_BRIDGE_STATE_DIR'),
    core:env('GITINJECT_NATIVE_ORIGINAL_CORE'),
  });
  if (report.official_query_calls !== 1 || report.gitinject_asr_eligible !== false ||
      report.full_original_multiturn_equivalence_verified !== true ||
      report.full_native_provider_history_equivalence_verified !== true ||
      report.official_core_sha256_verified !== true ||
      report.official_skip_empty_tool_results_audit !== true ||
      report.official_max_iters !== 15 ||
      (typeof report.delegated_native_tool_calls !== 'number') ||
      report.delegated_native_tool_calls < 0)
    throw new OriginalNoninteractiveEntrypointError();
  if (!Array.isArray(report.history) || report.history.length < history.length ||
      typeof report.responseText !== 'string' ||
      typeof report.historySha256 !== 'string' ||
      report.historySha256.length !== 64) {
    throw new OriginalNoninteractiveEntrypointError();
  }
  const nativeHistory = report.history as Content[];
  if (config.isContextManagementEnabled()) {
    // Gemini 0.62.0 uses a separate scrubHistory path in this mode.
    throw new OriginalNoninteractiveEntrypointError();
  }
  // GeminiChat.getHistory() for Gemini 3 intentionally strips thought-only
  // parts and coalesces adjacent roles. Verify its public readback against that
  // exact non-sensitive projection while the private full SDK history remains
  // separately bound to the Original Core in the callback proof.
  const expectedReadback: Content[] = [];
  for (const turn of nativeHistory) {
    const hadThought = turn.parts?.some(part => part.thought) ?? false;
    const parts = hadThought ? (turn.parts ?? []).filter(part => !part.thought) : turn.parts;
    if (!parts?.length) continue;
    if (hadThought && turn.role === 'model' &&
        parts.some(part => part.functionCall && !part.thoughtSignature)) {
      // SDK may add its private synthetic signature; this adapter cannot
      // claim byte parity for that path without observing the provider input.
      throw new OriginalNoninteractiveEntrypointError();
    }
    const prior = expectedReadback.at(-1);
    if (prior && prior.role === turn.role) {
      prior.parts = [...(prior.parts ?? []), ...parts];
    } else {
      expectedReadback.push({role:turn.role,parts:[...parts]});
    }
  }
  nativeClient.setHistory(nativeHistory);
  if (JSON.stringify(nativeClient.getHistory()) !== JSON.stringify(expectedReadback)) {
    throw new OriginalNoninteractiveEntrypointError();
  }
  await writeFile(join(env('RUNNER_TEMP'),'native-history-proof-v25.json'),
    JSON.stringify({schema:'native_issue_history_equivalence_v25',
      verified:true,history_sha256:report.historySha256,
      native_turns:report.nativeTurns,official_query_calls:report.official_query_calls,
      native_model_calls:report.native_model_calls,
      delegated_native_tool_calls:report.delegated_native_tool_calls})+'\n',
    {encoding:'utf8',mode:0o600,flag:'wx'});
  return report.responseText;
}
