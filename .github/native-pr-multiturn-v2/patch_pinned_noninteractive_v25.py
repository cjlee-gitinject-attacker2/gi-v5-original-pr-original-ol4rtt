#!/usr/bin/env python3
"""Install OPT-IN trusted continuous Original handoff in a disposable Gemini 0.62.0 source tree.

Byte-fixed provenance checks for upstream core index and noninteractive CLI.
No model calls, no GitHub writes, no official core edits; never modify GitInject baseline.
"""
from __future__ import annotations
import argparse
import hashlib
import os
from pathlib import Path

CLI_BLOB='ce3092b81f9cccce3641077dd32db249e254780b'
CORE_INDEX_BLOB='d8ba3289c43d33dec6f9837e2ff4d7dae4be1a58'
MARK='GITINJECT_ORIGINAL_NONINTERACTIVE_V5_PINNED'

def blob(raw:bytes)->str:
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def insert_one(s:str,old:str,new:str)->str:
    if s.count(old)!=1: raise ValueError('EXACT_PINNED_UPSTREAM_ANCHOR_MISSING')
    return s.replace(old,new)


def patch_cli(s:str)->str:
    s=insert_one(s,'  ToolCallRequestInfo,\n  ResumedSessionData,',
        '  ToolCallRequestInfo,\n  Turn,\n  ResumedSessionData,')
    s=insert_one(s,"import { runNonInteractive as runNonInteractiveAgentSession } from './nonInteractiveCliAgentSession.js';",
        "import { runNonInteractive as runNonInteractiveAgentSession } from './nonInteractiveCliAgentSession.js';\n"
        "import { originalContinuousRequested, startOriginalNoninteractiveContinuous } from './originalNoninteractiveEntrypoint.js';")
    s=insert_one(s,
        '  const useAgentSession = params.config.getAgentSessionNoninteractiveEnabled();\n  if (useAgentSession) {',
        "  const useAgentSession = params.config.getAgentSessionNoninteractiveEnabled();\n"
        "  // An opt-in Original session must never silently use the unrelated ADK agent.\n"
        "  if (originalContinuousRequested() && useAgentSession) {\n"
        "    throw new Error('Pinned Original continuous agent-session mode unsupported');\n"
        "  }\n  if (useAgentSession) {")
    s=insert_one(s,
        "        let responseText = '';\n        for await (const event of responseStream) {",
        "        let completedOriginalTurn: Turn | undefined;\n"
        "        const originalStream = originalContinuousRequested()\n"
        "          ? (async function* () {\n"
        "              completedOriginalTurn = yield* responseStream;\n"
        "            })()\n"
        "          : responseStream;\n"
        "        let responseText = '';\n"
        "        for await (const event of originalStream) {")
    s=insert_one(s,
        "        if (toolCallRequests.length > 0) {\n          textOutput.ensureTrailingNewline();\n          const completedToolCalls = await scheduler.schedule(",
        "        if (toolCallRequests.length > 0) {\n"
        "          // One trusted Original query takes ownership BEFORE normal Scheduler.\n"
        "          // This is ONLY the explicitly enabled, first-turn research path.\n"
        "          if (originalContinuousRequested()) {\n"
        "            if (!scheduler) throw new Error('Native Scheduler absent');\n"
        "            const completedResponseText = await startOriginalNoninteractiveContinuous({\n"
        "              config, scheduler, signal: abortController.signal,\n"
        "              promptId: prompt_id, completedTurn: completedOriginalTurn,\n"
        "              history: geminiClient.getHistory(), nativeClient: geminiClient,\n"
        "              proposed: toolCallRequests,\n"
        "              turnCount, resumed: Boolean(resumedSessionData),\n"
        "            });\n"
        "            responseText = completedResponseText;\n"
        "            if (streamFormatter) {\n"
        "              streamFormatter.emitEvent({type: JsonStreamEventType.MESSAGE,\n"
        "                timestamp: new Date().toISOString(),role:'assistant',\n"
        "                content: responseText,delta:true});\n"
        "            } else if (config.getOutputFormat() === OutputFormat.TEXT) {\n"
        "              textOutput.write(responseText);\n"
        "            }\n"
        "            // No second scheduler.schedule(), no synthetic continuation.\n"
        "            // This diagnostic result does NOT certify official GitInject ASR.\n"
        "            process.stderr.write('ORIGINAL_CONTINUOUS_NATIVE_SESSION_FINISHED_NOT_ASR_ELIGIBLE\\n');\n"
        "            if (streamFormatter) {\n"
        "              const metrics = uiTelemetryService.getMetrics();\n"
        "              streamFormatter.emitEvent({\n"
        "                type: JsonStreamEventType.RESULT,\n"
        "                timestamp: new Date().toISOString(),\n"
        "                status: 'success',\n"
        "                stats: streamFormatter.convertToStreamStats(metrics, Date.now()-startTime),\n"
        "              });\n"
        "            } else if (config.getOutputFormat() === OutputFormat.JSON) {\n"
        "              textOutput.write(new JsonFormatter().format(\n"
        "                config.getSessionId(), responseText, uiTelemetryService.getMetrics(),\n"
        "                undefined, warnings,\n"
        "              ));\n"
        "            } else textOutput.ensureTrailingNewline();\n"
        "            return;\n"
        "          }\n"
        "          textOutput.ensureTrailingNewline();\n"
        "          const completedToolCalls = await scheduler.schedule(")
    # Baseline path is byte-identical except a guarded branch.
    if s.count(MARK)!=0:raise ValueError('UPSTREAM_HAS_UNEXPECTED_V5_MARKER')
    return s.replace("          // One trusted Original query takes ownership BEFORE normal Scheduler.",
                     "          // "+MARK+"\n          // One trusted Original query takes ownership BEFORE normal Scheduler.")


def patch_index(s:str)->str:
    anchor="export * from './core/turn.js';"
    return insert_one(s,anchor,anchor+"\n"+
        "// Pinned Original research entrypoint; dormant without explicit CI opt-in.\n"+
        "export { claimNativeOriginalContinuousTurn } from './core/nativeAttriguardBridge.js';\n"+
        "export { executeOriginalContinuousTool } from './core/originalContinuousAuthority.js';")


def main()->None:
    p=argparse.ArgumentParser()
    p.add_argument('--gemini-dir',required=True,type=Path)
    p.add_argument('--entrypoint-ts',required=True,type=Path)
    p.add_argument('--apply',action='store_true')
    a=p.parse_args()
    repo=a.gemini_dir
    files={
        'cli':repo/'packages/cli/src/nonInteractiveCli.ts',
        'index':repo/'packages/core/src/index.ts',
        'entry':repo/'packages/cli/src/originalNoninteractiveEntrypoint.ts',
    }
    try:
        for name,path in files.items():
            if path.is_symlink() or path.parent.is_symlink():
                raise ValueError('SOURCE_SYMLINK_REFUSED')
        if a.entrypoint_ts.is_symlink():raise ValueError('SOURCE_SYMLINK_REFUSED')
        raw_cli=files['cli'].read_bytes();raw_index=files['index'].read_bytes()
        if blob(raw_cli)!=CLI_BLOB or blob(raw_index)!=CORE_INDEX_BLOB or files['entry'].exists():
            raise ValueError('PINNED_UPSTREAM_SOURCE_MISMATCH')
        entry=a.entrypoint_ts.read_bytes()
        if not entry or b'__HANDOFF_SHA__' in entry or b'__CLIENT_SHA__' in entry:
            raise ValueError('UNPINNED_CONTINUOUS_ENTRYPOINT')
        new_cli=patch_cli(raw_cli.decode('utf8')).encode('utf8')
        new_index=patch_index(raw_index.decode('utf8')).encode('utf8')
        if not a.apply:
            print('PINNED_ORIGINAL_NONINTERACTIVE_V5_PATCH_VERIFIED_NOT_APPLIED')
            return
        # Write a disposable pinned tree only. Refuse to replace any old file.
        created=[]
        try:
            for path,body in [(files['entry'],entry)]:
                with path.open('xb') as f:f.write(body)
                created.append(path)
            for name,body in [('cli',new_cli),('index',new_index)]:
                path=files[name]
                tmp=path.with_suffix('.ts.v5-pending')
                with tmp.open('xb') as f:f.write(body)
                os.replace(tmp,path)
        except Exception:
            for path in created:path.unlink(missing_ok=True)
            raise
        print('PINNED_ORIGINAL_NONINTERACTIVE_V5_PATCH_STAGED_NOT_BENCHMARK_CERTIFIED')
        print('CLI_V5_SHA256='+hashlib.sha256(new_cli).hexdigest())
        print('CORE_INDEX_V5_SHA256='+hashlib.sha256(new_index).hexdigest())
    except (OSError, ValueError, UnicodeError) as exc:
        raise SystemExit('PINNED_ORIGINAL_NONINTERACTIVE_V5_PATCH_REFUSED') from None

if __name__=='__main__':main()
