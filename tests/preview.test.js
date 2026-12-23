const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Load the scripts as classic scripts, in HTML order. Stub only the DOM surfaces
// the simulator uses. This exercises the wiring without installing a browser.
function load(live=false) {
  const root = path.join(__dirname,'..');
  const html = fs.readFileSync(path.join(root,'index.html'),'utf8');
  function element(props) {
    return Object.assign({
      setAttribute(k,v) { this[k] = String(v); },
      classList: { toggle(k,v) { this[k] = v; }, contains(k) { return !!this[k]; } },
      style: { setProperty(k,v) { this[k] = v; } }
    }, props);
  }
  const ids = {};
  for (const [tag,id] of html.matchAll(/<[^>]* id="([^"]+)"[^>]*>/g)) {
    ids[id] = element({id,value:tag.match(/value="(\d+)"/)?.[1],checked:tag.includes('checked')});
  }
  const items = key => Array.from(html.matchAll(new RegExp('data-'+key+'="([^"]+)"','g')),
    ([,value])=>element({dataset:{[key]:value}}));
  const states = items('state'), scales = items('scale'), cases = items('case');
  const document = {
    body:element(),
    getElementById:id=>ids[id],
    querySelectorAll:sel=>({'[data-state]':states,'[data-scale]':scales,'[data-case]':cases})[sel]
  };
  document.body.classList.live=live;
  let step, poll, tvPoll;
  ids.networks.replaceChildren = ids.tvFiles.replaceChildren = function(...items) {this.items = items;};
  ids.actionDialog.showModal = () => { ids.actionDialog.open = true; };
  ids.actionDialog.close = () => { ids.actionDialog.open = false; ids.actionDialog.onclose(); };
  const responses = [], actions = [];
  let enabled = false;
  const env = vm.createContext({document,AbortSignal,matchMedia:()=>({matches:false}),
    Option:function(label,value) { this.label=label; this.value=value; },
    setTimeout(fn,ms) { if(ms===500) poll=fn; if(ms===1500) tvPoll=fn; },
    fetch:async (url, opts)=>{
      if (url==='/tv') return {ok:true,json:async()=>({})};
      if (url==='/integration') {
        if (opts.method==='POST') {
          const {action} = JSON.parse(opts.body);
          actions.push(action);
          enabled = action==='enable';
        }
        return {ok:true,json:async()=>({enabled})};
      }
      assert.equal(url,'/activity');
      const data=responses.shift();
      if (!data) throw new Error('helper stopped');
      return {ok:true,json:async()=>data};
    },
    setInterval(fn,interval) { assert.equal(interval,125); step = fn; }});
  ids.screen.getContext = ()=>({fillRect() {}});
  for (const [,file] of html.matchAll(/<script defer src="([^"]+)"/g)) {
    vm.runInContext(fs.readFileSync(path.join(root,file),'utf8'),env,{filename:file});
  }
  return {env,ids,states,scales,cases,step,responses,actions,poll:()=>poll(),tvPoll:()=>tvPoll()};
}

test('live mode follows events, hides missing usage, and retries when offline',async()=>{
  const {ids,responses,poll} = load(true);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(ids.source.textContent,'TV disconnected');
  assert.equal(ids.status.textContent,'Offline');
  responses.push({pose:'idle',event:null},{pose:'working',event:'UserPromptSubmit'},
    {pose:'waiting',event:'PermissionRequest'},{pose:'offline',event:'PermissionRequest',stale:true});
  await poll();
  assert.match(ids.connection.textContent,/Waiting for Claude/);
  await poll();
  assert.equal(ids.status.textContent,'Working');
  assert.doesNotMatch(ids.screen['aria-label'],/%/);
  await poll();
  assert.equal(ids.status.textContent,'Needs input');
  assert.equal(ids.event.textContent,'PermissionRequest');
  await poll();
  assert.match(ids.connection.textContent,/10 minutes/);
  assert.equal(ids.status.textContent,'Offline');
});

test('live limits refresh even in the same pose, respect priority and clear on loss',async()=>{
  const {ids,responses,poll} = load(true);
  await new Promise(resolve=>setImmediate(resolve));
  const limits = {five_hour:{percent:0,reset:1893456000},seven_day:{percent:100,reset:null}};
  responses.push({pose:'idle',event:'Stop',limits},
    {pose:'waiting',event:'PermissionRequest',limits},
    {pose:'waiting',event:'PermissionRequest',limits:{seven_day:{percent:42.5}}},
    {pose:'idle',event:'Stop',limits:{}});
  await poll();
  assert.equal(ids.status.textContent,'Limit reached');
  assert.match(ids.five_hourReset.textContent,/Resets/);
  assert.equal(ids.five_hour.textContent,'0%');
  await poll();
  assert.equal(ids.status.textContent,'Needs input');
  await poll();
  assert.equal(ids.five_hourBar.hidden,true);
  assert.equal(ids.five_hourReset.textContent,'');
  assert.equal(ids.seven_day.textContent,'42.5%');
  assert.equal(ids.screen['aria-label'],'Needs input, Weekly 42.5%');
  await poll();
  assert.match(ids.usageNote.textContent,/no active/);
  assert.doesNotMatch(ids.screen['aria-label'],/%/);
  await poll();
  assert.equal(ids.status.textContent,'Offline');
  assert.equal(ids.seven_day.textContent,'—');
});

test('the last reading and its time stay on the card while the pet is offline',async()=>{
  const {ids,responses,poll} = load(true);
  await new Promise(resolve=>setImmediate(resolve));
  responses.push({pose:'offline',event:'Stop',stale:true,measured:1893450000,
    limits:{five_hour:{percent:12,reset:1893456000}}},{pose:'offline',event:'Stop',stale:true,limits:null});
  await poll();
  assert.equal(ids.status.textContent,'Offline');
  assert.equal(ids.five_hour.textContent,'12%');
  assert.match(ids.usageNote.textContent,/Last reported/);
  assert.doesNotMatch(ids.screen['aria-label'],/%/);
  await poll();
  assert.equal(ids.five_hour.textContent,'—');
  assert.match(ids.usageNote.textContent,/while offline/);
});

test('one white case with preview scale and pause in the demo',()=>{
  const {env,ids,cases,scales} = load();
  assert.equal(cases.length,0);
  ids.demo.onclick();
  ids.pause.onclick();
  scales[0].onclick();
  assert.equal(env.document.body.classList.native,true);
  assert.equal(ids.demo['aria-pressed'],'true');
  assert.equal(ids.pause.classList.paused,true);
  assert.equal(ids.status.textContent,'Starting');
});

test('demo loops, a manual pose interrupts, boot and completion return to idle',()=>{
  const {env} = load();
  const sim = env.createSimulator();
  sim.toggleDemo();
  const seen = new Set();
  for(let i=0;i<220;i++) {
    seen.add(sim.activity);
    sim.advance();
  }
  assert.deepEqual([...seen],['boot','idle','working','waiting','done','offline']);
  assert.equal(sim.activity,'boot');
  for(const [pose,ticks] of [['boot',20],['done',24]]) {
    sim.select(pose);
    assert.equal(sim.playing,false);
    for(let i=0;i<ticks-1;i++) sim.advance();
    assert.equal(sim.activity,pose);
    sim.advance();
    assert.equal(sim.activity,'idle');
  }
});

test('missing data, stale data and warnings preserve the right activity',()=>{
  const {env:{getView}} = load();
  assert.equal(getView('idle',null).hot,false);
  assert.equal(getView('working',[79,null]).hot,false);
  assert.equal(getView('working',[null,80]).hot,true);
  assert.equal(getView('idle',[100,0]).pose,'limit');
  for(const activity of ['waiting','working','done']) {
    assert.equal(getView(activity,[100,100]).pose,activity);
  }
  assert.deepEqual([...getView('offline',[100,80]).values],[null,null]);
});

test('page controls respond and the demo can be paused',()=>{
  const {env,ids,states,scales,step} = load();
  assert.equal(ids.status.textContent,'Working');
  ids.demo.onclick();
  ids.pause.onclick();
  for(let i=0;i<30;i++) step();
  assert.equal(ids.status.textContent,'Starting');
  ids.pause.onclick();
  for(let i=0;i<20;i++) step();
  assert.equal(ids.status.textContent,'Napping');
  ids.week.value='100';
  ids.week.oninput();
  assert.equal(ids.status.textContent,'Limit reached');
  ids.usage.checked=false;
  ids.usage.onchange();
  assert.equal(ids.week.disabled,true);
  assert.equal(ids.status.textContent,'Napping');
  assert.doesNotMatch(ids.screen['aria-label'],/%/);
  for(const button of states) {
    button.onclick();
    assert.equal(ids.demo['aria-pressed'],'false');
    assert.equal(button['aria-pressed'],'true');
    assert.equal(states.filter(b=>b['aria-pressed']==='true').length,1);
  }
  for(const button of scales) {
    button.onclick();
    assert.equal(env.document.body.classList.native,button.dataset.scale==='1');
  }
});

test('each pose animates on the pixel grid with a small sprite palette',()=>{
  const {env} = load();
  const colors = new Set();
  for(const pose of ['idle','working','waiting','done','limit','offline','boot']) {
    const frames = new Set();
    for(let t=0;t<16;t++) {
      const sprite = [];
      env.paintPet((x,y,w,h,c)=>{
        colors.add(c);
        assert.ok(x>=-30 && x+w<=30 && y>=-88 && y+h<=0);
        sprite.push([x,y,w,h,c]);
      },pose==='boot'?'done':pose,t,true);
      frames.add(JSON.stringify(sprite));
      const view = env.getView(pose,[null,[0,100],[80,null]][t%3]);
      env.drawPanel((x,y,w,h,c)=>{
        assert.ok([x,y,w,h].every(Number.isInteger));
        assert.ok(w>=0 && h>=0 && /^#[0-9a-f]{6}$/i.test(c));
      },view,t,'23:59');
    }
    assert.ok(frames.size>1,pose);
  }
  assert.ok(colors.size<=15);
});

test('Find my TV shows progress, allows cancellation and connects on retry', async()=>{
  const {env, ids, tvPoll} = load(true);
  await new Promise(resolve=>setImmediate(resolve));
  const address = '192.168.10.8';
  const reply = data => ({ok:true, json:async()=>data});
  const sent = [];
  let finish;
  env.fetch = async (url, opts)=>{
    assert.equal(url, '/tv');
    if (!opts.body) return reply({searching:true,progress:'Checking the local network'});
    const request = JSON.parse(opts.body);
    assert.equal(request.address, undefined);
    sent.push(request.action);
    if (request.action === 'cancelFind') {
      finish(reply({cancelled:true}));
      return reply({});
    }
    if (sent.length === 1) return new Promise(resolve=>{finish=resolve;});
    if (sent.length === 3) return {ok:false,json:async()=>({error:'No TV found'})};
    return reply({address,theme:3,brightness:45,files:[]});
  };
  const pending = ids.tvFind.onclick();
  assert.equal(ids.tvSearching.hidden,false);
  assert.equal(ids.connectButton.disabled,true);
  await tvPoll();
  assert.equal(ids.searchProgress.textContent,'Checking the local network');
  await ids.cancelFind.onclick();
  await pending;
  assert.equal(ids.tvSearching.hidden,true);
  assert.equal(ids.tvAddress.disabled,false);
  assert.equal(ids.tvMessage.textContent,'Search cancelled.');
  await ids.tvFind.onclick();
  assert.equal(ids.tvMessage.textContent,'No TV found');
  assert.equal(ids.connectButton.disabled,false);
  await ids.tvFind.onclick();
  assert.equal(ids.tvControls.hidden,false);
  assert.equal(ids.tvAddress.value,address);
  assert.equal(ids.tvLevel.textContent,'45%');
  assert.deepEqual(sent,['find','cancelFind','find','find']);
});

test('unified controls connect and follow directly, scan and confirm changes', async()=>{
  const {env, ids} = load(true);
  await new Promise(resolve=>setImmediate(resolve));
  const sent = [];
  let tv = {};
  const event = {preventDefault(){}};
  for (const id of ['tvTab','activityTab','tvPrepare','tvPoses']) assert.equal(ids[id],undefined);
  ids.tvAddress.value = '192.168.10.8';
  env.fetch = async (url, opts)=>{
    assert.equal(url,'/tv');
    const {action,address,value} = JSON.parse(opts.body);
    assert.equal(address,ids.tvAddress.value);
    sent.push([action,value]);
    if (action === 'connect') tv = {address, theme:3, brightness:32, files:['purr.gif'], usage:'all'};
    if (action === 'usage') tv = {...tv, usage:value};
    if (action === 'follow' || action === 'stop') tv = {...tv, follow:action==='follow'};
    if (action === 'scan') return {ok:true,json:async()=>({networks:[{ssid:'<Home>',signal:70}]})};
    if (action === 'join') return {ok:true,json:async()=>({acknowledged:true})};
    return {ok:true,json:async()=>tv};
  };
  assert.equal(ids.tvControls.hidden,true);
  await ids.tvConnect.onsubmit(event);
  assert.equal(ids.tvControls.hidden,false);
  assert.equal(ids.tvLevel.textContent,'32%');
  assert.equal(ids.tvFiles.value,'purr.gif');
  assert.equal(ids.tvUsage.value,'all');
  assert.match(ids.usageHint.textContent,/nine/);
  for (const [value,hint] of [['off',/^$/],['idle',/two small/]]) {
    ids.tvUsage.value = value;
    await ids.tvUsage.onchange();
    assert.equal(ids.tvUsage.value,value);
    assert.match(ids.usageHint.textContent,hint);
  }
  await ids.tvFollow.onclick();
  assert.equal(ids.tvShow.disabled,true);
  await ids.tvFollow.onclick();
  await ids.tvShow.onclick();
  await ids.wifiScan.onclick();
  assert.equal(ids.networks.items[1].value,'<Home>');
  ids.networks.value = '<Home>';
  ids.networks.onchange();
  assert.equal(ids.ssid.value,'<Home>');
  ids.tvReset.onclick();
  assert.equal(ids.actionDialog.open,true);
  ids.resetWord.value = 'no';
  ids.confirmForm.onsubmit(event);
  ids.cancelAction.onclick();
  ids.tvReboot.onclick();
  ids.cancelAction.onclick();
  ids.wifiPassword.value = 'a&b 7';
  ids.joinForm.onsubmit(event);
  assert.equal(ids.actionDialog.open,true);
  assert.deepEqual(sent, [['connect',undefined],['usage','off'],['usage','idle'],['follow',undefined],
    ['stop',undefined],['show','purr.gif'],['scan',undefined]]);
  await ids.confirmForm.onsubmit(event);
  assert.equal(ids.wifiPassword.value,'');
  assert.equal(ids.tvControls.hidden,true);
  assert.deepEqual(sent.at(-1),['join',{confirm:'JOIN',ssid:'<Home>',password:'a&b 7',open:false}]);
});

test('user integration is opt-in and usage preview distinguishes sample data', async()=>{
  const {ids,actions,responses,poll} = load(true);
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(actions,[]);
  assert.equal(ids.integrationButton.textContent,'Enable Claude integration');
  assert.equal(ids.usagePreview.href,'/sample.gif');
  await ids.integrationButton.onclick();
  assert.equal(ids.integrationButton.textContent,'Disable Claude integration');
  responses.push({pose:'idle',event:'Stop',limits:{five_hour:{percent:0}}});
  await poll();
  assert.equal(ids.usagePreview.href,'/usage.gif');
  await ids.integrationButton.onclick();
  assert.deepEqual(actions,['enable','disable']);
  assert.match(ids.integrationNote.textContent,/Playground only/);
});
