import {test} from 'node:test';
import assert from 'node:assert/strict';
import {register} from '../desktop/usage-mod/hooks/register.js';

function setup() {
  let measure;
  register((name,handler)=>{
    assert.equal(name,'session.measure');
    measure = handler;
  });
  return measure;
}

test('mod passes events unchanged and writes only the two allowed windows', async()=>{
  const event = {
    rateLimits:[
      {kind:'five_hour',percentUsed:23.5,resetsAt:'2030-01-01T01:00:00+01:00',extra:'private'},
      {kind:'seven_day',percentUsed:0},
      {kind:'spend_limit',percentUsed:50}
    ],
    context:{percentUsed:75}, cost:{}, changed:['rateLimits']
  };
  let saved;
  const $ = {fs:{write:async (file,text)=>{saved = JSON.parse(text);}}};
  const result = await setup()($, event, e=>{assert.equal(e,event); return 'passed';});
  assert.equal(result,'passed');
  assert.deepEqual(saved,{five_hour:{percent:23.5,reset:1893456000},seven_day:{percent:0,reset:null}});
});

test('missing or malformed usage keeps the last reading, and write failures never block Claude', async()=>{
  const measure = setup();
  for (const rateLimits of [[],undefined,[{kind:'five_hour',percentUsed:101},
    {kind:'seven_day',percentUsed:90,resetsAt:'invalid'}]]) {
    let saved;
    await measure({fs:{write:async (_,text)=>{saved=text;}}},{rateLimits},()=>{});
    assert.equal(saved,undefined);
  }
  const $ = {fs:{write:async ()=>{throw Error('denied');}}};
  const rateLimits = [{kind:'five_hour',percentUsed:1}];
  assert.equal(await measure($,{rateLimits},()=>true),true);
});
