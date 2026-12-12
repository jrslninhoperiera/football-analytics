"""Генератор автономного HTML-дашборда со всей статистикой и журналом ставок."""
from __future__ import annotations

import json
import math
import os

import numpy as np
import pandas as pd

from . import bets as bets_mod
from . import data as data_mod
from . import leagues as leagues_mod
from . import model as model_mod
from . import stats as stats_mod

CSS = r"""
:root{
  --bg:#0e1116; --bg2:#151a22; --bg3:#1c232e; --line:#2a3441;
  --fg:#e7ecf3; --muted:#8b98a9; --accent:#4f9cf9; --accent2:#38c172;
  --warn:#f2b544; --bad:#e05252; --radius:12px;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 "Segoe UI",system-ui,-apple-system,sans-serif}
header{position:sticky;top:0;z-index:20;background:rgba(14,17,22,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.wrap{max-width:1200px;margin:0 auto;padding:0 18px}
.topbar{display:flex;align-items:center;gap:18px;padding:14px 0 10px;flex-wrap:wrap}
.logo{font-size:18px;font-weight:700;letter-spacing:.2px}
.logo span{color:var(--accent)}
.sub{color:var(--muted);font-size:12px}
nav{display:flex;gap:6px;padding-bottom:10px;flex-wrap:wrap}
.liganav{margin-left:auto;display:flex;gap:6px;flex-wrap:wrap}
.liganav a{font-size:12px;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:5px 10px;text-decoration:none;white-space:nowrap}
.liganav a.active{background:var(--accent);color:#08131f;border-color:var(--accent);font-weight:600}
.liganav a:hover{border-color:var(--accent)}
nav button{background:var(--bg2);color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:7px 14px;cursor:pointer;font-size:13px}
nav button.active{background:var(--accent);color:#08131f;border-color:var(--accent);font-weight:600}
main{padding:22px 0 60px}
section{display:none}
section.active{display:block}
h2{font-size:18px;margin:26px 0 12px;font-weight:650}
h3{font-size:15px;margin:0 0 10px;font-weight:600}
.grid{display:grid;gap:14px}
.cards{grid-template-columns:repeat(auto-fit,minmax(190px,1fr))}
.card{background:var(--bg2);border:1px solid var(--line);border-radius:var(--radius);padding:14px 16px}
.card .k{color:var(--muted);font-size:12px;margin-bottom:4px}
.card .v{font-size:24px;font-weight:700}
.card .s{color:var(--muted);font-size:12px;margin-top:4px}
.panel{background:var(--bg2);border:1px solid var(--line);border-radius:var(--radius);padding:16px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:8px 8px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.4px}
tbody tr:hover{background:var(--bg3)}
td.num,th.num{text-align:right}
a,.link{color:var(--accent);text-decoration:none;cursor:pointer}
.pill{display:inline-block;border-radius:999px;padding:2px 9px;font-size:12px;font-weight:600}
.pill.g{background:rgba(56,193,114,.15);color:#6ee7a0}
.pill.y{background:rgba(242,181,68,.15);color:#f2c46d}
.pill.r{background:rgba(224,82,82,.15);color:#ff8f8f}
.pill.b{background:rgba(79,156,249,.15);color:#8dbdfb}
.bar{height:8px;border-radius:6px;background:var(--bg3);overflow:hidden;display:flex}
.bar i{display:block;height:100%}
.bar .h{background:var(--accent)}
.bar .d{background:#5a6577}
.bar .a{background:#e08a4a}
select,input{background:var(--bg3);border:1px solid var(--line);color:var(--fg);border-radius:8px;padding:8px 10px;font-size:13px}
select:focus,input:focus{outline:1px solid var(--accent)}
.filters{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:14px}
.btn{background:var(--accent);color:#08131f;border:none;border-radius:8px;padding:9px 16px;font-weight:600;cursor:pointer}
.btn.ghost{background:var(--bg3);color:var(--fg);border:1px solid var(--line)}
.muted{color:var(--muted)}
.small{font-size:12px}
.row{display:flex;gap:14px;flex-wrap:wrap}
.col{flex:1 1 320px;min-width:0}
.kv{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;font-size:13px}
.kv .k{color:var(--muted)}
.formstr span{display:inline-block;width:22px;height:22px;line-height:22px;text-align:center;border-radius:6px;font-size:12px;font-weight:700;margin-right:3px}
.formstr .W{background:rgba(56,193,114,.2);color:#6ee7a0}
.formstr .D{background:rgba(139,152,169,.2);color:#c3ccd8}
.formstr .L{background:rgba(224,82,82,.2);color:#ff8f8f}
.modal-bg{position:fixed;inset:0;background:rgba(0,0,0,.6);display:none;z-index:50;align-items:flex-start;justify-content:center;overflow:auto;padding:40px 16px}
.modal-bg.show{display:flex}
.modal{background:var(--bg2);border:1px solid var(--line);border-radius:16px;max-width:820px;width:100%;padding:22px;position:relative}
.modal .close{position:absolute;top:12px;right:14px;background:none;border:none;color:var(--muted);font-size:22px;cursor:pointer}
.score-big{font-size:30px;font-weight:800;letter-spacing:1px}
.tag{font-size:11px;color:var(--muted);border:1px solid var(--line);border-radius:6px;padding:1px 7px}
.hint{background:rgba(79,156,249,.08);border:1px solid rgba(79,156,249,.3);border-radius:10px;padding:12px 14px;font-size:13px;color:#c8dcf8}
.warnbox{background:rgba(242,181,68,.08);border:1px solid rgba(242,181,68,.3);border-radius:10px;padding:12px 14px;font-size:13px;color:#f3d69a}
.tabs-inline{display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap}
.tabs-inline button{background:var(--bg3);border:1px solid var(--line);color:var(--muted);border-radius:8px;padding:5px 11px;font-size:12px;cursor:pointer}
.tabs-inline button.active{color:var(--fg);border-color:var(--accent)}
.prob-row{display:flex;gap:8px;margin:6px 0}
.prob-row .seg{flex:1;text-align:center;padding:8px 0;border-radius:8px;font-weight:700}
.seg.h{background:rgba(79,156,249,.16);color:#8dbdfb}
.seg.d{background:rgba(139,152,169,.16);color:#c3ccd8}
.seg.a{background:rgba(224,138,74,.16);color:#f0b183}
.seg small{display:block;font-weight:500;font-size:11px;opacity:.75}
footer{border-top:1px solid var(--line);padding:18px 0;color:var(--muted);font-size:12px;margin-top:40px}
"""

JS = r"""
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
"""

HTML = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__LEAGUE_NAME__ — статистика и оценка анализа</title>
<style>__CSS__</style>
</head>
<body>
<header>
  <div class="wrap">
    <div class="topbar">
      <div class="logo">⚽ __LEAGUE_SHORT__ <span>Analytics</span></div>
      <div class="sub">подробная статистика · лёгкие вероятности · твой уровень анализа</div>
      <div class="liganav">__LEAGUE_NAV__</div>
    </div>
    <nav>
      <button data-tab="overview" class="active">Обзор</button>
      <button data-tab="matches">Матчи</button>
      <button data-tab="teams">Команды</button>
      <button data-tab="predict">Прогноз</button>
      <button data-tab="bets">Мои ставки</button>
      <button data-tab="method">Методология</button>
    </nav>
  </div>
</header>
<main>
<div class="wrap">

<section id="sec-overview" class="active">
  <h2>Обзор базы</h2>
  <div class="grid cards" id="ov-cards"></div>
  <div class="row" style="margin-top:22px">
    <div class="col panel"><h3>Последние матчи</h3><div id="ov-recent"></div></div>
  </div>
  <div class="row" style="margin-top:18px">
    <div class="col panel"><h3>Рейтинг Elo — топ-15</h3><div id="ov-elo"></div></div>
    <div class="col panel"><h3>Таблица</h3><div id="ov-standings"></div></div>
  </div>
</section>

<section id="sec-matches">
  <h2>Матчи</h2>
  <div class="filters">
    <select id="f-season"></select>
    <select id="f-stage"></select>
    <select id="f-team"></select>
    <input id="f-search" placeholder="Поиск команды..." style="min-width:220px">
    <span class="muted small" id="m-count"></span>
  </div>
  <div class="panel" id="m-table"></div>
</section>

<section id="sec-teams">
  <h2>Команды</h2>
  <div class="filters">
    <select id="t-team"></select>
    <span class="muted small">профиль · форма · тренды · личные встречи</span>
  </div>
  <div class="grid cards" id="t-cards"></div>
  <div class="panel" style="margin-top:16px" id="t-detail"></div>
  <div class="panel" style="margin-top:16px">
    <h3>Личные встречи</h3>
    <div class="filters" style="margin-bottom:10px"><select id="t-opp"></select></div>
    <div id="t-h2h"></div>
  </div>
</section>

<section id="sec-predict">
  <h2>Прогноз на матч</h2>
  <div class="panel">
    <div class="filters">
      <select id="p-home"></select>
      <span class="muted">vs</span>
      <select id="p-away"></select>
      <label class="small muted"><input type="checkbox" id="p-neutral" style="vertical-align:-2px"> нейтральное поле</label>
    </div>
    <div id="p-out"></div>
  </div>
</section>

<section id="sec-bets">
  <h2>Мои ставки и уровень анализа</h2>
  <div id="bets-body"></div>
  <div class="panel" style="margin-top:18px">
    <h3>Добавить ставку</h3>
    <form id="bet-form" class="filters">
      <input id="b-date" type="date" required>
      <input id="b-home" placeholder="Хозяева" required>
      <input id="b-away" placeholder="Гости" required>
      <select id="b-market">
        <option value="1X2">1X2</option>
        <option value="OU25">Тотал 2.5</option>
        <option value="OU15">Тотал 1.5</option>
        <option value="OU35">Тотал 3.5</option>
        <option value="BTTS">Обе забьют</option>
        <option value="CS">Точный счёт</option>
      </select>
      <input id="b-selection" placeholder="H / D / A (или over/under, yes/no, 2:1)" required style="min-width:210px">
      <input id="b-odds" type="number" step="0.01" placeholder="Коэф." required style="width:90px">
      <input id="b-stake" type="number" step="1" placeholder="Сумма" required style="width:100px">
      <input id="b-prob" type="number" step="1" min="0" max="100" placeholder="Твоя p, %" style="width:110px">
      <input id="b-note" placeholder="Заметка" style="min-width:160px">
      <input id="b-token" type="password" placeholder="Токен (если задан)" autocomplete="off" style="width:150px">
      <button class="btn" type="submit">Добавить</button>
      <span id="b-msg"></span>
    </form>
    <div class="hint small">Форма работает при запущенном локальном сервере: <code>python -m app.cli serve</code>. Без сервера добавление — через CLI.</div>
  </div>
</section>

<section id="sec-method">
  <h2>Методология и ограничения</h2>
  <div class="panel">
    <h3>Что внутри</h3>
    <ul class="small" style="line-height:1.7;color:var(--muted)">
      <li><b>Данные:</b> 1105 матчей Лиги чемпионов 2019/20–2026/27 (включая текущий сезон), результаты, счёт по таймам, владение, удары, угловые, фолы, карточки.</li>
      <li><b>Elo:</b> рейтинг обновляется после каждого матча; вес K зависит от стадии (группа 20, финал 34), домашнее преимущество +45, между сезонами рейтинг тянется к среднему.</li>
      <li><b>Dixon–Coles:</b> атака/защита команд + домашнее преимущество; свежие матчи важнее (затухание 0.002/день), L2-регуляризация, поправка на низкие счета ρ.</li>
      <li><b>Вероятности:</b> смесь Dixon–Coles (75%) и Elo (25%); вес Elo выбран по честной кросс-валидации.</li>
      <li><b>Счета:</b> матрица вероятностей всех счетов (0..10) → из неё же тоталы, обе забьют, двойной шанс.</li>
      <li><b>Мой уровень:</b> журнал ставок → hit-rate, ROI, Brier/LogLoss твоих вероятностей, калибровка, сравнение с моделью.</li>
    </ul>
    <h3 style="margin-top:16px">Честная проверка качества (обучение на прошлых сезонах, оценка на следующем)</h3>
    <div id="method-cv"></div>
    <h3 style="margin-top:16px">Ограничения</h3>
    <ul class="small" style="line-height:1.7;color:var(--muted)">
      <li>xG в источнике отсутствует — статистика ударов используется как косвенный индикатор.</li>
      <li>Данные не содержат коэффициентов, поэтому сравнение с рынком букмекеров невозможно; модель — ориентир, а не гарантия.</li>
      <li>Малые выборки (команды с 1–2 матчами) сглаживаются регуляризацией, но остаются менее надёжными.</li>
    </ul>
    <div class="warnbox" style="margin-top:14px">18+. Сервис носит информационно-аналитический характер. Ставки связаны с риском потери денег. Никакая модель не гарантирует выигрыш.</div>
  </div>
</section>

</div>
</main>
<footer><div class="wrap">UCL Analytics · данные: UEFA match API + ESPN · собрано <span id="foot-date"></span></div></footer>

<div class="modal-bg" id="modal">
  <div class="modal">
    <button class="close" onclick="closeModal()">×</button>
    <div id="modal-body"></div>
  </div>
</div>

<script>window.__DATA__ = __PAYLOAD__; __JS__</script>
</body>
</html>
"""


def _json_safe(obj):
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return None if math.isnan(v) else v
    if isinstance(obj, float):
        return None if math.isnan(obj) else obj
    if isinstance(obj, (pd.Timestamp,)):
        return obj.strftime("%Y-%m-%d")
    return obj


def build_payload(df: pd.DataFrame, model: dict, elo_ratings: dict,
                  league: dict | None = None) -> dict:
    teams = data_mod.teams(df)
    rank = {t: i + 1 for i, t in enumerate(sorted(elo_ratings, key=lambda x: -elo_ratings[x]))}

    matches = []
    for idx, row in enumerate(df.sort_values("date", ascending=False).itertuples(index=False)):
        has_stats = pd.notna(row.possession_home)
        matches.append({
            "idx": idx,
            "season": row.season,
            "date": row.date.strftime("%Y-%m-%d"),
            "stage": row.stage,
            "stage_ru": data_mod.STAGE_SHORT_RU.get(row.stage, row.stage),
            "home": row.home_team,
            "away": row.away_team,
            "hs": int(row.score_home),
            "as": int(row.score_away),
            "ht": None if pd.isna(row.ht_score_home) else f"{int(row.ht_score_home)}:{int(row.ht_score_away)}",
            "venue": row.venue,
            "neutral": bool(row.neutral),
            "stats": {
                "possession_h": None if pd.isna(row.possession_home) else float(row.possession_home),
                "possession_a": None if pd.isna(row.possession_away) else float(row.possession_away),
                "shots_h": None if pd.isna(row.shots_home) else int(row.shots_home),
                "shots_a": None if pd.isna(row.shots_away) else int(row.shots_away),
                "sot_h": None if pd.isna(row.shots_on_target_home) else int(row.shots_on_target_home),
                "sot_a": None if pd.isna(row.shots_on_target_away) else int(row.shots_on_target_away),
                "corners_h": None if pd.isna(row.corners_home) else int(row.corners_home),
                "corners_a": None if pd.isna(row.corners_away) else int(row.corners_away),
                "fouls_h": None if pd.isna(row.fouls_home) else int(row.fouls_home),
                "fouls_a": None if pd.isna(row.fouls_away) else int(row.fouls_away),
                "yellow_h": None if pd.isna(row.yellow_cards_home) else int(row.yellow_cards_home),
                "yellow_a": None if pd.isna(row.yellow_cards_away) else int(row.yellow_cards_away),
                "red_h": None if pd.isna(row.red_cards_home) else int(row.red_cards_home),
                "red_a": None if pd.isna(row.red_cards_away) else int(row.red_cards_away),
            } if has_stats else None,
        })

    profiles = {}
    for t in teams:
        profiles[t] = stats_mod.team_profile(
            df, t, elo_ratings.get(t), rank.get(t),
            model["att"].get(t), model["dfn"].get(t))

    seasons = sorted(df["season"].unique())
    standings = {}
    league_slug = (league or {}).get("slug") or data_mod.DEFAULT_LEAGUE
    for s in seasons:
        groups = stats_mod.season_standings(df, s)
        if groups:
            if league_slug != "ucl":
                for g in groups:
                    g["title"] = "Таблица"
            standings[s] = groups

    bets_metrics = bets_mod.metrics()

    cv = model.get("cv") or {}
    cv_summary = cv.get("summary", {}) if isinstance(cv, dict) else {}
    best_w = cv.get("best_elo_weight") if isinstance(cv, dict) else None
    cv_table = []
    if cv_summary:
        for key, label in [(str(best_w), f"Смесь (вес Elo {best_w})"), ("dc_only", "Только Dixon–Coles"),
                           ("elo_only", "Только Elo"), ("base_rates", "Базовые частоты"),
                           ("uniform", "Случайно (1/3)")]:
            if key in cv_summary:
                m = cv_summary[key]
                cv_table.append({"name": label, **m})

    payload = {
        "meta": {
            "created_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
            "data_updated": df["date"].max().strftime("%Y-%m-%d") if len(df) else "—",
            "matches": int(len(df)),
            "teams": len(teams),
            "seasons": seasons,
            "league": {
                "slug": (league or {}).get("slug", data_mod.DEFAULT_LEAGUE),
                "name": (league or {}).get("name", "Лига чемпионов"),
                "short": (league or {}).get("short", "ЛЧ"),
            },
            "model": {
                "mu": round(model["mu"], 4),
                "home_adv": round(model["home_adv"], 4),
                "rho": round(model["rho"], 4),
                "elo_weight": round(model.get("elo_weight", 0.75), 3),
                "n_matches": model["n_matches"],
                "xi": model["xi"],
                "reg": model["reg"],
            },
            "cv_table": cv_table,
        },
        "model": {
            "mu": model["mu"], "home_adv": model["home_adv"], "rho": model["rho"],
            "elo_weight": model.get("elo_weight", 0.75),
            "att": {t: model["att"].get(t, 0.0) for t in teams},
            "dfn": {t: model["dfn"].get(t, 0.0) for t in teams},
        },
        "elo": {t: round(elo_ratings.get(t, 1500.0), 1) for t in teams},
        "teams": teams,
        "matches": matches,
        "profiles": profiles,
        "standings": standings,
        "bets": bets_metrics,
    }
    return _json_safe(payload)


def build_dashboard(df: pd.DataFrame, model: dict, elo_ratings: dict,
                    path: str | None = None, league: dict | None = None,
                    leagues: list[dict] | None = None) -> str:
    import html as html_mod
    league = league or {"slug": data_mod.DEFAULT_LEAGUE, "name": "Лига чемпионов", "short": "ЛЧ"}
    leagues = leagues or [league]
    path = path or leagues_mod.dashboard_path(league["slug"])
    payload = build_payload(df, model, elo_ratings, league=league)
    nav = "".join(
        '<a class="{cls}" href="{slug}.html">{short}</a>'.format(
            cls="active" if lg["slug"] == league["slug"] else "",
            slug=html_mod.escape(lg["slug"]),
            short=html_mod.escape(lg.get("short") or lg["slug"]))
        for lg in leagues)
    html = HTML.replace("__CSS__", CSS).replace("__JS__", JS)
    html = html.replace("__LEAGUE_NAME__", html_mod.escape(league.get("name", "")))
    html = html.replace("__LEAGUE_SHORT__", html_mod.escape(league.get("short", "")))
    html = html.replace("__LEAGUE_NAV__", nav)
    html = html.replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, allow_nan=False))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path
