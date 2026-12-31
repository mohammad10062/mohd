# Daily price update (based on update_v3.py): also creates the file of a new year and refills short holes
import fcntl, json, logging, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(os.environ.get('GOLD_LAB', '/opt/Gold-Market-AI-LAB')); os.chdir(ROOT)
os.environ['PATH'] = str(ROOT / 'runtime/node_modules/.bin') + ':' + os.environ['PATH']
END = os.environ.get('GOLD_END') or datetime.now(timezone.utc).date().isoformat(); PR = ['open', 'high', 'low', 'close']
Path('data/updates').mkdir(parents=True, exist_ok=True)
logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(message)s', handlers=[logging.FileHandler('data/updates/update_gold.log'), logging.StreamHandler()])
def fetch(symbol, side, begin, end):
    work = Path(tempfile.mkdtemp(prefix='%s_%s_' % (symbol, side), dir='data/updates'))
    try:
        with open(work / 'download.log', 'w') as log:
            subprocess.run(['dukascopy-node', '-i', symbol, '-from', begin, '-to', end, '-t', 'm1', '-p', side, '-f', 'csv', '-v', '-bs', '5', '-bp', '1000', '-r', '5', '-rp', '2000', '-dir', str(work.resolve())], stdout=log, stderr=subprocess.STDOUT, check=True, timeout=1500)
        f = [x for x in work.glob('*.csv') if x.stat().st_size > 0]
        if len(f) != 1: return None
        n = pd.read_csv(f[0])
    finally: shutil.rmtree(work, ignore_errors=True)
    n.columns = [str(c).strip().lower() for c in n.columns]; tc = next(c for c in ('timestamp', 'datetime', 'date', 'time') if c in n.columns)
    n[tc] = pd.to_datetime(n[tc], unit='ms' if n[tc].abs().median() > 1e11 else 's', utc=True) if pd.api.types.is_numeric_dtype(n[tc]) else pd.to_datetime(n[tc], utc=True)
    n = n.rename(columns={tc: 'timestamp'}); n = n[(n.timestamp >= pd.Timestamp(begin, tz='UTC')) & (n.timestamp < pd.Timestamp(end, tz='UTC'))].reset_index(drop=True)
    if n.empty: return None
    p = n[PR].apply(pd.to_numeric, errors='raise')
    if not np.isfinite(p.to_numpy()).all() or (p <= 0).any().any() or (p.high < p.max(axis=1)).any() or (p.low > p.min(axis=1)).any(): raise ValueError('Invalid OHLC')
    n[PR] = p; return n
def write(folder, year, df, meta, end, added):
    t, m = folder / ('%d.parquet' % year), folder / ('%d.json' % year); a, b = t.with_suffix('.tmp'), m.with_suffix('.json.tmp'); df.to_parquet(a, compression='zstd', index=False)
    meta = {**meta, 'end': end, 'rows': len(df), 'first': str(df.timestamp.min()), 'last': str(df.timestamp.max()), 'last_update_added': added}
    if 'year' in meta: meta['year'] = year
    b.write_text(json.dumps(meta, indent=2)); a.replace(t); b.replace(m)
def update(item):
    symbol, side = item[:2]; name = '%s_%s' % (symbol, side); folder = Path('data/parquet') / name; total = 0; state = 'SKIP'
    try:
        years = sorted(int(p.stem) for p in folder.glob('20??.json') if (folder / (p.stem + '.parquet')).exists())
        if not years: raise ValueError('Original file missing')
        for y in range(years[-1], int(END[:4]) + 1):
            stop = min(END, '%d-01-01' % (y + 1)); target, marker = folder / ('%d.parquet' % y), folder / ('%d.json' % y); fresh = not target.exists()
            src = y - 1 if fresh else y; meta = json.loads((folder / ('%d.json' % src)).read_text()); done = '%d-01-01' % y if fresh else meta['end']
            if done >= stop: continue
            if fresh and meta['end'] < '%d-01-01' % y: break          # finish the old year first
            if shutil.disk_usage(ROOT).free < 25 * 1024**3: raise ValueError('Disk limit reached')
            begin = max('%d-01-01' % y, (date.fromisoformat(done) - timedelta(days=3)).isoformat()); logging.info('START %s %s -> %s', name, begin, stop); new = fetch(symbol, side, begin, stop); old = pd.read_parquet(folder / ('%d.parquet' % src))
            if new is None: state = 'NO_DATA' if not total else state; logging.warning('NO DATA %s', name); break
            if set(old.columns) != set(new.columns): raise ValueError('Column mismatch %s' % sorted(new.columns))
            new = new[list(old.columns)].astype({'timestamp': old.timestamp.dtype}); j = old[['timestamp', 'close']].merge(new[['timestamp', 'close']], on='timestamp')
            if len(j) > 50 and (j.close_x / j.close_y - 1).abs().median() > .002: raise ValueError('New prices do not match the old ones')
            if fresh: write(folder, y, new, meta, stop, len(new)); added = len(new)
            else:
                bk = Path('data/backup_gold_update') / name / done; bk.mkdir(parents=True, exist_ok=True)
                for f in (target, marker):
                    if not (bk / f.name).exists(): shutil.copy2(f, bk / f.name)
                for x in sorted(p for p in bk.parent.iterdir() if p.is_dir())[:-3]: shutil.rmtree(x)      # keep the last 3 of this script's own copies
                df = pd.concat([old, new], ignore_index=True).drop_duplicates('timestamp').sort_values('timestamp').reset_index(drop=True); added = len(df) - len(old); write(folder, y, df, meta, stop, added)
            total += added; state = 'DONE'
        if state == 'DONE': logging.info('DONE %s ADDED=%s', name, format(total, ','))
        return state
    except Exception as e: logging.error('ERROR %s: %s: %s', name, type(e).__name__, e); return 'ERROR'
lock = open('data/updates/.lock', 'w')
try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError: sys.exit('YEK UPDATE DIGAR DAR HAL EJRAST')
with ThreadPoolExecutor(3) as pool: r = list(pool.map(update, json.loads(Path('data/catalog/markets_v2.json').read_text())))
logging.info('TAMAM ' + ' '.join('%s=%d' % (s, r.count(s)) for s in ('DONE', 'SKIP', 'NO_DATA', 'ERROR')))
sys.exit(1 if r and r.count('ERROR') == len(r) else 0)
