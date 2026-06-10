"""
Watchlist — текущие цены, уровни входа, положение vs 52w high.
"""
import warnings
warnings.filterwarnings('ignore')
import requests
import time
import pandas as pd
from rich.console import Console
from rich.table import Table
from rich import box

TICKERS = ['VRT', 'CRDO', 'MU', 'GEV', 'CRWD', 'LEU', 'MP', 'SYM']
SPY = 'SPY'

HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/120.0.0.0 Safari/537.36'),
    'Accept': 'application/json,text/html,*/*',
    'Accept-Language': 'en-US,en;q=0.9',
}

session = requests.Session()
session.headers.update(HEADERS)
session.get('https://finance.yahoo.com', timeout=15)
time.sleep(0.5)


def fetch_quote(ticker):
    """Fetch 1-year daily history + meta for summary stats."""
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{ticker}'
           f'?interval=1d&range=1y')
    r = session.get(url, timeout=20)
    r.raise_for_status()
    data = r.json()['chart']['result'][0]
    meta = data['meta']

    # Last two closes from history to compute day change reliably
    closes = [c for c in data['indicators']['quote'][0]['close'] if c is not None]
    price  = meta.get('regularMarketPrice') or (closes[-1] if closes else None)
    prev   = closes[-2] if len(closes) >= 2 else price
    hi52   = meta.get('fiftyTwoWeekHigh')
    lo52   = meta.get('fiftyTwoWeekLow')

    return {
        'ticker': ticker,
        'price':  price,
        'prev':   prev,
        'hi52':   hi52,
        'lo52':   lo52,
        'closes': closes,
    }


def sma(closes, n=200):
    if len(closes) < n:
        return None
    return sum(closes[-n:]) / n


console = Console(width=120)
console.print("\n[bold cyan]  Загружаю данные...[/bold cyan]")

rows = []
spy_data = None

for t in TICKERS + [SPY]:
    try:
        q = fetch_quote(t)
        if t == SPY:
            spy_data = q
        else:
            rows.append(q)
        console.print(f"  [green]✓[/green] {t}")
    except Exception as e:
        console.print(f"  [red]✗[/red] {t}: {e}")
    time.sleep(0.25)

# ── Table ────────────────────────────────────────────────────────────────────
table = Table(
    title="\n[bold]Watchlist — уровни входа[/bold]",
    box=box.SIMPLE_HEAVY,
    show_lines=False,
    header_style="bold white on dark_blue",
    min_width=112,
)

table.add_column("Тикер",    style="bold cyan",  justify="center", min_width=5)
table.add_column("Цена $",   style="white",       justify="right",  min_width=8)
table.add_column("День $",   justify="right",      min_width=8)
table.add_column("День %",   justify="right",      min_width=7)
table.add_column("52w High", style="dim",          justify="right",  min_width=9)
table.add_column("52w Low",  style="dim",          justify="right",  min_width=8)
table.add_column("vs High",  justify="right",      min_width=8)
table.add_column("T1 −0.5%", style="yellow",       justify="right",  min_width=9)
table.add_column("T2 −8%",   style="dark_orange",  justify="right",  min_width=9)
table.add_column("T3 −16%",  style="red",          justify="right",  min_width=9)

for q in rows:
    price = q['price']
    prev  = q['prev']
    hi52  = q['hi52']
    lo52  = q['lo52']

    if price is None:
        table.add_row(q['ticker'], "N/A", *["—"] * 8)
        continue

    chg_d = price - prev if prev else 0
    chg_p = chg_d / prev * 100 if prev else 0
    vs_high = (price / hi52 - 1) * 100 if hi52 else None

    t1 = price * (1 - 0.005)
    t2 = price * (1 - 0.08)
    t3 = price * (1 - 0.16)

    day_color = "green" if chg_d >= 0 else "red"
    sign = "+" if chg_d >= 0 else ""

    if vs_high is None:
        vs_str, vs_style = "—", "white"
    elif vs_high >= -5:
        vs_str, vs_style = f"{vs_high:+.1f}%", "green"
    elif vs_high >= -20:
        vs_str, vs_style = f"{vs_high:+.1f}%", "yellow"
    else:
        vs_str, vs_style = f"{vs_high:+.1f}%", "red"

    table.add_row(
        q['ticker'],
        f"{price:.2f}",
        f"[{day_color}]{sign}{chg_d:.2f}[/{day_color}]",
        f"[{day_color}]{sign}{chg_p:.2f}%[/{day_color}]",
        f"{hi52:.2f}" if hi52 else "—",
        f"{lo52:.2f}" if lo52 else "—",
        f"[{vs_style}]{vs_str}[/{vs_style}]",
        f"{t1:.2f}",
        f"{t2:.2f}",
        f"{t3:.2f}",
    )

console.print(table)

# ── Легенда ──────────────────────────────────────────────────────────────────
console.print("  [dim]T1 = лимитка транш 1 (−0.5%) | T2 = транш 2 (−8%) | T3 = транш 3 (−16%)[/dim]")
console.print("  [dim]vs High: [green]зелёный[/green] ≥ −5% от хая  |  [yellow]жёлтый[/yellow] −5…−20%  |  [red]красный[/red] > −20%[/dim]\n")

# ── SPY vs 200MA ─────────────────────────────────────────────────────────────
if spy_data:
    spy_price = spy_data['price']
    ma200     = sma(spy_data['closes'], 200)
    if ma200:
        diff   = (spy_price / ma200 - 1) * 100
        sign   = "+" if diff >= 0 else ""
        status = "[bold green]ВЫШЕ[/bold green]" if diff >= 0 else "[bold red]НИЖЕ[/bold red]"
        console.print(
            f"  [bold]Рыночный режим:[/bold] SPY {status} 200MA "
            f"({spy_price:.2f} vs MA200={ma200:.2f}, {sign}{diff:.1f}%)\n"
        )
    else:
        console.print(f"  SPY: {spy_price:.2f} (недостаточно данных для 200MA)\n")
