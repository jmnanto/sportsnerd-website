import {spawn} from 'node:child_process';
import {mkdtemp, readFile, writeFile, rm, mkdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import assert from 'node:assert/strict';

const [chrome, port] = process.argv.slice(2);
const profile = await mkdtemp(join(tmpdir(), 'sportsnerd-review-'));
const origin = 'http://127.0.0.1:' + port;
const browser = spawn(chrome, ['--headless=new', '--disable-background-networking', '--no-first-run',
  '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank'], {stdio: 'ignore', windowsHide: true});
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
let socket;
try {
  const address = join(profile, 'DevToolsActivePort');
  let debug;
  for (let i = 0; i < 100 && !debug; i++) {
    try { debug = (await readFile(address, 'utf8')).split(/\r?\n/)[0]; }
    catch { await pause(100); }
  }
  const tabs = await (await fetch('http://127.0.0.1:' + debug + '/json')).json();
  socket = new WebSocket(tabs.find(t => t.type === 'page').webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {socket.onopen = resolve; socket.onerror = reject;});
  const pending = new Map();
  let seq = 0, requests = 0;
  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++seq;
    pending.set(id, {resolve, reject});
    socket.send(JSON.stringify({id, method, params}));
  });
  socket.onmessage = ({data}) => {
    const msg = JSON.parse(data);
    if (msg.method === 'Network.requestWillBeSent') requests++;
    if (!pending.has(msg.id)) return;
    const {resolve, reject} = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(Error(msg.error.message));
    else resolve(msg.result);
  };
  const evaluate = async expression => {
    const response = await call('Runtime.evaluate', {expression, returnByValue: true});
    if (response.exceptionDetails) throw Error(response.exceptionDetails.exception.description);
    return response.result.value;
  };
  const preview = process.env.RESEARCH_PREVIEW;
  if (preview) await mkdir(preview, {recursive: true});
  await call('Page.enable');
  await call('Network.enable');
  await call('Network.setBlockedURLs', {urls: ['https://*']});
  const projection = JSON.parse(await readFile(join(process.env.RESEARCH_DIST || 'dist', 'assets/team-research.json'), 'utf8'));
  const examples = new Set(['football-byu', 'basketball-byu', 'football-tennessee', 'football-mississippi-state',
    'football-notre-dame', 'basketball-north-carolina', 'basketball-utah', 'basketball-oregon']);
  for (const team of projection.teams) {
    const {sport, slug} = team;
    const id = sport + '-' + slug;
    const example = examples.has(id);
    if (!example && !process.env.RESEARCH_ALL) continue;
    const path = 'college-' + sport + '/teams/' + slug + '/' +
      (id === 'basketball-byu' ? 'season-comparisons/' : '');
    const widths = example ? [320, 390, 768, 1024, 1440] : [320, 1440];
    for (const width of widths) {
      await call('Emulation.setDeviceMetricsOverride', {width, height: 900, deviceScaleFactor: 1, mobile: false});
      await call('Page.navigate', {url: origin + '/' + path});
      for (let i = 0; i < 100; i++) {
        if (await evaluate('document.readyState === "complete" && !!document.querySelector(".season-bar")')) break;
        await pause(50);
      }
      await pause(30);
      const dims = await evaluate('({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,rows:document.querySelectorAll(".season-bar").length,broken:[...document.images].filter(i=>!i.naturalWidth).length,ms:performance.getEntriesByType("navigation")[0].loadEventEnd})');
      assert.ok(dims.width <= width);
      assert.equal(dims.broken, 0);
      assert.equal(dims.rows, Math.min(5, team.seasons.filter(s => s.status === 'complete').length), id);
      assert.equal(await evaluate('document.querySelectorAll(".note-grid article").length'), team.notes.length);
      if (preview && example) {
        const viewport = await call('Page.captureScreenshot', {format: 'png', captureBeyondViewport: false});
        await writeFile(join(preview, id + '-' + width + '-viewport.png'), Buffer.from(viewport.data, 'base64'));
        const image = await call('Page.captureScreenshot', {format: 'png', captureBeyondViewport: true,
          clip: {x: 0, y: 0, width, height: dims.height, scale: 1}});
        await writeFile(join(preview, id + '-' + width + '.png'), Buffer.from(image.data, 'base64'));
      }
      const before = requests;
      const result = await evaluate(`(() => {
        const get = id => document.getElementById(id);
        const set = (id, value) => {get(id).value = value; get(id).dispatchEvent(new Event('change'));};
        const data = JSON.parse(get('season-totals').textContent), complete = data.filter(r=>r[4]==='complete');
        const durations = [];
        const nav = document.querySelector('.sn-secondary nav');
        const menu = document.querySelector('.team-menu summary');
        if (menu.offsetHeight) {
          if (nav.offsetHeight) throw Error('Mobile navigation starts open');
          menu.click();
          if (!nav.offsetHeight) throw Error('Missing menu');
          menu.click();
        }
        const notes = document.querySelectorAll('.note-grid article');
        if (complete.length && get('explore-summary').querySelectorAll('dd').length !== 6) throw Error('Missing metrics');
        if ([...notes].some(note => !note.offsetHeight)) throw Error('Hidden note');
        for (const control of document.querySelectorAll('select, .nav-download, .team-dashboard summary')) {
          if (control.offsetHeight && control.offsetHeight < 44) throw Error('Small control');
        }
        for (const control of document.querySelectorAll('.team-dashboard summary')) {
          control.click();
          if (!control.parentElement.open) throw Error('Missing disclosure');
        }
        if (document.querySelectorAll('.season-history tbody tr').length !== data.length) throw Error('Incomplete history');
        if (document.documentElement.scrollWidth > document.documentElement.clientWidth) throw Error('Expanded overflow');
        for (const el of document.querySelectorAll('.note-value, .team-ledger dd, .matchboard .score, .season-bar strong')) {
          if (el.scrollWidth > el.clientWidth + 1) throw Error('Clipping ' + el.textContent);
        }
        if (document.querySelector('.nav-download').href !== document.querySelector('.store-badge').href) throw Error('Wrong campaign');
        if (document.querySelector('.nav-download').href.indexOf('ct=website-${sport}') < 0) throw Error('Wrong sport');
        for (const span of ['5','10','20','all']) {
          const rows = complete.slice(0,span==='all'?complete.length:Number(span));
          for (const metric of ['pct','record']) {
            const start = performance.now();
            set('span',span);set('metric',metric);
            const bars = [...document.querySelectorAll('.season-bar')];
            if (bars.length !== rows.length) throw Error('Wrong season count');
            const wins = rows.reduce((n,r)=>n+r[1],0), losses = rows.reduce((n,r)=>n+r[2],0), ties = rows.reduce((n,r)=>n+r[3],0);
            const metrics = [...get('explore-summary').querySelectorAll('dd')].map(e=>e.textContent);
            if (metrics[2] !== String(wins+losses+ties) || metrics[1] !== (100*(wins+ties/2)/(wins+losses+ties)).toFixed(1)+'%') throw Error('Bad summary');
            for (const [i,bar] of bars.entries()) {
              const [, w, l, t] = rows[i];
              const maximum = Math.max(...rows.map(row => row[1] + row[2] + row[3]));
              const expected = metric === 'pct' ? [100 * (w + t / 2) / (w + l + t)] : [w, l, t].map(n => n / maximum * 100);
              const track = bar.querySelector('.season-track');
              for (const [index, segment] of [...track.children].entries()) {
                if (Math.abs(segment.getBoundingClientRect().width - expected[index] * track.clientWidth / 100) > 1)
                  throw Error('Wrong chart scale');
              }
              if (bar.firstChild.textContent !== rows[i][0]) throw Error('Ordering');
              if (metric==='pct' && !bar.lastChild.textContent.endsWith('%')) throw Error('Missing percentage');
            }
            if (document.documentElement.scrollWidth>document.documentElement.clientWidth) throw Error('Overflow');
            durations.push(performance.now()-start);
          }
        }
        set('span','custom');set('start',data[0][0]);
        if (get('explore-chart').children.length) throw Error('Incomplete season counted');
        set('start',complete[1][0]);set('end',complete[0][0]);
        if (document.querySelectorAll('.season-bar').length!==2) throw Error('Wrong custom range');
        get('span').focus();
        return {durations,focus:document.activeElement.id};
      })()`);
      assert.equal(result.focus, 'span');
      assert.equal(requests, before);
      console.log(JSON.stringify({id, width, load: dims.ms, chart: result.durations}));
    }
    if (!example) continue;
    await call('Emulation.setDeviceMetricsOverride', {width: 390, height: 900, deviceScaleFactor: 1, mobile: false});
    await call('Emulation.setScriptExecutionDisabled', {value: true});
    await call('Page.navigate', {url: origin + '/' + path + '?static'});
    await pause(300);
    const body = await call('DOM.getDocument');
    const tables = await call('DOM.querySelectorAll', {nodeId: body.root.nodeId, selector: '#season-explorer tbody tr, .season-history tbody tr'});
    assert.ok(tables.nodeIds.length > 10);
    const history = await call('DOM.querySelectorAll', {nodeId: body.root.nodeId, selector: '.season-history tbody tr'});
    assert.equal(history.nodeIds.length, team.seasons.length);
    const menu = await call('DOM.querySelector', {nodeId: body.root.nodeId, selector: '.team-menu summary'});
    assert.ok(menu.nodeId);
    for (const selector of ['.team-menu summary', '.season-history summary', '.more-research summary']) {
      const {nodeId} = await call('DOM.querySelector', {nodeId: body.root.nodeId, selector});
      await call('DOM.scrollIntoViewIfNeeded', {nodeId});
      const {model} = await call('DOM.getBoxModel', {nodeId});
      const [x, y] = model.content;
      for (const type of ['mousePressed', 'mouseReleased']) {
        await call('Input.dispatchMouseEvent', {type, x: x + 10, y: y + 10, button: 'left', clickCount: 1});
      }
      const {nodeId: open} = await call('DOM.querySelector', {nodeId: body.root.nodeId, selector: 'details[open] > ' + selector.split(' ').at(-1)});
      assert.ok(open);
    }
    const opened = await call('DOM.querySelectorAll', {nodeId: body.root.nodeId, selector: 'details[open]'});
    assert.equal(opened.nodeIds.length, 3);
    await call('DOM.getBoxModel', {nodeId: history.nodeIds.at(-1)});
    await call('Emulation.setScriptExecutionDisabled', {value: false});
  }
} finally {
  socket?.close();
  browser.kill();
  await pause(250);
  await rm(profile, {recursive: true, force: true, maxRetries: 4}).catch(() => {});
}
