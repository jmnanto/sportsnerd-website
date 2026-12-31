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
    if (msg.method === 'Runtime.exceptionThrown') console.error(msg.params.exceptionDetails.exception?.description);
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
  await call('Runtime.enable');
  await call('Network.enable');
  await call('Network.setBlockedURLs', {urls: ['https://*']});
  const projection = JSON.parse(await readFile(join(process.env.RESEARCH_DIST || 'dist', 'assets/team-research.json'), 'utf8'));
  const widths = [320, 390, 768, 1024, 1440];
  for (const [id, path, count] of [['home', '', 100], ['football', 'college-football/', 44],
                                   ['basketball', 'college-basketball/', 56]]) {
    for (const width of widths) {
      await call('Emulation.setDeviceMetricsOverride', {width, height: 900, deviceScaleFactor: 1, mobile: false});
      await call('Page.navigate', {url: origin + '/' + path});
      for (let i = 0; i < 100; i++) {
        if (await evaluate('document.readyState === "complete" && !!document.querySelector(".landing-notes")')) break;
        await pause(50);
      }
      const height = await evaluate('document.documentElement.scrollHeight');
      if (preview && [390,1440].includes(width)) {
        const screenshot = await call('Page.captureScreenshot', {format: 'png', captureBeyondViewport: true,
          clip: {x: 0, y: 0, width, height, scale: 1}});
        await writeFile(join(preview, id + '-' + width + '.png'), Buffer.from(screenshot.data, 'base64'));
        const viewport = await call('Page.captureScreenshot', {format: 'png', captureBeyondViewport: false});
        await writeFile(join(preview, id + '-' + width + '-viewport.png'), Buffer.from(viewport.data, 'base64'));
      }
      const before = requests;
      const check = await evaluate(`(() => {
        const q = s => document.querySelector(s);
        const input = q('#team-query'), browse = q('.browse-teams');
        const checkWidth = () => {
          if (document.documentElement.scrollWidth > document.documentElement.clientWidth) throw Error('Page overflow');
          for (const el of document.querySelectorAll('.landing-cards a,.landing-games a,.sport-tile,.home-hero,.sport-masthead')) {
            if (el.clientWidth && el.scrollWidth > el.clientWidth + 1) throw Error('Clipping ' + el.textContent);
          }
        };
        checkWidth();
        if ([...document.images].some(img=>!img.naturalWidth)) throw Error('Broken image');
        if (q('.team-menu summary').offsetHeight) {
          q('.team-menu summary').click();
          if (!q('.sn-secondary nav').offsetHeight) throw Error('Missing menu');
          q('.team-menu summary').click();
        }
        if (document.querySelectorAll('[data-team]').length !== ${count}) throw Error('Missing teams');
        input.value = 'bYu'; input.dispatchEvent(new Event('input'));
        if (!browse.open || document.querySelectorAll('[data-team]:not([hidden])').length !== ${id==='home'?2:1})
          throw Error('Search failed');
        q('.team-search-clear').click();
        if (input.value || document.activeElement !== input) throw Error('Clear failed');
        browse.open = true;
        for (const details of document.querySelectorAll('.landing-games details')) details.open = true;
        checkWidth();
        return [q('.store-badge').href, q('.' + ('${id}' === 'home' ? 'home-hero' : 'sport-masthead')).offsetHeight];
      })()`);
      assert.ok(check[0].includes('ct=website-' + (id === 'home' ? 'general' : id)));
      assert.equal(before, requests);
      console.log(JSON.stringify({id, width, hero:check[1]}));
    }
  }
  await call('Emulation.setScriptExecutionDisabled', {value: true});
  for (const [path, count] of [['',100], ['college-football/',44], ['college-basketball/',56]]) {
    await call('Page.navigate', {url: origin + '/' + path + '?static'});
    await pause(250);
    const {root} = await call('DOM.getDocument');
    const nodes = async selector => (await call('DOM.querySelectorAll', {nodeId:root.nodeId, selector})).nodeIds;
    assert.equal((await nodes('[data-team] a')).length, count);
    const [summary] = await nodes('.browse-teams summary');
    await call('DOM.scrollIntoViewIfNeeded', {nodeId:summary});
    const {model} = await call('DOM.getBoxModel', {nodeId:summary});
    for (const type of ['mousePressed', 'mouseReleased']) {
      await call('Input.dispatchMouseEvent', {type, x:model.content[0]+10, y:model.content[1]+10, button:'left', clickCount:1});
    }
    assert.equal((await nodes('.browse-teams[open] [data-team] a')).length, count);
  }
  await call('Emulation.setScriptExecutionDisabled', {value: false});
  const examples = new Set(['football-byu', 'basketball-byu', 'football-tennessee', 'football-mississippi-state',
    'football-notre-dame', 'basketball-north-carolina', 'basketball-utah', 'basketball-oregon']);
  for (const team of projection.teams) {
    const {sport, slug} = team;
    const id = sport + '-' + slug;
    const example = examples.has(id);
    if (!example && !process.env.RESEARCH_ALL) continue;
    const path = 'college-' + sport + '/teams/' + slug + '/' +
      (id === 'basketball-byu' ? 'season-comparisons/' : '');
    for (const width of example ? widths : [320, 1440]) {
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
      const hasCurrent = team.seasons.at(-1).year === team.year;
      assert.equal(dims.rows, Math.min(5, team.seasons.filter(s => s.status === 'complete').length) +
        Number(hasCurrent && team.seasons.at(-1).status !== 'complete'), id);
      assert.equal(await evaluate('document.querySelectorAll(".note-grid article").length'), team.notes.length);
      if (preview && example && [390,1440].includes(width)) {
        await evaluate('document.getElementById("season-explorer").scrollIntoView({block: "center"})');
        const chart = await call('Page.captureScreenshot', {format:'png', captureBeyondViewport:false});
        await writeFile(join(preview, id + '-' + width + '-chart.png'), Buffer.from(chart.data, 'base64'));
        await evaluate('window.scrollTo(0,0)');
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
        const durations = [], current = get('include-current');
        if (Boolean(current?.checked) !== ${hasCurrent}) throw Error('Incorrect current season toggle');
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
          const full = complete.slice(0,span==='all'?complete.length:Number(span));
          const rows = current && data[0][4] !== 'complete' ? [data[0],...full] : full;
          for (const metric of ['pct','record']) {
            const start = performance.now();
            set('span',span);set('metric',metric);
            const bars = [...document.querySelectorAll('.season-bar')];
            if (bars.length !== rows.length) throw Error('Wrong season count');
            const wins = full.reduce((n,r)=>n+r[1],0), losses = full.reduce((n,r)=>n+r[2],0), ties = full.reduce((n,r)=>n+r[3],0);
            const metrics = [...get('explore-summary').querySelectorAll('dd')].map(e=>e.textContent);
            if (full.length && (metrics[2] !== String(wins+losses+ties) || metrics[1] !== (100*(wins+ties/2)/(wins+losses+ties)).toFixed(1)+'%')) throw Error('Bad summary');
            for (const [i,bar] of bars.entries()) {
              const [, w, l, t] = rows[i];
              const maximum = Math.max(...rows.map(row => row[1] + row[2] + row[3]));
              const expected = metric === 'pct' ? [100 * (w + t / 2) / (w + l + t)] : [w, l, t].map(n => n / maximum * 100);
              const track = bar.querySelector('.season-track');
              for (const [index, segment] of [...track.children].entries()) {
                if (Math.abs(segment.getBoundingClientRect().width - expected[index] * track.clientWidth / 100) > 1)
                  throw Error('Wrong chart scale');
              }
              if (bar.firstChild.firstChild.textContent !== rows[i][0]) throw Error('Ordering');
              if (metric==='pct' && !bar.lastChild.textContent.endsWith('%')) throw Error('Missing percentage');
            }
            if (document.documentElement.scrollWidth>document.documentElement.clientWidth) throw Error('Overflow');
            durations.push(performance.now()-start);
          }
        }
        if (!current) {
          get('span').focus();
          return {durations,focus:document.activeElement.id};
        }
        set('span','custom');set('start',data[0][0]);
        const unfinished = data[0][4] !== 'complete';
        if (document.querySelectorAll('.season-bar').length !== 1 ||
            !!get('explore-summary').querySelector('dd') === unfinished ||
            !!document.querySelector('.season-bar.in-progress') !== unfinished) throw Error('Current-only range');
        current.click();
        if (get('explore-chart').children.length) throw Error('Current season still visible');
        current.click();
        if (complete.length < 2) {
          get('span').focus();
          return {durations,focus:document.activeElement.id};
        }
        set('start',complete[1][0]);set('end',complete[0][0]);
        if (document.querySelectorAll('.season-bar').length!==2) throw Error('Wrong custom range');
        set('span','5');
        const beforeToggle = get('explore-summary').textContent;
        current.click();
        if (document.querySelectorAll('.season-bar').length !== Math.min(5, complete.length - Number(!unfinished)) ||
            (beforeToggle === get('explore-summary').textContent) !== unfinished)
          throw Error('Current season affected the wrong summary');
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
