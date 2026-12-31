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
  for (const [sport, path] of [['football', 'college-football/teams/byu/'],
    ['basketball', 'college-basketball/teams/byu/season-comparisons/']]) {
    for (const width of [320, 390, 1440]) {
      await call('Emulation.setDeviceMetricsOverride', {width, height: 900, deviceScaleFactor: 1, mobile: false});
      await call('Page.navigate', {url: origin + '/' + path});
      for (let i = 0; i < 100; i++) {
        if (await evaluate('document.readyState === "complete" && !!document.querySelector(".season-bar")')) break;
        await pause(50);
      }
      await pause(100);
      const dims = await evaluate('({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,rows:document.querySelectorAll(".season-bar").length,broken:[...document.images].filter(i=>!i.naturalWidth).length,ms:performance.getEntriesByType("navigation")[0].loadEventEnd})');
      assert.ok(dims.width <= width);
      assert.equal(dims.broken, 0);
      assert.equal(dims.rows, 5);
      if (preview) {
        const viewport = await call('Page.captureScreenshot', {format: 'png', captureBeyondViewport: false});
        await writeFile(join(preview, sport + '-' + width + '-viewport.png'), Buffer.from(viewport.data, 'base64'));
        const image = await call('Page.captureScreenshot', {format: 'png', captureBeyondViewport: true,
          clip: {x: 0, y: 0, width, height: dims.height, scale: 1}});
        await writeFile(join(preview, sport + '-' + width + '.png'), Buffer.from(image.data, 'base64'));
      }
      const before = requests;
      const result = await evaluate(`(() => {
        const get = id => document.getElementById(id);
        const set = (id, value) => {get(id).value = value; get(id).dispatchEvent(new Event('change'));};
        const data = JSON.parse(get('season-totals').textContent), complete = data.filter(r=>r[4]==='complete');
        const durations = [];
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
      console.log(JSON.stringify({sport, width, load: dims.ms, chart: result.durations}));
    }
    await call('Emulation.setScriptExecutionDisabled', {value: true});
    await call('Page.navigate', {url: origin + '/' + path + '?static'});
    await pause(300);
    const body = await call('DOM.getDocument');
    const tables = await call('DOM.querySelectorAll', {nodeId: body.root.nodeId, selector: '#season-explorer tbody tr, .season-history tbody tr'});
    assert.ok(tables.nodeIds.length > 10);
    await call('Emulation.setScriptExecutionDisabled', {value: false});
  }
} finally {
  socket?.close();
  browser.kill();
  await pause(250);
  await rm(profile, {recursive: true, force: true, maxRetries: 4}).catch(() => {});
}
