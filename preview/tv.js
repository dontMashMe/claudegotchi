// Only the local helper talks to the TV. No device requests from the offline demo.
function mountTV() {
  const el = id => document.getElementById(id);
  const panel = el('tvPanel'), form = el('tvConnect'), controls = el('tvControls');
  const files = el('tvFiles'), brightness = el('tvBrightness'), message = el('tvMessage');
  let info = {}, busy = false, timer, revision = 0;

  function tab(tv) {
    panel.hidden = !tv;
    el('activityPanel').hidden = tv;
    el('activityTab').setAttribute('aria-pressed', !tv);
    el('tvTab').setAttribute('aria-pressed', tv);
    if (tv) poll();
    else clearTimeout(timer);
  }
  el('activityTab').onclick = () => tab(false);
  el('tvTab').onclick = () => tab(true);

  function note(text, error = false) {
    message.textContent = text;
    message.classList.toggle('error', error);
  }
  function level() {
    el('tvLevel').textContent = brightness.value + '%';
    brightness.style.setProperty('--pct', ((brightness.value - 11) / 89 * 100) + '%');
  }
  function poses() {
    if (el('tvPoses').children.length) return;
    const labels = {idle:'Nap', working:'Work', waiting:'Wait', done:'Done', offline:'Offline'};
    for (const [pose, file] of Object.entries(info.loops)) {
      const button = document.createElement('button');
      const icon = document.createElement('canvas');
      icon.width = 52;
      icon.height = 43;
      const ctx = icon.getContext('2d');
      paintPet((x,y,w,h,color) => {
        ctx.fillStyle = color;
        ctx.fillRect(x+26,y+42,w,h);
      }, pose, pose === 'done' ? 3 : 1, false);
      button.append(icon, labels[pose]);
      button.dataset.file = file;
      button.onclick = () => command('show', file);
      el('tvPoses').append(button);
    }
  }
  function render(next, reset = false) {
    const changed = reset || info.address !== next.address;
    const old = info;
    info = next;
    form.hidden = !!info.address;
    controls.hidden = !info.address;
    if (!info.address) return;
    poses();
    const settings = el('tvSettings');
    settings.href = 'http://' + info.address + '/settings.html';
    settings.textContent = info.address + ' ↗';
    el('tvDetails').textContent = [info.version, info.free == null ? '' :
      Math.floor(info.free / 1024) + ' KB free'].filter(Boolean).join(' · ');
    if (changed || info.brightness !== old.brightness) {
      brightness.value = info.brightness ?? 50;
      level();
      if (info.brightness == null) el('tvLevel').textContent = 'Set to 50%';
      else if (info.brightness < 11) el('tvLevel').textContent = info.brightness + '%';
    }
    const album = info.theme === 3;
    el('tvAlbum').hidden = album;
    el('tvRotation').hidden = !info.autoplay;
    const names = info.files || [];
    if (changed || JSON.stringify(names) !== JSON.stringify(old.files)) {
      files.replaceChildren(...names.map(name => new Option(name, name)));
      if (names.includes(info.selected)) files.value = info.selected;
      else if (names.includes('purr.gif')) files.value = 'purr.gif';
    }
    el('tvShow').disabled = !album || !names.length || info.follow;
    el('tvPrepare').hidden = !!info.ready;
    el('usageOption').hidden = !info.ready;
    el('tvUsage').checked = !!info.usage;
    el('usageHint').hidden = !info.ready || !info.usage;
    el('tvFollow').hidden = !info.ready;
    el('tvFollow').disabled = !info.follow && (!album || info.autoplay);
    el('tvFollow').textContent = info.follow ? 'Stop following' : 'Follow Claude';
    for (const btn of el('tvPoses').children) {
      btn.disabled = !album || !info.ready || info.follow;
      btn.setAttribute('aria-pressed', (info.selected || info.last) === btn.dataset.file);
    }
    el('tvHint').textContent = !info.ready ? 'Uploads missing GIFs and verifies all five. About 195 KB in total.'
      : info.follow ? 'Following local Code sessions while the helper runs.'
      : !album ? 'Choose Use album to show the cat.' : 'Tap a cat to test it on the TV.';
    if (info.progress || info.warning || info.follow) {
      const issue = info.warning || (info.usage && info.usageError);
      note(info.progress || issue || info.usageStatus ||
        (info.last ? 'Last sent · ' + info.last : 'Waiting for first update…'), !!issue);
    }
  }
  async function poll() {
    clearTimeout(timer);
    const at = revision;
    try {
      const response = await fetch('/tv', {cache:'no-store', signal:AbortSignal.timeout(3000)});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (at === revision && (!busy || data.progress)) render(data);
    } catch {
      if (!busy) note('Helper unavailable. Check its console.', true);
    }
    clearTimeout(timer);
    if (!panel.hidden) timer = setTimeout(poll, 1200);
  }
  async function command(action, value) {
    if (busy) return;
    busy = true;
    revision++;
    controls.disabled = form.querySelector('button').disabled = true;
    note(action === 'prepare' ? 'Checking the album…' : 'Contacting SmallTV…');
    try {
      const address = action === 'connect' ? el('tvAddress').value : info.address;
      const response = await fetch('/tv', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action, address, value})
      });
      const data = await response.json();
      if (!response.ok) {
        note(data.error || 'Check the TV address and try again.', true);
        return;
      }
      const result = {
        connect:'Connected to SmallTV.', disconnect:'Disconnected. TV playback continues.',
        usage:value ? 'Usage enabled for automatic following.' : 'Usage display off.',
        refresh:'Album refreshed.', prepare:'All five animations verified.',
        stop:'Following stopped. TV playback continues.', show:'Sent ' + value + ' to the TV.',
        brightness:data.brightness === value ? 'Brightness updated.' : 'Brightness requested. Check the TV.',
        album:data.theme === 3 ? 'Photo Album active.' : 'Theme requested. Try Refresh.'
      };
      note(result[action] || '');
      render(data, ['connect','refresh','brightness'].includes(action));
    } catch {
      note('Cannot reach the helper. Check its console.', true);
    } finally {
      revision++;
      busy = false;
      controls.disabled = form.querySelector('button').disabled = false;
    }
  }

  form.onsubmit = event => { event.preventDefault(); command('connect'); };
  brightness.oninput = level;
  el('tvApply').onclick = () => command('brightness', Number(brightness.value));
  el('tvShow').onclick = () => command('show', files.value);
  el('tvUsage').onchange = () => command('usage', el('tvUsage').checked);
  el('tvFollow').onclick = () => command(info.follow ? 'stop' : 'follow');
  for (const action of ['Refresh','Disconnect','Prepare','Album']) {
    el('tv' + action).onclick = () => command(action.toLowerCase());
  }
}

if (document.body.classList.contains('live')) mountTV();
