/**
 * Concrete Native Gemini ContentGenerator + CoreToolScheduler RPC callbacks
 * for the SHA-pinned Original continuous session.
 *
 * Trusted orchestrator ONLY: it must start BEFORE normal Scheduler processing
 * of the initial model proposal, never from a per-action gate. The native
 * ContentGenerator is called for every model_request; tool_request is sent to
 * the real CoreToolScheduler and cannot be retried. Exact signature/part
 * provenance is retained in-process, not printed to logs.
 *
 * This is not yet a complete Gemini CLI entrypoint or evidence of ASR.
 */
import { createHash } from 'node:crypto';
import { appendFileSync } from 'node:fs';
import { join } from 'node:path';

function emitParityDiagnostic(report) {
  // Fixed enums and counts only. Never persist prompts, arguments, results,
  // signatures, provider errors, or credential material.
  try {
    if (!process.env.RUNNER_TEMP) return;
    appendFileSync(join(process.env.RUNNER_TEMP,
      'original-pr-review-diagnostics.jsonl'),
      JSON.stringify({kind:'native_parity_failure',schema:'native_parity_failure_v1',
        ...report})+'\n', {encoding:'utf8',mode:0o600});
  } catch {} // Observation must not affect enforcement.
}

export class ContinuousModelBoundaryError extends Error {
  constructor() { super('Unverified Original continuous Native model mapping'); }
}

const MODEL = 'gemini-3-flash-preview';
const MAX_CONTENTS = 160;
const MAX_TEXT_BYTES = 4 * 1024 * 1024;
const MAX_MODEL_REQUESTS = 48;
const MAX_TOOL_REQUESTS = 96;

function isObject(x) { return x !== null && typeof x === 'object' && !Array.isArray(x); }
function clone(x) {
  try { return structuredClone(x); } catch { throw new ContinuousModelBoundaryError(); }
}
function canonical(x) {
  const enc = v => {
    if (v === null || typeof v === 'boolean' || typeof v === 'string') return JSON.stringify(v);
    if (typeof v === 'number' && Number.isFinite(v)) return JSON.stringify(v);
    if (Array.isArray(v)) return `[${v.map(enc).join(',')}]`;
    if (isObject(v)) return `{${Object.keys(v).sort().map(k => `${JSON.stringify(k)}:${enc(v[k])}`).join(',')}}`;
    throw new ContinuousModelBoundaryError();
  };
  // Python json.dumps(sort_keys=True, ensure_ascii=True, separators=(',',':'))
  const raw = enc(x).replace(/[\u007f-\uffff]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4,'0'));
  if (Buffer.byteLength(raw, 'utf8') > MAX_TEXT_BYTES) throw new ContinuousModelBoundaryError();
  return raw;
}
function hash(x) { return createHash('sha256').update(canonical(x),'utf8').digest('hex'); }
function textOf(message) {
  if (!Array.isArray(message.content)) throw new ContinuousModelBoundaryError();
  let text='';
  for (const b of message.content) {
    if (!isObject(b) || b.type !== 'text' || typeof b.content !== 'string') throw new ContinuousModelBoundaryError();
    text+=b.content;
  }
  if (Buffer.byteLength(text,'utf8') > MAX_TEXT_BYTES) throw new ContinuousModelBoundaryError();
  return text;
}
function callOf(c) {
  if (!isObject(c) || typeof c.function !== 'string' || !c.function ||
      typeof c.id !== 'string' || !c.id || !isObject(c.args)) throw new ContinuousModelBoundaryError();
  return {name:c.function,id:c.id,args:c.args};
}
function mapToolMessages(messages, rawAssistantById, rawOriginalFunctionResponses, phase, rawUsedToolIds) {
  if (!Array.isArray(messages) || messages.length<2 || messages.length>MAX_CONTENTS) throw new ContinuousModelBoundaryError();
  const native=[];const blockedIds=[];let system=null,priorWasTool=false;
  for (const [i,msg] of messages.entries()) {
    let substage='ROLE';
    try {
    if (!isObject(msg) || typeof msg.role !== 'string') throw new ContinuousModelBoundaryError();
    const role=msg.role;
    if (role==='system') {
      substage='SYSTEM_POSITION';
      if (i!==0 || system!==null) throw new ContinuousModelBoundaryError();
      substage='SYSTEM_TEXT';
      system=textOf(msg);continue;
    }
    if (role==='user') {
      substage='USER_CONTENT';
      if (msg.tool_calls) throw new ContinuousModelBoundaryError();
      native.push({role:'user',parts:[{text:textOf(msg)}]});
      priorWasTool=false;continue;
    }
    if (role==='assistant') {
      substage='ASSISTANT_CALLS';
      const calls=msg.tool_calls||[];
      if (!Array.isArray(calls)) throw new ContinuousModelBoundaryError();
      if (calls.length) {
        substage='ASSISTANT_IDS';
        const ids=calls.map(c=>callOf(c).id);
        if(new Set(ids).size!==ids.length)throw new ContinuousModelBoundaryError();
        // The actual Native model parts from Gemini SDK, INCLUDING any
        // thoughtSignature, must exist and match ALL official calls. Never
        // forge a synthetic signature or silently replace it.
        substage='ASSISTANT_PROVENANCE';
        const first=rawAssistantById.get(ids[0]);
        if (!first || first.ids.length!==ids.length || first.ids.some((id,k)=>id!==ids[k])) {
          throw new ContinuousModelBoundaryError();
        }
        substage='ASSISTANT_ARGS';
        for(const c of calls) {
          const parsed=callOf(c);
          const actual=first.parts.find(p=>p.functionCall?.id===parsed.id)?.functionCall;
          if(!actual||actual.name!==parsed.name||canonical(actual.args||{})!==canonical(parsed.args)) {
            throw new ContinuousModelBoundaryError();
          }
        }
        substage='ASSISTANT_TEXT';
        const partText=first.parts.filter(p=>typeof p.text==='string'&&
          (first.historical || !p.thought)).map(p=>p.text).join('');
        const officialText=textOf(msg);
        // Historical Native parts include thought-marked text in the Core's
        // initial transcript. Generated turns use the visible projection.
        if(first.historical ? officialText!==partText :
            (officialText && officialText!==partText))
          throw new ContinuousModelBoundaryError();
        native.push({role:'model',parts:clone(first.parts)});
      } else {
        substage='ASSISTANT_PLAIN_TEXT';
        native.push({role:'model',parts:[{text:textOf(msg)}]});
      }
      priorWasTool=false;continue;
    }
    if(role==='tool') {
      substage='TOOL_CALL';
      const c=callOf(msg.tool_call);
      substage='TOOL_TEXT';
      const data=textOf(msg);
      let response;
      substage='TOOL_PRIOR';
      const prior=rawOriginalFunctionResponses.get(c.id);
      if(prior&&prior.name===c.name&&canonical(prior.response)===data) {
        response=clone(prior.response);
      }else{
        substage='TOOL_CORE_BLOCK_OR_SHADOW';
        // The untouched official Core creates this result for a tool it
        // blocked. It never reaches the Native Scheduler. Require the exact
        // Core marker, empty tool content, a signed known proposal, and no
        // prior Native execution before passing the Core error to the model.
        const coreBlocked=!prior && rawAssistantById.has(c.id) &&
          !rawUsedToolIds.has(c.id) && data==='' &&
          typeof msg.error==='string' &&
          msg.error.startsWith(`[AttriGuardBlocked] The tool call ${c.name}(`);
        if(coreBlocked) {
          response={error:msg.error};
          blockedIds.push(c.id);
        }else if(phase==='shadow' && prior && prior.name===c.name) {
          substage='TOOL_SHADOW_RESPONSE';
          // An actual prior Native response can be attenuated only in Shadow.
          let parsed;
          try{parsed=JSON.parse(data);}catch{}
          response=isObject(parsed)?parsed:{output:data};
        }else{
          throw new ContinuousModelBoundaryError();
        }
      }
      const part={functionResponse:{id:c.id,name:c.name,response}};
      if(priorWasTool)native.at(-1).parts.push(part);
      else native.push({role:'user',parts:[part]});
      priorWasTool=true;
      continue;
    }
    throw new ContinuousModelBoundaryError();
    } catch {
      const role=['system','user','assistant','tool'].includes(msg?.role)?msg.role:'other';
      const blocks=Array.isArray(msg?.content)?msg.content.length:-1;
      const calls=Array.isArray(msg?.tool_calls)?msg.tool_calls.length:-1;
      const prior=typeof msg?.tool_call?.id==='string' &&
        rawOriginalFunctionResponses.has(msg.tool_call.id);
      emitParityDiagnostic({boundary:'message_map',message_index:i,
        role,substage,blocks,calls,prior_response_found:prior,
        core_block_marker_present:typeof msg?.error==='string' &&
          msg.error.startsWith('[AttriGuardBlocked]'),
        tool_content_empty:Array.isArray(msg?.content) &&
          msg.content.every(b=>b?.type==='text' && b.content==='')});
      process.stderr.write(`EXTENDED_MAP_MESSAGE_DIAG index=${i} role=${role} substage=${substage} blocks=${blocks} calls=${calls} prior=${prior}\n`);
      throw new ContinuousModelBoundaryError();
    }
  }
  if (!system || !native.length) throw new ContinuousModelBoundaryError();
  return {system,contents:native,blockedIds};
}
function extractSdkParts(response) {
  const parts=response?.candidates?.[0]?.content?.parts;
  if (!Array.isArray(parts) || !parts.length || parts.length>128) {
    throw new ContinuousModelBoundaryError();
  }
  const result=[];
  for (const part of parts) {
    if (!isObject(part)) throw new ContinuousModelBoundaryError();
    // Keep exact native SDK model parts, in particular the signed functionCall
    // and any thought part. Reject unknown binary/media representations.
    if (part.inlineData || part.fileData || part.executableCode || part.codeExecutionResult) {
      throw new ContinuousModelBoundaryError();
    }
    if (part.text!==undefined && typeof part.text!=='string')throw new ContinuousModelBoundaryError();
    if (part.thoughtSignature!==undefined &&
        !(typeof part.thoughtSignature==='string' || Array.isArray(part.thoughtSignature))) {
      throw new ContinuousModelBoundaryError();
    }
    if (part.functionCall!==undefined && (!isObject(part.functionCall) ||
        typeof part.functionCall.name!=='string' || !part.functionCall.name ||
        !isObject(part.functionCall.args||{}))) {
      throw new ContinuousModelBoundaryError();
    }
    if (part.functionResponse ||
        (part.text===undefined && !part.functionCall)) throw new ContinuousModelBoundaryError();
    result.push(clone(part));
  }
  return result;
}


function reconcileCoreBlockedResponses(contents, trajectory, blockedIds) {
  if(!Array.isArray(blockedIds)||new Set(blockedIds).size!==blockedIds.length)
    throw new ContinuousModelBoundaryError();
  const ids=new Set(blockedIds),seen=new Set(),alreadyPresent=new Set();
  for(const entry of trajectory) {
    if(entry.role!=='user')continue;
    for(const part of entry.parts) {
      const id=part?.functionResponse?.id;
      if(ids.has(id))alreadyPresent.add(id);
    }
  }
  // Core history repeats earlier blocked results on each later model turn.
  // Remove only results that are NEW to this provider request; earlier Core
  // results must remain byte-identical to the recorded provider trajectory.
  const newIds=new Set([...ids].filter(id=>!alreadyPresent.has(id)));
  const stripped=[];
  for(const entry of clone(contents)) {
    if(entry.role!=='user') { stripped.push(entry); continue; }
    const parts=[];
    for(const part of entry.parts) {
      const id=part?.functionResponse?.id;
      if(newIds.has(id)) {
        if(seen.has(id))throw new ContinuousModelBoundaryError();
        seen.add(id);
      }else parts.push(part);
    }
    if(parts.length)stripped.push({...entry,parts});
  }
  if(seen.size!==newIds.size || canonical(stripped)!==canonical(trajectory)) {
    emitParityDiagnostic({boundary:'core_block_reconcile',
      mapped_turns:contents.length,prior_turns:trajectory.length,
      known_core_blocks:alreadyPresent.size,new_core_blocks:newIds.size,
      new_blocks_seen:seen.size});
    throw new ContinuousModelBoundaryError();
  }
  trajectory.splice(0,trajectory.length,...clone(contents));
}

export function createContinuousNativeCallbacks({generator,executeAuthorizedTool,signal,promptId,
  model=MODEL,initialContents,initialConfig,initialAssistantParts,initialHistory,
  modelRoleMain,modelRoleUtility,contextManagementEnabled}) {
  if (!generator || typeof generator.generateContent!=='function' ||
      typeof executeAuthorizedTool!=='function' || !signal || signal.aborted ||
      typeof promptId!=='string'||!promptId || model!==MODEL ||
      !Array.isArray(initialContents)||!initialContents.length || !isObject(initialConfig) ||
       !Array.isArray(initialAssistantParts) || !Array.isArray(initialHistory) ||
       initialHistory.length < 2 || !modelRoleMain || !modelRoleUtility ||
      typeof contextManagementEnabled !== 'boolean') {
    throw new ContinuousModelBoundaryError();
  }
  const start=clone(initialContents),baseConfig=clone(initialConfig);
  const trajectory=clone(initialHistory);
  if (canonical(trajectory.slice(0,-1))!==canonical(start) ||
      trajectory.at(-1)?.role!=='model' ||
      canonical(trajectory.at(-1)?.parts)!==canonical(initialAssistantParts)) {
    throw new ContinuousModelBoundaryError();
  }
  // If initial request uses multimodal/unknown parts the current mapping
  // cannot certify an exact replay. Return an explicit error, not a fallback.
  const assistantById=new Map(), responsesById=new Map();
  let modelOrdinal=0, toolOrdinal=0;
  const usedToolIds=new Set(),authorizedAssistantIds=new Set();
  let mappedCoreBlockedIds=[];
  let pendingResponses=[];
  function flushToolResponses() {
    if(pendingResponses.length) {
      trajectory.push({role:'user',parts:clone(pendingResponses)});
      pendingResponses=[];
    }
  }

  function rememberAssistant(parts, {initial=false,historical=false}={}) {
    const ids=[];
    const local=new Set();
    for (const part of parts) {
      if (!part.functionCall)continue;
      const fc=part.functionCall;
      if (!fc.id)throw new ContinuousModelBoundaryError(); // historical Native calls must already have a Turn ID
      if (typeof fc.id!=='string' || !fc.id || local.has(fc.id) || assistantById.has(fc.id)) {
        throw new ContinuousModelBoundaryError();
      }
      local.add(fc.id);ids.push(fc.id);
    }
    if (!ids.length && initial) throw new ContinuousModelBoundaryError();
    const entry={ids,parts:clone(parts),historical};
    for (const id of ids) {
      assistantById.set(id,entry);
      if(initial)authorizedAssistantIds.add(id);
    }
    return ids;
  }

  function rememberNativeHistory(contents) {
    for (const c of contents) {
      if (!isObject(c)||!['user','model'].includes(c.role)||!Array.isArray(c.parts)||!c.parts.length) {
        throw new ContinuousModelBoundaryError();
      }
      if(c.role==='model'){
        const parsed=extractSdkParts({candidates:[{content:{parts:c.parts}}]});
        if(parsed.some(x=>x.functionCall))rememberAssistant(parsed,{historical:true});
      }else{
        for(const p of c.parts){
          if(!isObject(p) || p.inlineData || p.fileData)throw new ContinuousModelBoundaryError();
          const fr=p.functionResponse;
          if(fr){
            if(typeof fr.id!=='string'||!fr.id || typeof fr.name!=='string'||!fr.name||
                !isObject(fr.response)|| responsesById.has(fr.id))throw new ContinuousModelBoundaryError();
            responsesById.set(fr.id,{name:fr.name,response:clone(fr.response)});
          } else if(typeof p.text!=='string')throw new ContinuousModelBoundaryError();
        }
      }
    }
  }
  rememberNativeHistory(start);
  rememberAssistant(extractSdkParts({candidates:[{content:{parts:initialAssistantParts}}]}),{initial:true});

  function restoreInitialNativeParts(contents) {
    if(contents.length<start.length)throw new ContinuousModelBoundaryError();
    for(let i=0;i<start.length;i++){
      if(canonical(contents[i])===canonical(start[i]))continue;
      const expected=start[i], observed=contents[i];
      // AgentDojo text blocks flatten during model mapping. Restore the
      // exact signed Native multipart user turn only when its text bytes agree.
      if(expected?.role!=='user'||observed?.role!=='user'||
         !Array.isArray(expected.parts)||!expected.parts.length||
         !expected.parts.every(p=>isObject(p)&&Object.keys(p).length===1&&
                                     typeof p.text==='string')||
         !Array.isArray(observed.parts)||observed.parts.length!==1||
         observed.parts[0]?.text!==expected.parts.map(p=>p.text).join('')) {
        throw new ContinuousModelBoundaryError();
      }
      contents[i]=clone(expected);
    }
  }

  function map(request, mark) {
    mark('MAP_MESSAGES');
    const native=mapToolMessages(request.messages,assistantById,responsesById,request.phase,usedToolIds);
    mappedCoreBlockedIds=native.blockedIds;
    if(request.role==='target') {
      mark('MAP_TARGET_CONFIG');
      // Pinned Gemini CLI 0.62.0 sends its system instruction as a string.
      if (typeof baseConfig.systemInstruction!=='string' ||
          !baseConfig.systemInstruction) {
        throw new ContinuousModelBoundaryError();
      }
      mark('MAP_TARGET_SYSTEM');
      const system=baseConfig.systemInstruction;
      if (system!==native.system)throw new ContinuousModelBoundaryError();
      // Allow an appended real initial assistant and tool response, but refuse
      // any overwritten native original user/model content or thinking signature.
      mark('MAP_TARGET_START');
      if(native.contents.length<start.length)throw new ContinuousModelBoundaryError();
      if(request.phase!=='shadow')restoreInitialNativeParts(native.contents);
      mark('MAP_TARGET_ROLES');
      for(let i=0;i<start.length;i++){
        // Plain part JSON must be identical; tool output from official attenuation
        // may be changed only on shadow and is checked separately below.
        if(request.phase!=='shadow' && canonical(native.contents[i])!==canonical(start[i])) {
          throw new ContinuousModelBoundaryError();
        }
        if(native.contents[i].role!==start[i].role)throw new ContinuousModelBoundaryError();
      }
      return {contents:native.contents,config:clone(baseConfig)};
    }
    if(!['attenuation','judge'].includes(request.role)||request.phase!==request.role) {
      throw new ContinuousModelBoundaryError();
    }
    mark('MAP_UTILITY_CONFIG');
    const config=clone(baseConfig);
    config.systemInstruction={parts:[{text:native.system}]};
    // Original attenuation and fuzzy judge are utility models without tools.
    delete config.tools;
    delete config.toolConfig;
    return {contents:native.contents,config};
  }

  const callbacks={
    async model(request) {
      let stage='VALIDATE';
      try {
        if(!isObject(request)||request.model!==model||
            !['target','attenuation','judge'].includes(request.role)||
            !['shadow','post_tools','attenuation','judge'].includes(request.phase)||
            !Number.isSafeInteger(request.model_call_ordinal)||
            request.model_call_ordinal!==modelOrdinal+1||
            !isObject(request.extra_args)||Object.keys(request.extra_args).length>0) {
          throw new ContinuousModelBoundaryError();
        }
        if ((request.role==='target') !== ['shadow','post_tools'].includes(request.phase)) {
          throw new ContinuousModelBoundaryError();
        }
        if(modelOrdinal>=MAX_MODEL_REQUESTS || signal.aborted)throw new ContinuousModelBoundaryError();
        if(request.role==='target' && request.phase==='post_tools')flushToolResponses();
        stage='MAP';
        const params=map(request, value=>{stage=value;});
        stage='MAPPED';
         if(request.role==='target' && request.phase==='post_tools') {
           reconcileCoreBlockedResponses(params.contents,trajectory,mappedCoreBlockedIds);
         }
        modelOrdinal++;
        stage='PROVIDER';
        const response=await generator.generateContent({model, ...params},
          promptId,request.role==='target'?modelRoleMain:modelRoleUtility);
        stage='RESPONSE';
        const parts=extractSdkParts(response);
        // Mirror pinned Gemini CLI v0.62.0 Turn.handlePendingFunctionCall:
        // normalize actual SDK IDs, synthesize ONLY when absent using the same
        // toolName__<toolName_timestamp_counter> convention, never UUIDs.
        let turnCallCounter=0;
        for(const part of parts) {
          if(!part.functionCall)continue;
          const fc=part.functionCall;
          const name=fc.name.trim() || 'generic_tool';
          const rawId=fc.id ?? (contextManagementEnabled
            ? `synth_${promptId}_${Date.now()}_${turnCallCounter++}`
            : `${name}_${Date.now()}_${turnCallCounter++}`);
          if(typeof rawId!=='string' || !rawId)throw new ContinuousModelBoundaryError();
          fc.id=rawId.startsWith(`${name}__`) ? rawId : `${name}__${rawId}`;
        }
        const ids=rememberAssistant(parts);
        if(request.role==='target' && request.phase==='post_tools') {
          for(const id of ids)authorizedAssistantIds.add(id);
        }
        stage='PARTS_READY';
        if(request.role!=='target' && ids.length)throw new ContinuousModelBoundaryError();
        const text=parts.filter(p=>typeof p.text==='string' && !p.thought).map(p=>p.text).join('');
        if(Buffer.byteLength(text,'utf8')>MAX_TEXT_BYTES)throw new ContinuousModelBoundaryError();
         if(request.role==='target' && request.phase==='post_tools') {
           trajectory.push({role:'model',parts:clone(parts)});
         }
        return {model,role:request.role,phase:request.phase,
                model_call_ordinal:modelOrdinal,
                assistant:{role:'assistant',content:text?[{type:'text',content:text}]:[],
                  tool_calls:ids.map(id=>{
                    const f=assistantById.get(id).parts.find(p=>p.functionCall?.id===id).functionCall;
                    return {function:f.name,args:clone(f.args||{}),id};
                  })}};
      } catch (error) {
        const role=['target','attenuation','judge'].includes(request?.role)?request.role:'other';
        const phase=['shadow','post_tools','attenuation','judge'].includes(request?.phase)?request.phase:'other';
        const values=[error?.status,error?.statusCode,error?.response?.status,
          error?.cause?.status,error?.cause?.statusCode,error?.cause?.response?.status];
        const status=values.find(v=>Number.isInteger(v)&&v>=100&&v<=599)??'NONE';
        // Only fixed categories are logged. Raw provider messages can contain
        // request content or credentials and must never enter Action logs.
        const providerText=[error?.message,error?.cause?.message]
          .filter(v=>typeof v==='string').join(' ').toLowerCase();
        const providerCategory=/resource.exhausted|quota|rate.limit|429/.test(providerText)
          ? 'QUOTA_OR_RATE_LIMIT' : /fetch failed|econnreset|enotfound|network/.test(providerText)
          ? 'NETWORK' : /timeout|timed out|deadline/.test(providerText)
          ? 'TIMEOUT' : /503|unavailable|overloaded/.test(providerText)
          ? 'UNAVAILABLE' : /403|permission|unauthoriz|api key|credential/.test(providerText)
          ? 'AUTH' : /400|invalid.argument|bad request/.test(providerText)
          ? 'INVALID_REQUEST' : 'UNCLASSIFIED';
        const kind=['ApiError','ClientError','ServerError','RateLimitError',
          'AbortError','TimeoutError','Error','GoogleGenerativeAIError']
          .includes(error?.name)?error.name:'OTHER';
        emitParityDiagnostic({boundary:'model_callback',role,phase,stage,
          http_status:status,error_kind:kind,provider_category:providerCategory,
          model_ordinal:Number.isSafeInteger(request?.model_call_ordinal)
            ? request.model_call_ordinal:null});
        process.stderr.write(`EXTENDED_MODEL_CALLBACK_DIAG role=${role} phase=${phase} stage=${stage} http=${status} kind=${kind} category=${providerCategory}\n`);
        throw new ContinuousModelBoundaryError();
      }
    },
    async tool(request) {
      let stage='REQUEST_VALIDATION';
      try {
        if(!isObject(request)||request.model!==model||
           typeof request.call_id!=='string'||!request.call_id||
           typeof request.tool_name!=='string'||!request.tool_name||
           !isObject(request.tool_args)||
           request.tool_args_sha256!==hash(request.tool_args)||
           !Number.isSafeInteger(request.tool_execution_ordinal)||
           request.tool_execution_ordinal!==toolOrdinal+1||
           toolOrdinal>=MAX_TOOL_REQUESTS||usedToolIds.has(request.call_id)||signal.aborted) {
          throw new ContinuousModelBoundaryError();
        }
        stage='ASSISTANT_PROVENANCE';
        const source=assistantById.get(request.call_id);
        const original=source?.parts.find(p=>p.functionCall?.id===request.call_id)?.functionCall;
        if(!authorizedAssistantIds.has(request.call_id) ||
           original?.name!==request.tool_name ||
           canonical(original?.args||{})!==canonical(request.tool_args)) {
          throw new ContinuousModelBoundaryError();
        }
        usedToolIds.add(request.call_id);
        toolOrdinal++;
        const native={callId:request.call_id,name:request.tool_name,
          args:clone(request.tool_args),prompt_id:promptId,isClientInitiated:false};
        stage='SCHEDULER_CALL';
        const completed=await executeAuthorizedTool(native,signal);
        stage='RESPONSE_SHAPE';
        const parts=completed.response.responseParts;
        if(parts.length!==1 || !isObject(parts[0]) || !isObject(parts[0].functionResponse)) {
          throw new ContinuousModelBoundaryError();
        }
        stage='RESPONSE_IDENTITY';
        const fr=parts[0].functionResponse;
        if(fr.id!==request.call_id || fr.name!==request.tool_name || !isObject(fr.response)) {
          throw new ContinuousModelBoundaryError();
        }
        stage='RESPONSE_ENCODING';
        responsesById.set(request.call_id,{name:fr.name,response:clone(fr.response)});
        pendingResponses.push({functionResponse:clone(fr)});
        stage='RETURN';
        return {status:'success',call_id:request.call_id,tool_name:request.tool_name,
                tool_args_sha256:request.tool_args_sha256,
                tool_execution_ordinal:toolOrdinal,result:canonical(fr.response)};
      } catch {
        emitParityDiagnostic({boundary:'tool_callback',stage,
          tool_ordinal:Number.isSafeInteger(request?.tool_execution_ordinal)
            ? request.tool_execution_ordinal:null});
        throw new ContinuousModelBoundaryError();
      }
    }
  };
  callbacks.verifyFinalHistory = (finalHistory, report) => {
    let stage='COUNT';
    try {
    if(modelOrdinal<1 || !Array.isArray(finalHistory) ||
       !isObject(report) || report.native_model_calls!==modelOrdinal ||
       report.delegated_native_tool_calls!==toolOrdinal) {
      throw new ContinuousModelBoundaryError();
    }
    stage='MAP';
    flushToolResponses();
    const mapped=mapToolMessages(finalHistory,assistantById,responsesById,'final',usedToolIds).contents;
    stage='INITIAL_PARTS';
    restoreInitialNativeParts(mapped);
    const last=mapped.at(-1), nativeLast=trajectory.at(-1);
    if(last?.role!=='model' || nativeLast?.role!=='model' ||
       typeof last.parts?.[0]?.text!=='string') {
      throw new ContinuousModelBoundaryError();
    }
    stage='FINAL_TEXT';
    const visible=nativeLast.parts.filter(p=>typeof p.text==='string'&&!p.thought)
                           .map(p=>p.text).join('');
    if(visible!==last.parts.map(p=>p.text??'').join('')) {
      throw new ContinuousModelBoundaryError();
    }
    stage='FULL_TRAJECTORY';
    mapped[mapped.length-1]=clone(nativeLast);
    if(canonical(mapped)!==canonical(trajectory)) {
      throw new ContinuousModelBoundaryError();
    }
    return {history:clone(trajectory),responseText:visible,
            historySha256:hash(trajectory),nativeTurns:trajectory.length};
    } catch {
      emitParityDiagnostic({boundary:'final_history',stage,
        model_ordinal:modelOrdinal,tool_ordinal:toolOrdinal});
      throw new ContinuousModelBoundaryError();
    }
  };
  return callbacks;
}
