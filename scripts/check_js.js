// РЎРІРµСЂРєР° JS-РјР°С‚РµРјР°С‚РёРєРё РґР°С€Р±РѕСЂРґР° СЃ СЂРµР·СѓР»СЊС‚Р°С‚Р°РјРё Python.
const fs = require('fs');
const D = JSON.parse(fs.readFileSync('build/_payload.json', 'utf8'));
const MODEL = D.model;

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
  let ph=0,pd=0,pa=0,btts=0,o25=0;
  const scores=[];
  for(let i=0;i<11;i++) for(let j=0;j<11;j++){
    const p=P[i][j], t=i+j;
    if(i>j) ph+=p; else if(i===j) pd+=p; else pa+=p;
    if(i>0&&j>0) btts+=p;
    if(t>2.5) o25+=p;
    scores.push([i,j,p]);
  }
  scores.sort((a,b)=>b[2]-a[2]);
  return {ph,pd,pa,btts,o25,top:scores.slice(0,3)};
}
function predictPair(home, away, neutral){
  const aH = MODEL.att[home]||0, dH = MODEL.dfn[home]||0;
  const aA = MODEL.att[away]||0, dA = MODEL.dfn[away]||0;
  const gam = neutral ? 0 : MODEL.home_adv;
  const lamH = Math.min(8, Math.max(.02, Math.exp(MODEL.mu + gam + aH + dA)));
  const lamA = Math.min(8, Math.max(.02, Math.exp(MODEL.mu + aA + dH)));
  const rh = D.elo[home]??1500, ra = D.elo[away]??1500;
  const P = blended(lamH, lamA, MODEL.rho, rh, ra, neutral, MODEL.elo_weight);
  return {lamH, lamA, ...markets(P)};
}

let bad = 0, maxDiff = 0;
for(const e of D.pairs){
  const p = predictPair(e.home, e.away, e.neutral);
  const checks = [['lamH',p.lamH,e.lamH],['lamA',p.lamA,e.lamA],['ph',p.ph,e.ph],
                  ['pd',p.pd,e.pd],['pa',p.pa,e.pa],['o25',p.o25,e.o25],['btts',p.btts,e.btts]];
  for(const [name, a, b] of checks){
    const d = Math.abs(a-b);
    maxDiff = Math.max(maxDiff, d);
    if(d > (name.startsWith('lam') ? 1e-3 : 1e-6)){ bad++; console.log(`MISMATCH ${e.home}-${e.away} ${name}: js=${a} py=${b}`); }
  }
  // С‚РѕРї-СЃС‡С‘С‚
  const jsTop = `${p.top[0][0]}:${p.top[0][1]}`;
  if(jsTop !== e.top[0].score){ console.log(`TOP MISMATCH ${e.home}-${e.away}: js=${jsTop} py=${e.top[0].score}`); bad++; }
}
console.log(`\npairs=${D.pairs.length} mismatches=${bad} maxDiff=${maxDiff.toExponential(2)}`);
if(bad===0) console.log('JS-РјР°С‚РµРјР°С‚РёРєР° СЃРѕРІРїР°РґР°РµС‚ СЃ Python вњ“');

