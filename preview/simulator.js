const tour = [
  ['boot',20], ['idle',32], ['working',40], ['waiting',32],
  ['working',24], ['done',24], ['idle',24], ['offline',24]
];

function createSimulator() {
  let activity = 'working', tick = 0, index = -1;
  return {
    get activity() { return activity; },
    get tick() { return tick; },
    get playing() { return index >= 0; },
    select(next) {
      index = -1;
      activity = next;
      tick = 0;
    },
    toggleDemo() {
      if (this.playing) {
        index = -1;
      } else {
        index = 0;
        activity = tour[0][0];
        tick = 0;
      }
    },
    advance(live = false) {
      tick++;
      if (live) return;
      if (this.playing) {
        if (tick >= tour[index][1]) {
          index = (index+1) % tour.length;
          activity = tour[index][0];
          tick = 0;
        }
      } else if ((activity === 'boot' && tick >= 20) || (activity === 'done' && tick >= 24)) {
        this.select('idle');
      }
    }
  };
}

function mountPreview() {
  const byId = id => document.getElementById(id);
  const sim = createSimulator();
  const live = document.body.classList.contains('live');
  const states = document.querySelectorAll('[data-state]');
  const scales = document.querySelectorAll('[data-scale]');
  const cases = document.querySelectorAll('[data-case]');
  const canvas = byId('screen');
  const ctx = canvas.getContext('2d', {alpha:false});
  const pause = byId('pause'), demo = byId('demo'), usage = byId('usage');
  const sliders = [byId('session'),byId('week')];
  let liveValues = [null,null];
  let integrated = false;
  async function integration(action) {
    const button = byId('integrationButton'), note = byId('integrationNote');
    button.disabled = true;
    try {
      const options = action ? {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action})
      } : {cache:'no-store'};
      const response = await fetch('/integration', options);
      const data = await response.json();
      if (!response.ok) throw Error(data.error || 'Check the Claude plugin folder.');
      integrated = data.enabled;
      button.textContent = integrated ? 'Disable Claude integration' : 'Enable Claude integration';
      button.onclick = () => integration(integrated ? 'disable' : 'enable');
      note.classList.toggle('error', false);
      const scope = integrated
        ? 'User plugin installed. Open a new local Code session in any project.'
        : 'Playground only. Enabling installs a user plugin for activity and usage across all local Code projects.';
      note.textContent = action === 'disable' ? 'User plugin removed. Restart open Code sessions. ' + scope : scope;
    } catch (error) {
      button.textContent = 'Check integration again';
      button.onclick = () => integration();
      note.classList.toggle('error', true);
      note.textContent = error.message || 'Check the local helper.';
    } finally {
      button.disabled = false;
    }
  }
  function displayValues() {
    if (live) return liveValues;
    return usage.checked ? sliders.map(input=>Number(input.value)) : null;
  }
  let paused = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let clock;
  function box(x,y,w,h,color) {
    ctx.fillStyle = color;
    ctx.fillRect(x,y,w,h);
  }
  function draw() {
    if (!paused || !clock) {
      const now = new Date();
      clock = [now.getHours(),now.getMinutes()].map(n=>String(n).padStart(2,'0')).join(':');
    }
    drawPanel(box, getView(sim.activity,displayValues()),sim.tick,clock);
  }
  function sync() {
    sliders.forEach(input=>{
      input.disabled = !usage.checked;
      const n = Number(input.value);
      input.style.setProperty('--pct',(usage.checked?n:0)+'%');
      byId(input.id+'Value').value = usage.checked ? n+'%' : '—';
    });
    const view = getView(sim.activity,displayValues());
    const description = [titles[view.pose]];
    if (sim.activity !== 'boot') view.values.forEach((value,i)=>{
      if (value != null) description.push((i?'Weekly ':'5-hour session ')+value+'%');
    });
    canvas.setAttribute('aria-label',description.join(', '));
    byId('status').textContent = titles[view.pose];
    states.forEach(btn=>btn.setAttribute('aria-pressed', btn.dataset.state===sim.activity));
    demo.setAttribute('aria-pressed',sim.playing);
    byId('demoText').textContent = sim.playing ? 'Stop demo' : 'Play demo';
    pause.classList.toggle('paused',paused);
    pause.title = paused ? 'Resume animation' : 'Pause animation';
    pause.setAttribute('aria-label',pause.title);
    draw();
  }
  states.forEach(btn=>btn.onclick=()=>{
    sim.select(btn.dataset.state);
    sync();
  });
  scales.forEach(btn=>btn.onclick=()=>{
    document.body.classList.toggle('native',btn.dataset.scale==='1');
    scales.forEach(b=>b.setAttribute('aria-pressed',b===btn));
  });
  cases.forEach(btn=>btn.onclick=()=>{
    byId('device').classList.toggle('ivory',btn.dataset.case==='ivory');
    cases.forEach(b=>b.setAttribute('aria-pressed',b===btn));
  });
  pause.onclick = ()=>{ paused = !paused; sync(); };
  demo.onclick = ()=>{
    sim.toggleDemo();
    if (sim.playing) paused = false;
    sync();
  };
  usage.onchange = sync;
  sliders.forEach(input=>input.oninput=sync);
  if (live) {
    usage.checked = false;
    byId('source').textContent = 'Local hooks';
    sim.select('idle');
    integration();
    followHooks();
  }
  function showUsage(limits,measured,pose,event) {
    const values = ['five_hour','seven_day'].map(key=>{
      const window = limits?.[key];
      const percent = window?.percent ?? null;
      byId(key).textContent = percent == null ? '—' : percent+'%';
      const bar = byId(key+'Bar');
      bar.hidden = percent == null;
      if (percent != null) bar.value = percent;
      byId(key+'Reset').textContent = window?.reset
        ? 'Resets '+new Date(window.reset*1000).toLocaleString(undefined,
          {weekday:'short',hour:'numeric',minute:'2-digit'}) : '';
      return percent;
    });
    const available = values.some(n=>n!=null);
    const link = byId('usagePreview');
    link.href = available ? '/usage.gif' : '/sample.gif';
    link.textContent = available ? 'Usage GIF ↗' : 'Sample GIF ↗';
    let note = integrated ? 'Open a new local Code session and send a prompt.'
      : 'Open a new local Code session in Playground and send a prompt.';
    if (available) note = measured
      ? 'Last reported by Claude Code '+new Date(measured*1000).toLocaleString(undefined,
        {weekday:'short',hour:'numeric',minute:'2-digit'})+'. Times use your local clock.'
      : 'Reported by Claude Code. Reset times use your local clock.';
    else if (pose === 'offline') note = 'No current usage while offline.';
    else if (limits != null) note = 'Claude Code reported no active usage windows.';
    else if (event) note = 'Waiting for usage. After a reply, check /plugin for claudegotchi-usage.';
    byId('usageNote').textContent = note;
    const changed = values.some((v,i)=>v!==liveValues[i]);
    liveValues = values;
    return changed;
  }
  async function followHooks() {
    let pose = 'offline', event = null, message = 'Helper disconnected. Retrying…';
    let limits = null, measured = null;
    try {
      const response = await fetch('/activity', {cache:'no-store', signal:AbortSignal.timeout(2500)});
      if (!response.ok) throw new Error();
      const data = await response.json();
      pose = data.pose;
      event = data.event;
      limits = data.limits;
      measured = data.measured;
      if (!event) message = 'Listening for the first hook…';
      else if (data.stale) message = 'No new events for 10 minutes.';
      else if (event === 'SessionEnd') message = 'Session ended. Listening for a new one.';
      else if (event === 'Interrupt') message = 'Turn interrupted.';
      else if (event === 'StopFailure') message = 'Turn ended with an error.';
      else message = titles[pose];
    } catch {
      // The helper may be shutting down. Retry without inventing activity.
    }
    if (byId('connection').textContent !== message) byId('connection').textContent = message;
    byId('event').textContent = event || '—';
    const usageChanged = showUsage(limits,measured,pose,event);
    const poseChanged = pose !== sim.activity;
    if (poseChanged) sim.select(pose);
    if (poseChanged || usageChanged) sync();
    setTimeout(followHooks,500);
  }
  sync();
  setInterval(()=>{
    if (paused || document.hidden) return;
    const before = sim.activity;
    sim.advance(live);
    if (sim.activity !== before) sync();
    else draw();
  },125);
}

mountPreview();
