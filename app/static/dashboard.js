const D = window.__DATA__;
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => Array.from(r.querySelectorAll(s));
const fmt = (x, d=2) => (x===null||x===undefined||Number.isNaN(x)) ? '—' : Number(x).toFixed(d);
const pct = (x, d=1) => (x===null||x===undefined||Number.isNaN(x)) ? '—' : (Number(x)*100).toFixed(d)+'%';
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const MODEL = D.model;
const ELO = D.elo;
const TEAMS = D.teams;
const MATCHES = D.matches;
const PROFILES = D.profiles;
const STANDINGS = D.standings;

/* ---------- табы ---------- */
function show(id){
  $$('section').forEach(s => s.classList.toggle('active', s.id === 'sec-'+id));
  $$('nav button').forEach(b => b.classList.toggle('active', b.dataset.tab === id));
  window.scrollTo({top:0, behavior:'smooth'});
  if(id==='teams') renderTeamProfile();
  if(id==='bets') renderBets();
  if(id==='predict') updatePredict();
}

/* ---------- вероятности ---------- */
const FACT = [1,1,2,6,24,120,720,5040,40320,362880,3628800,39916800];
function poisson(k, lam){ return Math.exp(-lam) * Math.pow(lam, k) / FACT[k]; }
function elo1x2(rh, ra, neutral){
  const adv = neutral ? 0 : 45;
  const e = 1/(1+Math.pow(10, -(rh+adv-ra)/400));
  const pd = 0.27*Math.exp(-Math.pow((e-0.5)/0.26,2));
  let ph = e-0.5*pd, pa = 1-e-0.5*pd;
  const s = ph+pd+pa;
  return [ph/s, pd/s, pa/s];
}
function scoreMatrix(lamH, lamA, rho){
  const N = 11, P = [];
  let tot = 0;
  for(let i=0;i<N;i++){ P.push([]); for(let j=0;j<N;j++){
    let p = poisson(i, lamH)*poisson(j, lamA);
    if(i===0&&j===0) p *= Math.max(1-lamH*lamA*rho, 1e-8);
    else if(i===0&&j===1) p *= Math.max(1+lamH*rho, 1e-8);
    else if(i===1&&j===0) p *= Math.max(1+lamA*rho, 1e-8);
    else if(i===1&&j===1) p *= Math.max(1-rho, 1e-8);
    P[i][j] = p; tot += p;
  }}
  for(let i=0;i<N;i++) for(let j=0;j<N;j++) P[i][j] /= tot;
  return P;
}
function blended(lamH, lamA, rho, rh, ra, neutral, w){
  const P = scoreMatrix(lamH, lamA, rho);
  let ph=0, pd=0, pa=0;
  for(let i=0;i<11;i++) for(let j=0;j<11;j++){
    if(i>j) ph+=P[i][j]; else if(i===j) pd+=P[i][j]; else pa+=P[i][j];
  }
  const pe = elo1x2(rh, ra, neutral);
  const pb = [w*ph+(1-w)*pe[0], w*pd+(1-w)*pe[1], w*pa+(1-w)*pe[2]];
  const sc = [pb[0]/ph, pb[1]/pd, pb[2]/pa];
  let tot=0;
  for(let i=0;i<11;i++) for(let j=0;j<11;j++){
    P[i][j] *= (i>j?sc[0]:(i===j?sc[1]:sc[2])); tot += P[i][j];
  }
  for(let i=0;i<11;i++) for(let j=0;j<11;j++) P[i][j] /= tot;
  return P;
}
function markets(P){
  let ph=0,pd=0,pa=0,btts=0, o15=0,o25=0,o35=0, u25=0;
  let totalExp = 0; const scores=[];
  for(let i=0;i<11;i++) for(let j=0;j<11;j++){
    const p=P[i][j], t=i+j;
    if(i>j) ph+=p; else if(i===j) pd+=p; else pa+=p;
    if(i>0&&j>0) btts+=p;
    if(t>1.5) o15+=p; if(t>2.5) o25+=p; if(t>3.5) o35+=p; if(t<2.5) u25+=p;
    totalExp += p*t;
    scores.push([i,j,p]);
  }
  scores.sort((a,b)=>b[2]-a[2]);
  return {ph,pd,pa,btts,o15,o25,o35,u25,totalExp,
          top:scores.slice(0,6), scores};
}
function predictPair(home, away, neutral){
  const aH = MODEL.att[home]||0, dH = MODEL.dfn[home]||0;
  const aA = MODEL.att[away]||0, dA = MODEL.dfn[away]||0;
  const gam = neutral ? 0 : MODEL.home_adv;
  const lamH = Math.min(8, Math.max(.02, Math.exp(MODEL.mu + gam + aH + dA)));
  const lamA = Math.min(8, Math.max(.02, Math.exp(MODEL.mu + aA + dH)));
  const rh = ELO[home]??1500, ra = ELO[away]??1500;
  const P = blended(lamH, lamA, MODEL.rho, rh, ra, neutral, MODEL.elo_weight);
  const m = markets(P);
  return {lamH, lamA, ...m, rh, ra, P};
}

/* ---------- обзор ---------- */
function renderOverview(){
  const played = MATCHES.length;
  const goals = MATCHES.reduce((s,m)=>s+m.hs+m.as,0);
  const hw = MATCHES.filter(m=>m.hs>m.as).length;
  const dr = MATCHES.filter(m=>m.hs===m.as).length;
  const aw = MATCHES.filter(m=>m.hs<m.as).length;
  const cards = [
    ['Матчей в базе', played, D.meta.seasons.length ? (D.meta.seasons.length===1 ? ('сезон ' + D.meta.seasons[0]) : ('с ' + D.meta.seasons[0] + ' по ' + D.meta.seasons[D.meta.seasons.length-1])) : ''],
    ['Команд', D.teams.length, 'участников'],
    ['Голов в среднем', (goals/played).toFixed(2), 'за матч'],
    ['Дома / ничья / в гостях', `${Math.round(hw/played*100)}/${Math.round(dr/played*100)}/${Math.round(aw/played*100)}%`, 'исходы'],
    ['Обновлено', D.meta.data_updated, 'последний матч в базе'],
  ];
  $('#ov-cards').innerHTML = cards.map(c=>`<div class="card"><div class="k">${c[0]}</div><div class="v">${esc(c[1])}</div><div class="s">${c[2]}</div></div>`).join('');

  const recent = MATCHES.slice(0, 12);
  $('#ov-recent').innerHTML = tableMatches(recent, true);

  const top = Object.entries(ELO).sort((a,b)=>b[1]-a[1]).slice(0,15);
  $('#ov-elo').innerHTML = `<table><thead><tr><th>#</th><th>Команда</th><th class="num">Elo</th><th>Атака</th><th>Защита</th></tr></thead><tbody>` +
    top.map(([t,r],i)=>`<tr><td>${i+1}</td><td class="link" onclick="openTeam('${esc(t)}')">${esc(t)}</td>
      <td class="num">${r.toFixed(0)}</td><td class="num ${MODEL.att[t]>=0?'':''}">${fmt(MODEL.att[t])}</td><td class="num">${fmt(MODEL.dfn[t])}</td></tr>`).join('') + `</tbody></table>`;

  const lastSeason = D.meta.seasons[D.meta.seasons.length-1];
  const standings = STANDINGS[lastSeason]||[];
  const g = standings[0];
  if(g){
    $('#ov-standings').innerHTML = `<h3>${esc(g.title)} — ${esc(lastSeason)}</h3>` + standingsTable(g.rows, 12);
  } else {
    $('#ov-standings').innerHTML = '<div class="muted">Нет данных</div>';
  }
}
function standingsTable(rows, limit){
  return `<table><thead><tr><th>#</th><th>Команда</th><th class="num">И</th><th class="num">В</th><th class="num">Н</th><th class="num">П</th><th class="num">З</th><th class="num">Пр</th><th class="num">О</th></tr></thead><tbody>` +
    rows.slice(0,limit||rows.length).map(r=>`<tr><td>${r.pos}</td><td class="link" onclick="openTeam('${esc(r.team)}')">${esc(r.team)}</td>
      <td class="num">${r.P}</td><td class="num">${r.W}</td><td class="num">${r.D}</td><td class="num">${r.L}</td>
      <td class="num">${r.GF}</td><td class="num">${r.GA}</td><td class="num"><b>${r.Pts}</b></td></tr>`).join('') + '</tbody></table>';
}

/* ---------- матчи ---------- */
function fillFilters(){
  const seasons = D.meta.seasons;
  const stages = [...new Set(MATCHES.map(m=>m.stage))];
  $('#f-season').innerHTML = '<option value="">Все сезоны</option>' + seasons.map(s=>`<option>${s}</option>`).join('');
  const stageRu = {group:'Групповой этап',league:'Лиговая фаза',ko_playoff:'Стыковые',r16:'1/8',qf:'1/4',sf:'1/2',final:'Финал'};
  $('#f-stage').innerHTML = '<option value="">Все стадии</option>' + stages.map(s=>`<option value="${s}">${stageRu[s]||s}</option>`).join('');
  $('#f-team').innerHTML = '<option value="">Все команды</option>' + TEAMS.map(t=>`<option>${esc(t)}</option>`).join('');
  ['f-season','f-stage','f-team'].forEach(id=>$('#'+id).addEventListener('change', renderMatches));
  $('#f-search').addEventListener('input', renderMatches);
}
function filteredMatches(){
  const s = $('#f-season').value, st = $('#f-stage').value, tm = $('#f-team').value;
  const q = $('#f-search').value.trim().toLowerCase();
  return MATCHES.filter(m =>
    (!s || m.season===s) && (!st || m.stage===st) &&
    (!tm || m.home===tm || m.away===tm) &&
    (!q || m.home.toLowerCase().includes(q) || m.away.toLowerCase().includes(q)));
}
function renderMatches(){
  const rows = filteredMatches().slice(0, 300);
  $('#m-count').textContent = `Найдено: ${filteredMatches().length} (показаны первые ${rows.length})`;
  $('#m-table').innerHTML = tableMatches(rows, false);
}
function tableMatches(rows, compact){
  if(!rows.length) return '<div class="muted">Ничего не найдено</div>';
  return `<table><thead><tr><th>Дата</th>${compact?'':'<th>Сезон</th>'}<th>Стадия</th><th>Дом</th><th class="num">Счёт</th><th>Гость</th><th>Стадион</th></tr></thead><tbody>` +
    rows.map(m=>`<tr style="cursor:pointer" onclick="openMatch(${m.idx})">
      <td>${m.date}</td>${compact?'':`<td class="muted">${m.season}</td>`}
      <td><span class="tag">${m.stage_ru}</span></td>
      <td><b>${esc(m.home)}</b></td>
      <td class="num"><b>${m.hs}:${m.as}</b>${m.ht!==null?`<div class="small muted">(${m.ht})</div>`:''}</td>
      <td>${esc(m.away)}</td>
      <td class="muted small">${esc(m.venue)}</td></tr>`).join('') + '</tbody></table>';
}
function openMatch(idx){
  const m = MATCHES[idx];
  const s = m.stats;
  const p = predictPair(m.home, m.away, m.neutral);
  let statRows = '';
  if(s && s.possession_h!==null){
    statRows = `
      <table style="margin-top:14px"><thead><tr><th></th><th class="num">${esc(m.home)}</th><th></th><th class="num">${esc(m.away)}</th></tr></thead><tbody>
      ${statRow('Владение, %', s.possession_h, s.possession_a, 1)}
      ${statRow('Удары', s.shots_h, s.shots_a)}
      ${statRow('Удары в створ', s.sot_h, s.sot_a)}
      ${statRow('Угловые', s.corners_h, s.corners_a)}
      ${statRow('Фолы', s.fouls_h, s.fouls_a)}
      ${statRow('Жёлтые', s.yellow_h, s.yellow_a)}
      ${statRow('Красные', s.red_h, s.red_a)}
      </tbody></table>`;
  } else {
    statRows = '<div class="warnbox" style="margin-top:12px">Детальная статистика по этому матчу в источнике отсутствует.</div>';
  }
  const top = p.top.map(t=>`${t[0]}:${t[1]} — ${pct(t[2])}`).join(' · ');
  $('#modal-body').innerHTML = `
    <div class="muted small">${m.date} · ${m.season} · ${m.stage_ru} · ${esc(m.venue)}</div>
    <div class="row" style="align-items:center;margin:12px 0 4px">
      <div class="col" style="text-align:right"><b style="font-size:16px">${esc(m.home)}</b><div class="small muted">Elo ${Math.round(p.rh)}</div></div>
      <div class="score-big">${m.hs}:${m.as}</div>
      <div class="col"><b style="font-size:16px">${esc(m.away)}</b><div class="small muted">Elo ${Math.round(p.ra)}</div></div>
    </div>
    ${m.ht!==null?`<div class="muted small" style="text-align:center">первый тайм: ${m.ht}</div>`:''}
    <div class="prob-row" style="max-width:420px;margin:16px auto 4px">
      <div class="seg h">${pct(p.ph)}<small>П1</small></div>
      <div class="seg d">${pct(p.pd)}<small>X</small></div>
      <div class="seg a">${pct(p.pa)}<small>П2</small></div>
    </div>
    <div class="muted small" style="text-align:center">Прогноз модели «до матча»: λ ${fmt(p.lamH)} : ${fmt(p.lamA)} · вероятные счета: ${top}</div>
    ${statRows}`;
  $('#modal').classList.add('show');
}
function statRow(label, a, b, d=0){
  return `<tr><td class="muted">${label}</td><td class="num"><b>${fmt(a,d)}</b></td><td style="width:40%"></td><td class="num"><b>${fmt(b,d)}</b></td></tr>`;
}
function closeModal(){ $('#modal').classList.remove('show'); }

/* ---------- команды ---------- */
function fillTeamSelects(){
  const opts = TEAMS.map(t=>`<option>${esc(t)}</option>`).join('');
  $('#t-team').innerHTML = opts;
  $('#p-home').innerHTML = opts;
  $('#p-away').innerHTML = opts;
  $('#t-team').addEventListener('change', renderTeamProfile);
  $('#t-opp').addEventListener('change', renderH2H);
  $('#p-home').addEventListener('change', updatePredict);
  $('#p-away').addEventListener('change', updatePredict);
  $('#p-neutral').addEventListener('change', updatePredict);
  $('#t-team').value = 'Real Madrid';
  $('#t-opp').value = 'Bayern Munich';
  $('#p-home').value = 'Real Madrid';
  $('#p-away').value = 'Bayern Munich';
}
let currentTeam = null;
function openTeam(t){ show('teams'); $('#t-team').value = t; renderTeamProfile(); }
function renderTeamProfile(){
  const t = $('#t-team').value; currentTeam = t;
  const p = PROFILES[t]; if(!p) return;
  const opps = TEAMS.filter(x=>x!==t);
  const prevOpp = $('#t-opp').value;
  $('#t-opp').innerHTML = opps.map(x=>`<option>${esc(x)}</option>`).join('');
  const defaultOpp = 'Bayern Munich';
  $('#t-opp').value = (prevOpp && opps.includes(prevOpp)) ? prevOpp : (opps.includes(defaultOpp) ? defaultOpp : opps[0]);
  const r = p.record;
  const cards = [
    ['Elo', p.elo?.toFixed(0), '#'+(p.elo_rank||'—')+' в рейтинге'],
    ['Очков / матч', r.ppg, `${r.W}-${r.D}-${r.L} в ${r.n} матчах`],
    ['Голы за / против', `${r.avg_for} / ${r.avg_against}`, `${r.gf} : ${r.ga} всего`],
    ['ТБ 2.5', p.over25_pct+'%', 'обе забьют: '+p.btts_pct+'%'],
    ['Сухие матчи', p.clean_sheet_pct+'%', 'не забили: '+p.failed_to_score_pct+'%'],
    ['Атака / защита', `${p.att>=0?'+':''}${fmt(p.att)} / ${fmt(p.dfn)}`, 'коэфф. Dixon–Coles'],
  ];
  $('#t-cards').innerHTML = cards.map(c=>`<div class="card"><div class="k">${c[0]}</div><div class="v">${esc(c[1])}</div><div class="s">${c[2]}</div></div>`).join('');

  const prof = p;
  const av = prof.avg;
  $('#t-detail').innerHTML = `
    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr))">
      <div>
        <h3>Дом / гости</h3>
        <div class="kv">
          <span class="k">Дома</span><span>${prof.home.W}-${prof.home.D}-${prof.home.L}, очков/матч ${prof.home.ppg}</span>
          <span class="k">Дома голы</span><span>${prof.home.gf} : ${prof.home.ga}</span>
          <span class="k">В гостях</span><span>${prof.away.W}-${prof.away.D}-${prof.away.L}, очков/матч ${prof.away.ppg}</span>
          <span class="k">Гости голы</span><span>${prof.away.gf} : ${prof.away.ga}</span>
        </div>
        <h3 style="margin-top:16px">Средние показатели</h3>
        <div class="kv">
          <span class="k">Владение</span><span>${fmt(av.possession,1)}%</span>
          <span class="k">Удары (в створ)</span><span>${fmt(av.shots,1)} (${fmt(av.sot,1)})</span>
          <span class="k">Угловые</span><span>${fmt(av.corners,1)}</span>
          <span class="k">Фолы</span><span>${fmt(av.fouls,1)}</span>
          <span class="k">Жёлтые</span><span>${fmt(av.cards,1)}</span>
          <span class="k">Удары соперника</span><span>${fmt(av.opp_shots,1)}</span>
        </div>
        <h3 style="margin-top:16px">Тренды</h3>
        <ul class="small" style="margin:0;padding-left:18px;color:var(--muted)">${prof.trends.map(x=>`<li>${esc(x)}</li>`).join('')||'<li>мало данных</li>'}</ul>
      </div>
      <div>
        <h3>Форма</h3>
        <div class="formstr" style="margin-bottom:8px">${prof.form_last10.split('').map(x=>`<span class="${x}">${x==='W'?'В':x==='D'?'Н':'П'}</span>`).join('')}</div>
        <table><thead><tr><th>Дата</th><th>Соперник</th><th class="num">Счёт</th><th></th></tr></thead><tbody>
        ${prof.form.slice(0,8).map(m=>`<tr><td>${m.date}</td><td>${m.home?'🏠':'✈️'} ${esc(m.opponent)}</td><td class="num"><b>${m.score}</b></td><td><span class="pill ${m.result==='W'?'g':m.result==='D'?'y':'r'}">${m.result==='W'?'В':m.result==='D'?'Н':'П'}</span></td></tr>`).join('')}
        </tbody></table>
      </div>
    </div>
    <h3 style="margin-top:18px">По сезонам</h3>
    <table><thead><tr><th>Сезон</th><th class="num">И</th><th class="num">В</th><th class="num">Н</th><th class="num">П</th><th class="num">Голы</th></tr></thead><tbody>
    ${prof.seasons.map(s=>`<tr><td>${s.season}</td><td class="num">${s.n}</td><td class="num">${s.W}</td><td class="num">${s.D}</td><td class="num">${s.L}</td><td class="num">${s.gf} : ${s.ga}</td></tr>`).join('')}
    </tbody></table>`;
  renderH2H();
}
function renderH2H(){
  const a = currentTeam, b = $('#t-opp').value;
  if(!a||!b) return;
  const games = MATCHES.filter(m=>(m.home===a&&m.away===b)||(m.home===b&&m.away===a));
  let wa=0,d=0,wb=0,ga=0,gb=0;
  games.forEach(m=>{
    const gf = m.home===a?m.hs:m.as, gg = m.home===a?m.as:m.hs;
    ga+=gf; gb+=gg;
    if(gf>gg) wa++; else if(gf===gg) d++; else wb++;
  });
  $('#t-h2h').innerHTML = `
    <div class="kv" style="margin-bottom:10px">
      <span class="k">Матчей</span><span>${games.length}</span>
      <span class="k">Победы</span><span>${esc(a)}: ${wa} — ничьи: ${d} — ${esc(b)}: ${wb}</span>
      <span class="k">Голы</span><span>${esc(a)} ${ga} : ${gb} ${esc(b)}</span>
    </div>
    <table><thead><tr><th>Дата</th><th>Матч</th><th class="num">Счёт</th></tr></thead><tbody>
    ${games.slice(0,10).map(m=>`<tr><td>${m.date}</td><td>${esc(m.home)} — ${esc(m.away)}</td><td class="num"><b>${m.hs}:${m.as}</b></td></tr>`).join('')||'<tr><td colspan="3" class="muted">Нет матчей</td></tr>'}
    </tbody></table>`;
}

/* ---------- прогноз ---------- */
function updatePredict(){
  const h = $('#p-home').value, a = $('#p-away').value, neutral = $('#p-neutral').checked;
  if(!h||!a) return;
  const p = predictPair(h, a, neutral);
  $('#p-out').innerHTML = `
    <div class="row" style="align-items:center">
      <div class="col" style="text-align:right"><b style="font-size:17px">${esc(h)}</b><div class="small muted">Elo ${Math.round(p.rh)}</div></div>
      <div class="muted">vs</div>
      <div class="col"><b style="font-size:17px">${esc(a)}</b><div class="small muted">Elo ${Math.round(p.ra)}</div></div>
    </div>
    <div class="prob-row" style="margin:16px 0 6px">
      <div class="seg h">${pct(p.ph)}<small>П1</small></div>
      <div class="seg d">${pct(p.pd)}<small>X</small></div>
      <div class="seg a">${pct(p.pa)}<small>П2</small></div>
    </div>
    <div class="bar" style="margin-bottom:14px"><i class="h" style="width:${p.ph*100}%"></i><i class="d" style="width:${p.pd*100}%"></i><i class="a" style="width:${p.pa*100}%"></i></div>
    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr))">
      <div class="card"><div class="k">Ожидаемые голы</div><div class="v">${fmt(p.lamH)} : ${fmt(p.lamA)}</div><div class="s">тотал ${fmt(p.lamH+p.lamA,1)}</div></div>
      <div class="card"><div class="k">ТБ 2.5</div><div class="v">${pct(p.o25)}</div><div class="s">ТМ 2.5: ${pct(p.u25)}</div></div>
      <div class="card"><div class="k">Обе забьют</div><div class="v">${pct(p.btts)}</div><div class="s">нет: ${pct(1-p.btts)}</div></div>
    </div>
    <h3 style="margin-top:16px">Вероятные счета</h3>
    <table><thead><tr><th>Счёт</th><th class="num">Вероятность</th><th></th></tr></thead><tbody>
    ${p.top.map(t=>`<tr><td><b>${t[0]}:${t[1]}</b></td><td class="num">${pct(t[2],1)}</td><td><div class="bar"><i class="h" style="width:${Math.min(100,t[2]*600)}%"></i></div></td></tr>`).join('')}
    </tbody></table>
    <div class="muted small" style="margin-top:10px">Ориентир на основе Dixon–Coles (75%) и Elo (25%). Это не рекомендация к ставке.</div>`;
}

/* ---------- ставки ---------- */
function renderBets(){
  const B = D.bets;
  if(!B){ $('#bets-body').innerHTML='<div class="muted">Нет данных</div>'; return; }
  const cards = [
    ['Рассчитано ставок', B.n_settled, `в ожидании: ${B.n_pending}`],
    ['Hit-rate', B.hit_rate===null?'—':Math.round(B.hit_rate*100)+'%', `${B.wins||0} побед / ${B.losses||0} поражений`],
    ['ROI', B.roi===null?'—':(B.roi>=0?'+':'')+Math.round(B.roi*100)+'%', `профит: ${B.profit===null?'—':(B.profit>=0?'+':'')+B.profit.toFixed(0)}`],
    ['Оборот', B.staked?B.staked.toFixed(0):'—', 'поставлено'],
  ];
  let html = `<div class="grid cards" style="margin-bottom:16px">${cards.map(c=>`<div class="card"><div class="k">${c[0]}</div><div class="v">${esc(c[1])}</div><div class="s">${c[2]}</div></div>`).join('')}</div>`;

  if(B.n_settled>0){
    const bym = B.by_market||{};
    if(Object.keys(bym).length){
      html += `<h3>По рынкам</h3><table><thead><tr><th>Рынок</th><th class="num">Ставок</th><th class="num">Побед</th><th class="num">Hit-rate</th><th class="num">Профит</th><th class="num">ROI</th></tr></thead><tbody>` +
        Object.entries(bym).map(([k,v])=>`<tr><td>${esc(k)}</td><td class="num">${v.n}</td><td class="num">${v.wins}</td><td class="num">${pct(v.hit_rate)}</td><td class="num">${v.profit>=0?'+':''}${v.profit.toFixed(0)}</td><td class="num">${v.roi===null?'—':pct(v.roi)}</td></tr>`).join('') + '</tbody></table>';
    }
    const c = B.calibration||{};
    if(c.n){
      html += `<h3>Калибровка твоих вероятностей (n=${c.n})</h3>
      <div class="muted small" style="margin-bottom:8px">Заявленная средняя вероятность ${pct(c.avg_prob)} · фактическая частота ${pct(c.actual_rate)} · Brier ${fmt(c.brier,4)} · LogLoss ${fmt(c.logloss,4)}</div>
      <table><thead><tr><th>Твоя вероятность</th><th class="num">Ставок</th><th class="num">Средняя заявленная</th><th class="num">Факт</th></tr></thead><tbody>
      ${(c.bins||[]).map(b=>`<tr><td>${b.range}</td><td class="num">${b.n}</td><td class="num">${pct(b.avg_prob)}</td><td class="num">${pct(b.actual_rate)}</td></tr>`).join('')}
      </tbody></table>`;
    }
    const mc = B.model_compare||{};
    if(mc.n){
      html += `<h3>Ты против модели (на твоих выборах, n=${mc.n})</h3>
      <table><thead><tr><th>Метрика</th><th class="num">Ты</th><th class="num">Модель</th></tr></thead><tbody>
      <tr><td>Brier (меньше — лучше)</td><td class="num">${fmt(mc.brier_user,4)}</td><td class="num">${fmt(mc.brier_model,4)}</td></tr>
      <tr><td>LogLoss (меньше — лучше)</td><td class="num">${fmt(mc.logloss_user,4)}</td><td class="num">${fmt(mc.logloss_model,4)}</td></tr>
      </tbody></table>`;
    }
  }
  html += `<div class="hint" style="margin:16px 0"><b>Вывод:</b> ${esc(B.verdict||'—')}</div>`;

  const rows = (B.settled_list||[]).concat(B.pending_list||[]).sort((a,b)=>b.id-a.id);
  html += `<h3>Журнал ставок</h3>`;
  if(!rows.length){
    html += `<div class="muted small">Ставок пока нет. Добавь через форму ниже или командой CLI: <code>python -m app.cli bet add ...</code></div>`;
  } else {
    html += `<table><thead><tr><th>#</th><th>Дата</th><th>Матч</th><th>Рынок</th><th>Выбор</th><th class="num">Коэф.</th><th class="num">Сумма</th><th class="num">Твоя p</th><th class="num">Модель p</th><th>Статус</th><th class="num">Профит</th></tr></thead><tbody>` +
      rows.map(r=>`<tr><td>${r.id}</td><td>${r.match_date}</td><td>${esc(r.home_team)} — ${esc(r.away_team)}</td><td>${r.market}</td><td>${esc(r.selection)}</td>
        <td class="num">${r.odds}</td><td class="num">${r.stake}</td>
        <td class="num">${r.prob?Math.round(r.prob*100)+'%':'—'}</td><td class="num">${r.model_prob?Math.round(r.model_prob*100)+'%':'—'}</td>
        <td><span class="pill ${r.status==='won'?'g':r.status==='lost'?'r':'b'}">${r.status==='won'?'выиграла':r.status==='lost'?'проиграла':r.status==='void'?'возврат':'ожидает'}</span></td>
        <td class="num">${r.profit===null?'—':(r.profit>=0?'+':'')+Number(r.profit).toFixed(0)}</td></tr>`).join('') + '</tbody></table>';
  }
  $('#bets-body').innerHTML = html;
}
function getBetToken(){
  try { return (typeof localStorage !== 'undefined' && localStorage.getItem('bet_token')) || ''; }
  catch(_){ return ''; }
}
function saveBetToken(val){
  try {
    if(typeof localStorage === 'undefined') return;
    if(val) localStorage.setItem('bet_token', val); else localStorage.removeItem('bet_token');
  } catch(_){}
}
function submitBet(e){
  e.preventDefault();
  const tokenEl = $('#b-token');
  const token = tokenEl ? tokenEl.value.trim() : getBetToken();
  saveBetToken(token);
  const payload = {
    league: (D.meta.league && D.meta.league.slug) || undefined,
    date: $('#b-date').value, home: $('#b-home').value, away: $('#b-away').value,
    market: $('#b-market').value, selection: $('#b-selection').value,
    odds: parseFloat($('#b-odds').value), stake: parseFloat($('#b-stake').value),
    prob: $('#b-prob').value ? parseFloat($('#b-prob').value)/100 : null,
    note: $('#b-note').value
  };
  const headers = {'Content-Type':'application/json'};
  if(token) headers['X-Auth-Token'] = token;
  fetch('/api/bet', {method:'POST', headers, body: JSON.stringify(payload)})
    .then(r=>r.json().then(j=>({status:r.status, j}))).then(({status, j})=>{
      if(j.ok){ $('#b-msg').innerHTML = `<span class="pill g">Ставка добавлена</span> ${esc(j.message||'')}`; setTimeout(()=>location.reload(), 800); }
      else if(status===401){ $('#b-msg').innerHTML = `<span class="pill y">Нужен токен</span> Введи токен доступа в поле «Токен» (задаётся через --token или BET_TOKEN на сервере).`; }
      else { $('#b-msg').innerHTML = `<span class="pill r">Ошибка</span> ${esc(j.error||'')}`; }
    }).catch(err=>{ $('#b-msg').innerHTML = `<span class="pill r">Сервер недоступен</span> Запусти: python -m app.cli serve`; });
}

/* ---------- модалка ---------- */
function initModal(){
  $('#modal').addEventListener('click', e=>{ if(e.target.id==='modal') closeModal(); });
  document.addEventListener('keydown', e=>{ if(e.key==='Escape') closeModal(); });
}

/* ---------- методология ---------- */
function renderMethod(){
  const t = D.meta.cv_table||[];
  if(!t.length){
    $('#method-cv').innerHTML = '<div class="muted small">Кросс-валидация не запускалась (build --no-cv).</div>';
    return;
  }
  $('#method-cv').innerHTML = `<table><thead><tr><th>Модель</th><th class="num">n</th><th class="num">LogLoss</th><th class="num">Brier</th><th class="num">RPS</th><th class="num">Точность</th></tr></thead><tbody>` +
    t.map(r=>`<tr><td>${esc(r.name)}</td><td class="num">${r.n}</td><td class="num">${fmt(r.logloss,4)}</td><td class="num">${fmt(r.brier,4)}</td><td class="num">${fmt(r.rps,4)}</td><td class="num">${(r.accuracy*100).toFixed(1)}%</td></tr>`).join('') + '</tbody></table>';
}

/* ---------- инициализация ---------- */
function init(){
  $$('nav button').forEach(b=>b.addEventListener('click', ()=>show(b.dataset.tab)));
  fillFilters(); fillTeamSelects(); initModal();
  renderOverview(); renderMatches(); renderTeamProfile(); updatePredict(); renderBets(); renderMethod();
  $('#foot-date').textContent = D.meta.created_at;
  const tokEl = $('#b-token');
  if(tokEl){
    tokEl.value = getBetToken();
    tokEl.addEventListener('change', ()=>saveBetToken(tokEl.value.trim()));
  }
  $('#bet-form').addEventListener('submit', submitBet);
}
document.addEventListener('DOMContentLoaded', init);
