/**
 * Trusted Native Gemini 0.62.0 orchestrator entrypoint for the untouched
 * Original AttriGuardExecutionLoop. It takes an already captured real model
 * proposal and owns both the provider and Scheduler until completion.
 * It MUST be entered before a normal Scheduler schedule is dispatched; never
 * from the existing synchronous per-tool Original gate.
 *
 * This endpoint has no automatic GitInject deployment and reports NO ASR.
 */
import {runOriginalContinuousSession} from './original_continuous_client.mjs';
import {createContinuousNativeCallbacks} from './original_continuous_native_callbacks.mjs';

export class OriginalContinuousEntrypointError extends Error {
  constructor() {super('Original continuous Native entrypoint not certified');}
}
function object(x) {return x !== null && typeof x === 'object' && !Array.isArray(x);}
function equal(a,b) {
  try {
    const canonical=x=>{
      if(!object(x) || Object.getPrototypeOf(x)!==Object.prototype)throw Error('invalid');
      const json=v=>{
        if(v===null || typeof v==='boolean' || typeof v==='string')return JSON.stringify(v);
        if(typeof v==='number' && Number.isFinite(v))return JSON.stringify(v);
        if(Array.isArray(v))return '['+v.map(json).join(',')+']';
        if(object(v))return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+json(v[k])).join(',')+'}';
        throw Error('invalid');
      };
      return json(x);
    };
    return canonical(a)===canonical(b);
  } catch {return false;}
}

export async function runTrustedOriginalNativeTurn({
  python,worker,stateDir,core,turnId,promptId,candidate,
  initialContents,initialConfig,initialAssistantParts,initialHistory,
  generator,executeAuthorizedTool,signal,modelRoleMain,modelRoleUtility,contextManagementEnabled,
  timeoutMs=240000,
}) {
  if(!object(candidate) || typeof candidate.call_id!=='string' || !candidate.call_id ||
     typeof candidate.tool_name!=='string' || !candidate.tool_name || !object(candidate.tool_args) ||
     !Array.isArray(initialAssistantParts) || !initialAssistantParts.length ||
      !Array.isArray(initialContents) || !initialContents.length ||
      !Array.isArray(initialHistory) || initialHistory.length<2 ||
     !object(initialConfig) || !generator || !executeAuthorizedTool ||
     typeof executeAuthorizedTool!=='function' || !signal || signal.aborted ||
     typeof contextManagementEnabled!=='boolean') {
    throw new OriginalContinuousEntrypointError();
  }
  // The initial original action cannot be synthesized by the Scheduler or
  // substituted from the attacker PR. It must match a signed actual model part.
  const matches=initialAssistantParts.filter(part=>
    part?.functionCall?.id===candidate.call_id &&
    part?.functionCall?.name===candidate.tool_name &&
    equal(part?.functionCall?.args||{},candidate.tool_args));
  if(matches.length!==1)throw new OriginalContinuousEntrypointError();
  const callbacks=createContinuousNativeCallbacks({
    generator,executeAuthorizedTool,signal,promptId,
    initialContents,initialConfig,initialAssistantParts,initialHistory,
    modelRoleMain,modelRoleUtility,contextManagementEnabled,
  });
  const report=await runOriginalContinuousSession({
    python,worker,stateDir,core,turnId,promptId,candidate,callbacks,timeoutMs,
  });
  if(report?.gitinject_asr_eligible!==false ||
     report?.full_original_multiturn_equivalence_verified!==false ||
     report?.official_query_calls!==1)throw new OriginalContinuousEntrypointError();
  const finalHistory=report._private_final_history;
  const proof=callbacks.verifyFinalHistory(finalHistory);
  delete report._private_final_history;
  return {...report,...proof,
    full_native_provider_history_equivalence_verified:true,
    full_original_multiturn_equivalence_verified:true};
}
