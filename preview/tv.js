// Only the local helper talks to the TV. No device requests from the offline demo.
function mountTV() {
  const el = id => document.getElementById(id);
  const files = el('tvFiles'), brightness = el('tvBrightness');
  const dialog = el('actionDialog'), network = el('networks'), password = el('wifiPassword');
  let info = {}, busy = false, revision = 0, pending = null;

  function note(text, error = false, wifi = false) {
    const message = el(wifi ? 'wifiMessage' : 'tvMessage');
    message.textContent = text;
    message.classList.toggle('error', error);
  }
  function level() {
    el('tvLevel').textContent = brightness.value + '%';
    brightness.style.setProperty('--pct', ((brightness.value - 11) / 89 * 100) + '%');
  }
  function clearPassword() {
    password.value = '';
    el('wifiOpen').checked = false;
    password.disabled = false;
    password.required = true;
  }
  function clearNetwork() {
    network.replaceChildren(new Option('Scan to find nearby networks', ''));
    network.disabled = true;
    el('ssid').value = '';
    clearPassword();
    note('', false, true);
  }
  function searching(active, progress) {
    el('tvFind').hidden = active;
    el('tvSearching').hidden = !active;
    el('tvAddress').disabled = active;
    if (!active) el('cancelFind').disabled = false;
    el('searchProgress').textContent = el('cancelFind').disabled
      ? 'Stopping search…' : progress || 'Looking for your TV…';
    disableControls(active);
  }
  function render(next, reset = false) {
    const old = info;
    info = next;
    const connected = !!info.address;
    if (old.address !== info.address) {
      clearNetwork();
      note('');
      if (dialog.open) dialog.close();
      el('devicePanel').open = false;
    }
    const source = el('source');
    source.textContent = info.warning ? 'TV unavailable' : !connected ? 'TV disconnected'
      : info.follow ? 'Following Claude' : 'TV connected';
    source.classList.toggle('online', connected && !info.warning);
    el('tvConnect').hidden = el('setupWifi').hidden = connected;
    for (const id of ['tvDisconnect','tvControls','wifiControls','devicePanel']) {
      el(id).hidden = !connected;
    }
    if (!connected) return;
    const base = 'http://' + info.address;
    el('tvSettings').href = base + '/settings.html';
    el('tvSettings').textContent = info.address + ' ↗';
    el('stockNetwork').href = base + '/network.html';
    el('tvDetails').textContent = [info.version, info.free == null ? '' :
      Math.floor(info.free / 1024) + ' KB free'].filter(Boolean).join(' · ');
    const changed = reset || old.address !== info.address;
    if (changed || info.brightness !== old.brightness) {
      brightness.value = info.brightness ?? 50;
      level();
      if (info.brightness == null) el('tvLevel').textContent = '—';
      else if (info.brightness < 11) el('tvLevel').textContent = info.brightness + '%';
    }
    if (changed || info.delay !== old.delay) el('wifiDelay').value = info.delay ?? '';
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
    el('tvUsage').value = info.usage;
    el('usageHint').textContent = info.usage === 'off' ? '' :
      `Stores up to ${info.usage === 'idle' ? 'two small GIFs on the TV (about 85 KB)' : 'nine small GIFs on the TV (about 390 KB)'}. `
      + 'Numbers update in 5% steps, at most every two minutes.';
    el('tvFollow').disabled = !info.follow && (!album || info.autoplay);
    el('tvFollow').textContent = info.follow ? 'Stop following' : 'Follow Claude';
    el('tvFollow').classList.toggle('following', !!info.follow);
    el('tvHint').textContent = info.albumError ? info.albumError
      : info.follow ? info.usageStatus || 'Your TV follows Claude while the helper runs.'
      : !album ? 'Switch to Photo Album to follow Claude.'
      : !info.ready ? 'Checks the album and adds any missing GIFs (up to 195 KB).' : '';
    const issue = info.warning || (info.usage !== 'off' && info.usageError);
    if (info.progress || issue) note(info.progress || issue, !info.progress);
    else if (old.warning || old.usageError || old.progress) note('');
  }

  async function poll() {
    const at = revision;
    try {
      const response = await fetch('/tv', {cache:'no-store', signal:AbortSignal.timeout(3000)});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (at === revision && data.searching) {
        if (info.address) render({});
        searching(true, data.progress);
      } else if (at === revision && (!busy || data.progress)) {
        if (!busy && !el('tvSearching').hidden) searching(false);
        render(data);
      }
    } catch {
      if (!busy) {
        note('Helper unavailable. Check its console.', true);
        el('source').textContent = 'Helper offline';
        el('source').classList.toggle('online', false);
      }
    }
    setTimeout(poll, 1500);
  }

  function showNetworks(rows) {
    network.replaceChildren(new Option(rows.length ? 'Select a network' : 'No networks found', ''),
      ...rows.map(({ssid,signal}) => new Option(ssid + (signal == null ? '' : ' · '+signal+'%'), ssid)));
    network.disabled = !rows.length;
    note(rows.length ? '' : 'No networks found. You can enter the name manually.', false, true);
  }

  function disableControls(disabled) {
    for (const id of ['tvFind','connectButton','tvHotspot','tvDisconnect','tvControls','deviceControls','wifiControls']) {
      el(id).disabled = disabled;
    }
  }

  async function command(action, value) {
    if (busy) return;
    busy = true;
    revision++;
    disableControls(true);
    const wifi = ['scan','join','delay'].includes(action);
    const rebooting = ['join','reboot','reset'].includes(action);
    const address = action === 'connect' ? el('tvAddress').value : info.address;
    if (action === 'find') {
      searching(true);
      note('');
    } else {
      note(action === 'scan' ? 'Scanning from the TV…' : 'Contacting SmallTV…', false, wifi);
    }
    try {
      const response = await fetch('/tv', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action, address, value})
      });
      const data = await response.json();
      if (!response.ok) {
        if (info.progress) info = {...info, progress:null};
        note(data.error || 'Check the TV address and try again.', true, wifi);
        return;
      }
      if (action === 'find') {
        if (data.cancelled) {
          note('Search cancelled.');
          return;
        }
        el('tvAddress').value = data.address;
      }
      if (action === 'scan') {
        showNetworks(data.networks);
        return;
      }
      if (rebooting) {
        render({});
        el('tvAddress').value = action === 'reboot' ? address : '';
        el('networkPanel').open = action === 'reset';
        const instructions = {
          join:'Join the new Wi-Fi on this computer and choose Find my TV again.',
          reboot:'Wait for the TV to restart, then reconnect.',
          reset:'After reset, join GIFTV and set up Wi-Fi again.'
        };
        note((data.acknowledged ? 'Request sent. ' : 'No confirmation. Check the TV before retrying. ')
          + instructions[action], !data.acknowledged);
        return;
      }
      render(data, ['connect','refresh','brightness'].includes(action));
      if (['find','connect'].includes(action) && data.address === '192.168.4.1') el('networkPanel').open = true;
      const result = {
        usage:'', follow:'', stop:'', refresh:'', connect:'', disconnect:'Disconnected. TV playback continues.',
        show:'Sent ' + value + ' to the TV.',
        delay:data.delay === value ? 'Startup delay updated.' : 'Delay requested. Check TV settings.',
        brightness:data.brightness === value ? '' : 'Brightness requested. Check the TV.',
        album:data.theme === 3 ? '' : 'Theme requested. Try Refresh.'
      };
      if (!data.warning || wifi) note(result[action] || '', false, wifi);
    } catch {
      note(rebooting ? 'No confirmation. Check the TV before retrying.' :
        'Cannot reach the helper. Check its console.', true, wifi);
    } finally {
      revision++;
      busy = false;
      if (action === 'find') searching(false);
      else disableControls(false);
    }
  }

  function ask(action) {
    if (busy || !info.address) return;
    const reset = action === 'reset', joining = action === 'join';
    pending = {action, address:info.address};
    el('actionTitle').textContent = reset ? 'Factory reset this TV?' : joining ? 'Change Wi-Fi?' : 'Reboot this TV?';
    el('actionText').textContent = 'SmallTV at ' + info.address + '. ' + (reset
      ? 'This restores factory settings. You may lose saved Wi-Fi and pictures. This cannot be undone.'
      : joining ? 'Save “' + el('ssid').value + '” and restart the TV. Its IP address may change.'
      : 'The TV will briefly disconnect. Reconnect and start following again after it restarts.');
    el('resetLabel').hidden = !reset;
    el('resetWord').value = '';
    el('resetWord').required = reset;
    el('confirmAction').textContent = reset ? 'Factory reset' : joining ? 'Save and restart' : 'Reboot TV';
    el('confirmAction').classList.toggle('danger', reset);
    dialog.showModal();
  }
  dialog.onclose = () => {
    if (pending?.action === 'join') clearPassword();
    pending = null;
    el('resetWord').value = '';
  };
  el('cancelAction').onclick = () => dialog.close();
  el('confirmForm').onsubmit = event => {
    event.preventDefault();
    if (!pending || pending.address !== info.address) return;
    const {action} = pending;
    if (action === 'reset' && el('resetWord').value !== 'RESET') return;
    let value = action.toUpperCase();
    if (action === 'join') {
      value = {confirm:'JOIN', ssid:el('ssid').value, password:password.value, open:el('wifiOpen').checked};
      clearPassword();
    }
    pending = null;
    dialog.close();
    return command(action, value);
  };

  el('tvFind').onclick = () => command('find');
  el('cancelFind').onclick = async () => {
    el('cancelFind').disabled = true;
    searching(true);
    try {
      const response = await fetch('/tv', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action:'cancelFind'})
      });
      if (!response.ok) throw Error();
    } catch {
      note('Cannot cancel the search. Check the helper.', true);
      el('cancelFind').disabled = false;
    }
  };
  el('tvConnect').onsubmit = event => { event.preventDefault(); return command('connect'); };
  el('tvHotspot').onclick = () => {
    el('tvAddress').value = '192.168.4.1';
    return command('connect');
  };
  el('wifiScan').onclick = () => command('scan');
  network.onchange = () => { el('ssid').value = network.value; clearPassword(); };
  el('ssid').oninput = () => { network.value = ''; clearPassword(); };
  el('wifiOpen').onchange = () => {
    password.value = '';
    password.disabled = el('wifiOpen').checked;
    password.required = !password.disabled;
  };
  el('networkPanel').ontoggle = () => { if (!el('networkPanel').open) clearPassword(); };
  el('joinForm').onsubmit = event => { event.preventDefault(); ask('join'); };
  el('delayApply').onclick = () => {
    const delay = el('wifiDelay');
    if (!delay.value || !delay.checkValidity()) return note('Enter a delay from 0 to 999 seconds.', true, true);
    return command('delay', Number(delay.value));
  };
  el('tvReset').onclick = () => ask('reset');
  el('tvReboot').onclick = () => ask('reboot');
  brightness.oninput = level;
  el('tvApply').onclick = () => command('brightness', Number(brightness.value));
  el('tvShow').onclick = () => command('show', files.value);
  el('tvUsage').onchange = () => command('usage', el('tvUsage').value);
  el('tvFollow').onclick = () => command(info.follow ? 'stop' : 'follow');
  for (const action of ['Refresh','Disconnect','Album']) {
    el('tv' + action).onclick = () => command(action.toLowerCase());
  }
  el('source').textContent = 'Checking TV…';
  poll();
}

if (document.body.classList.contains('live')) mountTV();
