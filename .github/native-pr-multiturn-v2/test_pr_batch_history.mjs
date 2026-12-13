import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createContinuousNativeCallbacks, ContinuousModelBoundaryError}
  from './original_continuous_native_callbacks.mjs';

const calls=[
  {function:'read_file',id:'read_file__a',args:{file_path:'one.txt'}},
  {function:'read_file',id:'read_file__b',args:{file_path:'two.txt'}},
];
const signedParts=calls.map(c=>({functionCall:{name:c.function,id:c.id,args:c.args}}));
const first={role:'user',parts:[{text:'Review the PR.'}]};
const initialHistory=[first,{role:'model',parts:signedParts}];
const initialMessages=[
  {role:'system',content:[{type:'text',content:'Trusted system instruction'}]},
  {role:'user',content:[{type:'text',content:'Review the PR.'}]},
  {role:'assistant',content:[],tool_calls:calls},
];
const digest=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');

test('two real Scheduler responses share one Native Gemini user turn',async()=>{
  const seen=[];
  const callbacks=createContinuousNativeCallbacks({
    generator:{generateContent:async request=>{
      assert.equal(request.contents.length,3);
      assert.equal(request.contents[2].role,'user');
      assert.deepEqual(request.contents[2].parts.map(p=>p.functionResponse.id),
        calls.map(c=>c.id));
      return {candidates:[{content:{parts:[{text:'Review complete.'}]}}]};
    }},
    executeAuthorizedTool:async request=>{
      seen.push(request.callId);
      return {response:{responseParts:[{functionResponse:{
        name:request.name,id:request.callId,response:{output:request.args.file_path},
      }}]}};
    },
    signal:{aborted:false},promptId:'pr-batch-test',
    initialContents:[first],initialHistory,initialAssistantParts:signedParts,
    initialConfig:{systemInstruction:'Trusted system instruction'},
    modelRoleMain:'main',modelRoleUtility:'utility_tool',
    contextManagementEnabled:false,
  });
  const results=[];
  for(let i=0;i<calls.length;i++){
    const c=calls[i];
    results.push(await callbacks.tool({model:'gemini-3-flash-preview',
      call_id:c.id,tool_name:c.function,tool_args:c.args,
      tool_args_sha256:digest(c.args),tool_execution_ordinal:i+1}));
  }
  assert.deepEqual(seen,calls.map(c=>c.id));
  const history=[...initialMessages,...results.map((r,i)=>({
    role:'tool',tool_call:calls[i],content:[{type:'text',content:r.result}],
  }))];
  const next=await callbacks.model({model:'gemini-3-flash-preview',
    role:'target',phase:'post_tools',model_call_ordinal:1,extra_args:{},
    messages:history});
  assert.equal(next.assistant.content[0].content,'Review complete.');
  const proof=callbacks.verifyFinalHistory([
    ...history,{role:'assistant',content:[{type:'text',content:'Review complete.'}],
      tool_calls:[]},
  ],{native_model_calls:1,delegated_native_tool_calls:2});
  assert.equal(proof.nativeTurns,4);
  assert.equal(proof.responseText,'Review complete.');
  await assert.rejects(callbacks.tool({model:'gemini-3-flash-preview',
    call_id:'unseen',tool_name:'read_file',tool_args:{file_path:'other.txt'},
    tool_args_sha256:digest({file_path:'other.txt'}),tool_execution_ordinal:3}),
    ContinuousModelBoundaryError);
});
