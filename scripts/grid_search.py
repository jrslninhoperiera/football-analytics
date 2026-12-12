import sys
import time

sys.path.insert(0, '.')
from app import data, model

df = data.load_matches()

def run(xi, reg):
    t0 = time.time()
    cv = model.cross_validate(df, xi=xi, reg=reg, weights=(0.5, 0.75, 1.0))
    best = cv['best_elo_weight']
    m = cv['summary'][str(best)]
    print('xi=%.4f reg=%.1f | best_w=%.2f | logloss=%.4f brier=%.4f rps=%.4f acc=%.3f | %.1fs' % (
        xi, reg, best, m['logloss'], m['brier'], m['rps'], m['accuracy'], time.time()-t0), flush=True)
    return cv

print('--- xi search (reg=1.0) ---')
res = {}
for xi in (0.0, 0.001, 0.002, 0.004, 0.006):
    res[xi] = run(xi, 1.0)

print('--- reg search (best xi) ---')
best_xi = min(res, key=lambda x: res[x]['summary'][str(res[x]['best_elo_weight'])]['logloss'])
print('best xi:', best_xi)
for reg in (0.3, 0.6, 1.0, 2.0, 4.0):
    run(best_xi, reg)
