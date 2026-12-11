import sys, time
sys.path.insert(0, '.')
from app import data, dc, model, elo

t0 = time.time()
df = data.load_matches()
print('matches:', len(df), 'teams:', len(data.teams(df)))

m, el = model.fit_all(df, xi=0.002, reg=1.0)
print('fit time: %.1fs' % (time.time()-t0))
print('mu=%.4f gamma=%.4f rho=%.4f n=%d' % (m['mu'], m['home_adv'], m['rho'], m['n_matches']))
print('anchor', m['anchor'])

att = sorted(m['att'].items(), key=lambda x: -x[1])
print('\nTop attack:')
for t, v in att[:8]: print('  %-22s %+.3f' % (t, v))
print('Worst attack:')
for t, v in att[-5:]: print('  %-22s %+.3f' % (t, v))

dfn = sorted(m['dfn'].items(), key=lambda x: x[1])  # better defence = more negative
print('\nBest defence (most negative dfn):')
for t, v in dfn[:8]: print('  %-22s %+.3f' % (t, v))

rt = sorted(el['ratings'].items(), key=lambda x: -x[1])
print('\nTop Elo:')
for t, v in rt[:10]: print('  %-22s %.0f' % (t, v))

print('\nPredictions:')
for h, a, neut in [('Real Madrid','Bayern Munich',False),
                   ('Manchester City','Inter',False),
                   ('Arsenal','Paris Saint-Germain',True),
                   ('Liverpool','Barcelona',False)]:
    p = model.predict(m, el['ratings'], h, a, neut)
    print('%-22s vs %-22s | λ %.2f:%.2f | H %.1f%% X %.1f%% A %.1f%% | top %s' % (
        h, a, p['lambda_home'], p['lambda_away'],
        p['prob']['H']*100, p['prob']['D']*100, p['prob']['A']*100,
        ', '.join('%s %.1f%%' % (s['score'], s['p']*100) for s in p['top_scores'][:3])))

print('\nCross-validation...')
cv = model.cross_validate(df, xi=0.002, reg=1.0)
print('best elo_weight:', cv['best_elo_weight'])
for k, v in cv['summary'].items():
    if isinstance(v, dict):
        print('%-12s n=%4d  logloss=%.4f  brier=%.4f  rps=%.4f  acc=%.3f' % (k, v['n'], v['logloss'], v['brier'], v['rps'], v['accuracy']))
