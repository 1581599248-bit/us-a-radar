"""Fetch only the PHLX Semiconductor Sector Index. Times refer to the quote."""
import json
import math
import re
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
UTC = timezone.utc
PATH = Path(__file__).resolve().parents[1] / 'sox.json'


def get(url, referer):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Referer': referer})
    with urllib.request.urlopen(req, timeout=6) as response:
        return response.read()


def sina():
    raw = get('https://hq.sinajs.cn/list=gb_sox', 'https://finance.sina.com.cn/').decode('gb18030')
    f = re.search(r'var hq_str_gb_sox="([^"]+)"', raw)[1].split(',')
    if '半导体' not in f[0]:
        raise ValueError('wrong index')
    ts = datetime.strptime(f[25].rsplit(' ', 1)[0] + ' ' + f[29], '%b %d %I:%M%p %Y')
    return ts.replace(tzinfo=NY), float(f[1]), float(f[26]), float(f[2])


def yahoo():
    m = json.loads(get('https://query2.finance.yahoo.com/v8/finance/chart/%5ESOX',
                       'https://finance.yahoo.com/'))['chart']['result'][0]['meta']
    if m['symbol'] != '^SOX' or m['instrumentType'] != 'INDEX':
        raise ValueError('wrong index')
    return datetime.fromtimestamp(m['regularMarketTime'], NY), m['regularMarketPrice'], m['chartPreviousClose'], m.get('regularMarketChangePercent')


def nasdaq():
    d = json.loads(get('https://api.nasdaq.com/api/quote/SOX/info?assetclass=index',
                       'https://www.nasdaq.com/'))['data']
    if d['symbol'] != 'SOX' or d['assetClass'] != 'INDEX':
        raise ValueError('wrong index')
    p = d['primaryData']
    ts = datetime.strptime(p['lastTradeTimestamp'], '%b %d, %Y %I:%M %p ET')
    return (ts.replace(tzinfo=NY), float(p['lastSalePrice'].replace(',', '')),
            float(d['keyStats']['previousclose']['value'].replace(',', '')),
            float(p['percentageChange'].strip('%')))


def quote():
    best = None
    for feed in (sina, yahoo, nasdaq):
        try:
            ts, price, prev, pct = feed()
            now = datetime.now(UTC)
            calc = (price / prev - 1) * 100
            if (not (price > 0 and prev > 0 and math.isfinite(calc) and -30 < calc < 30)
                    or (pct is not None and not abs(calc - pct) < .03)
                    or ts > now + timedelta(seconds=60) or ts.weekday() > 4):
                raise ValueError('invalid quote')
            if best is None or ts > best[0]:
                best = ts, dict(symbol='SOX', name='PHLX Semiconductor Sector Index',
                                date=ts.date().isoformat(), close=price,
                                changePercent=round(calc if pct is None else pct, 2),
                                asOf=ts.astimezone(UTC).isoformat(timespec='seconds'),
                                updatedAt=now.isoformat(timespec='seconds'), source=feed.__name__)
            if now - ts < timedelta(seconds=100):
                break
        except Exception as exc:
            print(feed.__name__, str(exc)[:120], flush=True)
    if not best:
        raise RuntimeError('No valid SOX quote')
    return best[1]


if __name__ == '__main__':
    result = quote()
    old = json.loads(PATH.read_text()) if PATH.exists() else {}
    if (result['asOf'] >= old.get('asOf', '') and result['date'] >= old.get('date', '')
            and any(old.get(k) != result[k] for k in ('asOf', 'close', 'changePercent'))):
        PATH.write_text(json.dumps(result, separators=(',', ':')) + '\n')
    print(result)
