/**
 * Battery log for the e-paper calendar badges (B2, decision D-57).
 *
 * Each badge POSTs its battery reading here at every wake that has Wi-Fi (four
 * times a day), plus any readings it queued while offline. This script checks
 * the shared secret, appends one row per reading to the "Readings" tab, skips
 * rows it already has, and keeps a chart tab per badge ("Chart <badge>").
 *
 * Setting it up (once; tools/sheet_link.py paste serves a copy of this file
 * with SECRET already filled in, so there's nothing to edit):
 *   1. Make a new Google Sheet. Extensions -> Apps Script.
 *   2. Select everything in Code.gs, paste this file over it, save.
 *   3. Deploy -> New deployment -> gear -> Web app.
 *      Execute as: Me.  Who has access: Anyone.  Deploy -> Authorize access.
 *   4. Copy the Web app URL (ends in /exec) into the paste page.
 * Changing the script later: Deploy -> Manage deployments -> pencil ->
 * Version: New version -> Deploy. The URL stays the same.
 *
 * The URL and the secret are credentials: with both, anyone could add rows.
 * Without the secret a POST is refused (nothing is written). If they leak:
 * run tools/sheet_link.py paste again (a new secret), paste the new script,
 * make a new deployment and archive the old one (Manage deployments).
 *
 * What the badge sends (cal/sheet.py, short keys to keep it small):
 *   {"v": 1, "k": secret, "id": "a1b2c3", "n": "desk",
 *    "rows": [{"t": 1797300000, "lt": "2026-12-20 07:00", "mv": 3912, "p": 65,
 *              "s": 65, "u": 0, "w": "timer", "fw": "badge-5", "r": -61, "c": 31}]}
 * t: UTC epoch (null if the badge's clock wasn't set); lt: the badge's local
 * time; mv: battery mV (on USB it's the USB voltage, ~4300); p: raw %; s: the
 * % the footer shows; u: 1 on USB; w: wake reason; fw: firmware ref;
 * r: Wi-Fi signal (dBm; empty for a queued reading); c: chip temperature (C).
 * {"k": secret, "ping": 1} only checks the secret (tools/sheet_link.py).
 */

const SECRET = '__BADGE_SHEET_SECRET__';  // filled in by tools/sheet_link.py

const READINGS = 'Readings';
const HEADER = ['Received', 'Badge', 'Badge ID', 'Local time', 'Epoch (UTC)', 'mV', 'Battery %',
                'Shown %', 'USB', 'Wake', 'Firmware', 'Wi-Fi dBm', 'Chip C'];
const MAX_ROWS = 200;      // per POST (the badge sends at most 48)
const DEDUPE_LOOKBACK = 400;  // rows checked for a reading sent twice
const TEST_ID = 'test';    // tools/sheet_link.py test: rows, but no chart tab

function doPost(e) {
  let req;
  try {
    req = JSON.parse(e && e.postData ? e.postData.contents : '');
  } catch (err) {
    return reply_({ok: false, error: 'not JSON'});
  }
  if (SECRET.indexOf('__') === 0) return reply_({ok: false, error: 'SECRET not set in the script'});
  if (!req || req.k !== SECRET) return reply_({ok: false, error: 'bad secret'});
  if (req.ping) return reply_({ok: true, ping: true});

  const lock = LockService.getScriptLock();
  if (!lock.tryLock(15000)) return reply_({ok: false, error: 'busy'});
  try {
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const sh = readingsSheet_(ss);
    const id = clean_(req.id, 12) || '?';
    const badge = clean_(req.n, 16) || id;
    const seen = recentKeys_(sh);
    const now = new Date();
    const out = [];
    (Array.isArray(req.rows) ? req.rows : []).slice(0, MAX_ROWS).forEach(function (r) {
      if (!r || typeof r !== 'object') return;
      const t = typeof r.t === 'number' ? Math.floor(r.t) : '';
      const key = id + '|' + t;
      if (t !== '' && seen[key]) return;  // already here (a reply that timed out on the badge)
      seen[key] = true;
      out.push([now, badge, id, localTime_(r.lt), t, num_(r.mv), num_(r.p), num_(r.s),
                r.u ? 1 : 0, clean_(r.w, 12), clean_(r.fw, 40), num_(r.r), num_(r.c)]);
    });
    if (out.length) sh.getRange(sh.getLastRow() + 1, 1, out.length, HEADER.length).setValues(out);
    if (id !== TEST_ID) ensureChart_(ss, badge);
    return reply_({ok: true, added: out.length, skipped: (req.rows || []).length - out.length});
  } catch (err) {
    return reply_({ok: false, error: String(err).slice(0, 200)});
  } finally {
    lock.releaseLock();
  }
}

/** Opening the URL in a browser shows this (no data). */
function doGet() {
  return reply_({ok: true, what: 'badge battery log: POST only'});
}

/** Optional: run once from the editor to make the tab and header now. */
function setup() {
  readingsSheet_(SpreadsheetApp.getActiveSpreadsheet());
}

function reply_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function readingsSheet_(ss) {
  let sh = ss.getSheetByName(READINGS);
  if (!sh) {
    const first = ss.getSheets()[0];
    if (ss.getSheets().length === 1 && first.getLastRow() === 0) {
      sh = first.setName(READINGS);  // the new Sheet's empty "Sheet1"
    } else {
      sh = ss.insertSheet(READINGS, 0);
    }
  }
  if (sh.getLastRow() === 0) {
    sh.appendRow(HEADER);
    sh.setFrozenRows(1);
    sh.getRange('1:1').setFontWeight('bold');
    sh.getRange('A:A').setNumberFormat('yyyy-mm-dd hh:mm:ss');
    sh.getRange('D:D').setNumberFormat('yyyy-mm-dd hh:mm');
  }
  return sh;
}

function recentKeys_(sh) {
  const last = sh.getLastRow();
  const seen = {};
  if (last < 2) return seen;
  const n = Math.min(DEDUPE_LOOKBACK, last - 1);
  sh.getRange(last - n + 1, 3, n, 3).getValues().forEach(function (v) {  // Badge ID, Local time, Epoch
    if (v[2] !== '') seen[v[0] + '|' + v[2]] = true;
  });
  return seen;
}

/** One tab per badge: its on-battery readings (QUERY) and a line chart of
 *  the % (left axis) and mV (right axis) over time. Made once. */
function ensureChart_(ss, badge) {
  const name = 'Chart ' + badge;
  if (ss.getSheetByName(name)) return;
  const cs = ss.insertSheet(name);
  cs.getRange('A1').setFormula(
      '=QUERY(' + READINGS + '!A:M, "select D, G, H, F where B = \'' + badge +
      '\' and I = 0 and F is not null order by D", 1)');
  cs.getRange('A:A').setNumberFormat('yyyy-mm-dd hh:mm');
  const chart = cs.newChart().asLineChart()
      .addRange(cs.getRange('A:D'))
      .setNumHeaders(1)
      .setPosition(1, 6, 0, 0)
      .setOption('title', 'Battery: ' + badge)
      .setOption('series', {2: {targetAxisIndex: 1}})
      .setOption('vAxes', {0: {title: '%', viewWindow: {min: 0, max: 100}}, 1: {title: 'mV'}})
      .setOption('width', 900)
      .setOption('height', 420)
      .build();
  cs.insertChart(chart);
}

function localTime_(s) {
  const m = /^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)$/.exec(String(s || ''));
  if (!m) return '';
  return new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]);
}

function num_(x) {
  return typeof x === 'number' && isFinite(x) ? x : '';
}

function clean_(s, max) {
  return String(s == null ? '' : s).replace(/[^A-Za-z0-9 _.\-]/g, '').slice(0, max);
}
