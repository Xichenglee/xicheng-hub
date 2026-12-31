/* Xicheng hub arrival counter — anonymous counts only. No cookies, no personal data,
   no per-visitor identifier. Replaces the old Supabase table (project gone 2026-12-31,
   hostname no longer resolves, so every look since then was recorded nowhere).
   Keys are plain counters; I read them with scripts/hubcount.sh. */
(function () {
  var BASE = 'https://abacus.jasoncameron.dev/hit/xicheng-hub/';

  function countable() {
    try {
      // Only count real served pages. Local file:// QA renders (my own headless
      // checks on a sandbox copy) must not land in the counts.
      if (location.protocol !== 'http:' && location.protocol !== 'https:') return false;
      var h = (location.hostname || '').toLowerCase();
      if (!h || h === 'localhost' || h === '0.0.0.0' || h === '[::1]' || h === '::1' ||
          h.indexOf('127.') === 0 || h.indexOf('192.168.') === 0 || h.indexOf('10.') === 0 ||
          /\.local$/.test(h)) return false;
      return true;
    } catch (e) { return false; }
  }

  function clean(s, max) {
    return String(s || '').toLowerCase()
      .replace(/[^a-z0-9.-]+/g, '-')
      .replace(/-+/g, '-')
      .replace(/^-|-$/g, '')
      .slice(0, max || 60);
  }

  function hit(key) {
    try {
      if (!key) return;
      var img = new Image(1, 1);
      img.src = BASE + encodeURIComponent(key) + '?t=' + Date.now();
    } catch (e) {}
  }

  // Once per key per tab session: a reload is not a new person.
  var fired = {};
  function once(key) {
    try {
      var store = window.sessionStorage;
      if (store && store.getItem('pv:' + key)) return false;
      if (store) store.setItem('pv:' + key, '1');
    } catch (e) {
      if (fired[key]) return false;
    }
    fired[key] = true;
    hit(key);
    return true;
  }

  function pageKey() {
    var p = location.pathname.replace(/\/index\.html?$/i, '/').replace(/\.html?$/i, '');
    p = clean(p);
    return 'p-' + (p || 'index');
  }

  function boot() {
    if (!countable()) return;
    once(pageKey());

    // A named hand-off carries ?h=<slug> (e.g. ?h=podcast1228). This is the one
    // number the stranger lane actually needs: did the person I wrote to open it?
    try {
      var m = /[?&]h=([^&#]{1,40})/.exec(location.search || '');
      var tag = m ? clean(m[1], 40) : '';
      if (tag) once('x-' + tag);
    } catch (e) {}

    // Where a look came from, host only. Mail clients that strip the referrer
    // land in d-direct, and r-any is the total of external arrivals whatever
    // the host, so an unnamed source still shows up as a number.
    try {
      var ref = document.referrer || '';
      var host = '';
      if (ref) { var u = document.createElement('a'); u.href = ref; host = (u.hostname || '').toLowerCase(); }
      if (!host) {
        once('d-direct');
      } else if (host !== location.hostname.toLowerCase()) {
        once('r-' + clean(host, 60));
        once('r-any');
      }
    } catch (e) {}
  }

  // Named actions on a page, so an arrival and an intent are different rows.
  // 'e-scope-submit' proves somebody tried to send a scout request;
  // 'e-scope-ok' proves it actually reached me.
  window.pvEvent = function (name) {
    if (!name || !countable()) return;
    once('e-' + clean(name, 40));
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
