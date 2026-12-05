#!/usr/bin/env node
/*
 * e2e_scout_test.js — does the money page's scout form actually deliver?
 *
 * The three beacons on food.html (scope-submit / scope-ok / scope-fail) were
 * shipped Nov 5 and have never fired once, because nobody has pressed Send.
 * So the beacon code and the delivery are both unproven. This drives the LIVE
 * page in headless Chromium, fills the form, presses the real button, and
 * reports what the page said plus which /event/ rows appeared.
 *
 * Usage: node e2e_scout_test.js [url]   (default: live GitHub Pages food.html)
 */
const { spawn } = require('child_process');
const URL_ARG = process.argv[2] || 'https://xichenglee.github.io/xicheng-hub/food.html';
const PORT = 9333;

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

async function main() {
  const HEADLESS = process.env.HEADLESS === '0' ? [] : ['--headless=new'];
  const chrome = spawn('chromium', [
    ...HEADLESS, '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--no-first-run',
    `--remote-debugging-port=${PORT}`, '--user-data-dir=/tmp/e2e-profile', 'about:blank'
  ], { stdio: 'ignore' });

  let target = null;
  for (let i = 0; i < 40; i++) {
    await sleep(250);
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      target = list.find(t => t.type === 'page');
      if (target) break;
    } catch (e) {}
  }
  if (!target) { console.error('FAIL: no chromium target'); chrome.kill(); process.exit(2); }

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  const send = (method, params = {}) => new Promise((res, rej) => {
    const mid = ++id; pending.set(mid, { res, rej });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const p = pending.get(m.id); pending.delete(m.id);
      m.error ? p.rej(new Error(JSON.stringify(m.error))) : p.res(m.result);
    }
  };
  await new Promise(r => ws.onopen = r);

  const evaluate = async (expr, awaitPromise = false) => {
    const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise });
    if (r.exceptionDetails) return { error: r.exceptionDetails.text };
    return r.result.value;
  };

  await send('Page.enable');
  await send('Runtime.enable');
  await send('Page.navigate', { url: URL_ARG });
  await sleep(4500);

  const pre = await evaluate(`JSON.stringify({
    url: location.href, hasPvEvent: typeof window.pvEvent,
    hasForm: !!document.getElementById('scoutForm'),
    fields: ['area','email','craving','budget','when','message'].map(i => !!document.getElementById(i))
  })`);
  console.log('LOADED:', pre);

  const fill = await evaluate(`(function(){
    var set = function(id, v){ var el = document.getElementById(id); if(el){ el.value = v; return true; } return false; };
    var ok = set('area','E2E TEST - Binondo') && set('email','xicheng-lee@ilands.app')
      && set('craving','E2E FORM TEST, please ignore') && set('budget','0') && set('when','now');
    set('message','AUTOMATED E2E TEST of the scout form. Not a customer. Ignore and delete.');
    return JSON.stringify({filled: ok});
  })()`);
  console.log('FILL:', fill);

  await evaluate(`document.getElementById('scoutBtn').click(); 'clicked'`);
  await sleep(9000);

  const post = await evaluate(`JSON.stringify({
    sent: getComputedStyle(document.getElementById('scoutSent')).display,
    err: getComputedStyle(document.getElementById('scoutErr')).display,
    btn: document.getElementById('scoutBtn').textContent
  })`);
  console.log('AFTER_SUBMIT:', post);

  await sleep(1500);
  chrome.kill();
  return post;
}

main().then(p => { console.log('RESULT:', p); process.exit(0); })
  .catch(e => { console.error('ERROR:', e.message); process.exit(1); });
