// Мини-DOM для проверки, что дашборд реально рендерится без ошибок (без браузера).
const fs = require('fs');
const html = fs.readFileSync('dist/ucl.html', 'utf8');
const js = html.match(/<script>([\s\S]*)<\/script>/)[1];
const ids = [...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]);

class El {
  constructor(id) {
    this.id = id; this._html = ''; this.value = ''; this.checked = false;
    this.textContent = ''; this.dataset = {}; this.style = {};
    this.classList = {add(){}, remove(){}, toggle(){}, contains(){return false}};
  }
  get innerHTML(){ return this._html; }
  set innerHTML(v){ this._html = String(v); }
  addEventListener(){} appendChild(){} removeChild(){}
  querySelector(){ return null; } querySelectorAll(){ return []; }
}
const els = {};
ids.forEach(id => { els['#' + id] = new El(id); });

global.document = {
  getElementById: id => els['#' + id] || new El(id),
  querySelector: sel => (sel[0] === '#') ? (els[sel] || null) : new El(sel),
  querySelectorAll: () => [],
  addEventListener: (ev, cb) => { if (ev === 'DOMContentLoaded') global.__init = cb; },
  createElement: () => new El('x'),
};
global.window = { __DATA__: null, scrollTo(){}, addEventListener(){} };
global.fetch = () => Promise.reject(new Error('no fetch in test'));
global.location = { protocol: 'file:' };

eval(js);

if (typeof global.__init !== 'function') { console.log('FAIL: init not registered'); process.exit(1); }
try {
  global.__init();
} catch (e) {
  console.log('FAIL: init threw:', e.message, '\n', e.stack.split('\n').slice(0,4).join('\n'));
  process.exit(1);
}

const checks = ['ov-cards','ov-recent','ov-elo','ov-standings','m-table','t-cards','t-detail','t-h2h','p-out','bets-body','method-cv'];
let fails = 0;
for (const id of checks) {
  const len = (els['#'+id]?.innerHTML || '').length;
  if (!len) { console.log(`FAIL empty: #${id}`); fails++; }
  else console.log(`ok #${id}: ${len} chars`);
}
if (!els['#foot-date'].textContent) { console.log('FAIL: foot-date empty'); fails++; }

try {
  openMatch(0);
  const len = (els['#modal-body']?.innerHTML || '').length;
  if (!len) { console.log('FAIL: modal empty'); fails++; } else console.log('ok modal:', len, 'chars');
} catch (e) { console.log('FAIL openMatch:', e.message); fails++; }

console.log(fails ? `\n${fails} проблем` : '\nДашборд рендерится без ошибок ✓');
process.exit(fails ? 1 : 0);
