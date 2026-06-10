"""
Детектор режима рынка — запусти перед первой покупкой.
"""
import warnings
warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
import requests
import time
from hmmlearn.hmm import GaussianHMM
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'application/json,text/html,*/*',
    'Accept-Language': 'en-US,en;q=0.9',
}


def fetch_yahoo(ticker, start='2015-01-01'):
    """Download OHLCV from Yahoo Finance v8 API."""
    import datetime
    start_ts = int(pd.Timestamp(start).timestamp())
    end_ts   = int(pd.Timestamp.now().timestamp())
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{ticker}'
           f'?interval=1d&period1={start_ts}&period2={end_ts}')
    session = requests.Session()
    session.headers.update(HEADERS)
    # get crumb/cookie first
    session.get('https://finance.yahoo.com', timeout=15)
    time.sleep(0.5)
    r = session.get(url, timeout=20)
    r.raise_for_status()
    data = r.json()
    result = data['chart']['result'][0]
    timestamps = result['timestamp']
    closes = result['indicators']['quote'][0]['close']
    dates = pd.to_datetime(timestamps, unit='s', utc=True).tz_convert('America/New_York').normalize().tz_localize(None)
    s = pd.Series(closes, index=dates, name=ticker)
    s = s[s.notna()]
    return s


print("Загрузка SPY...")
spy = fetch_yahoo('SPY', start='2015-01-01')
print(f"  SPY: {len(spy)} записей, последняя дата {spy.index[-1].date()}")

print("Загрузка ^VIX...")
vix = fetch_yahoo('%5EVIX', start='2015-01-01')
print(f"  VIX: {len(vix)} записей, последняя дата {vix.index[-1].date()}")

ret   = spy.pct_change().dropna()
vix_a = vix.reindex(ret.index).ffill()
X = np.column_stack([ret.values, vix_a.values])

model = GaussianHMM(n_components=3, covariance_type='full', n_iter=500, random_state=42)
model.fit(X)
regimes = model.predict(X)

df = pd.DataFrame({'SPY': spy.reindex(ret.index), 'VIX': vix_a,
                   'Return': ret, 'Regime': regimes}, index=ret.index)

regime_stats = {}
for r in range(3):
    mask = df['Regime'] == r
    regime_stats[r] = {
        'mean_ret': df.loc[mask, 'Return'].mean() * 252,
        'mean_vix': df.loc[mask, 'VIX'].mean(),
        'vol':      df.loc[mask, 'Return'].std() * np.sqrt(252),
    }

sorted_regimes = sorted(regime_stats, key=lambda r: regime_stats[r]['mean_ret'], reverse=True)
label_map = {sorted_regimes[0]: 'BULL 🟢',
             sorted_regimes[1]: 'UNCERTAIN 🟡',
             sorted_regimes[2]: 'BEAR/CRASH 🔴'}

current = df['Regime'].iloc[-1]
current_label = label_map[current]

print("=" * 55)
print("  ТЕКУЩИЙ РЕЖИМ РЫНКА")
print("=" * 55)
print(f"  {current_label}")
print(f"  SPY последнее закрытие : {spy.iloc[-1]:.2f}")
print(f"  VIX последнее значение : {vix_a.iloc[-1]:.1f}")
print()
for r in sorted_regimes:
    s = regime_stats[r]
    print(f"  Режим {label_map[r]}")
    print(f"    Ср. год. доходность : {s['mean_ret']*100:+.1f}%")
    print(f"    Ср. VIX             : {s['mean_vix']:.1f}")
    print(f"    Год. волатильность  : {s['vol']*100:.1f}%")
    print()

print("=" * 55)
if label_map[current] == 'BULL 🟢':
    print("  → Полный трансш (25% от ведра)")
elif label_map[current] == 'UNCERTAIN 🟡':
    print("  → Половинный трансш (12–15%). Держи сухой порох.")
else:
    print("  → Минимальный трансш или пауза. Балласт вперёд.")
print("=" * 55)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 7), sharex=True)
colors = {sorted_regimes[0]: '#2ecc71', sorted_regimes[1]: '#f39c12', sorted_regimes[2]: '#e74c3c'}
for r in range(3):
    mask = df['Regime'] == r
    ax1.scatter(df.index[mask], df['SPY'][mask], c=colors[r], s=2, label=label_map[r], alpha=0.7)
ax1.set_title('SPY с режимами рынка (HMM 3-state)')
ax1.set_ylabel('SPY')
ax1.legend(markerscale=5)
ax2.plot(df.index, df['VIX'], color='#95a5a6', linewidth=0.8)
ax2.axhline(20, color='#f39c12', linestyle='--', linewidth=0.8, label='VIX 20')
ax2.axhline(30, color='#e74c3c', linestyle='--', linewidth=0.8, label='VIX 30')
ax2.set_ylabel('VIX')
ax2.legend()
plt.tight_layout()
plt.savefig('regime_chart.png', dpi=150)
print("\n  График: regime_chart.png")
