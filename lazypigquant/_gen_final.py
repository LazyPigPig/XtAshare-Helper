#!/usr/bin/env python3
# This script generates the correct position_view.py
# It uses chr() to avoid all quoting issues in the target file.

import os

Q = chr(34)   # double quote
C = chr(39)   # single quote
NL = chr(10)  # newline

out = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\position_view.py"

lines = []
def a(s):
    lines.append(s)

# ========== FILE START ==========
a('"""')
a('lazypigquant - position view')
a('Read latest position CSV, show holdings and MV changes.')
a('Names are taken directly from CSV SecurityName, no manual NAME_MAP.')
a('"""')
a('')
a('import os')
a('import json')
a('from datetime import datetime')
a('')
a('import pandas as pd')
a('')
a('')
a('# ' + '=' * 40)
a('# config')
a('# ' + '=' * 40)
a(r'POSITION_DIR = r"C:\fileexportqmt\position"')
a('')
a('')
# ========== find_latest_position_files ==========
a('def find_latest_position_files(n=2):')
a('    """find latest n position CSV files, sorted by mtime"""')
a('    files = [f for f in os.listdir(POSITION_DIR) if f.endswith(' + Q + '_position.csv' + Q + ')]')
a('    if not files:')
a('        return []')
a('    # sorted by mtime, newest last')
a('    files.sort(key=lambda f: os.path.getmtime(os.path.join(POSITION_DIR, f)))')
a('    return [os.path.join(POSITION_DIR, f) for f in files[-n:]]')
a('')
a('')
# ========== build_position_detail ==========
a('def build_position_detail():')
a('    """read latest + previous position, calc mv_change"""')
a('    files = find_latest_position_files(n=2)')
a('    if not files:')
a('        return None, None')
a('')
a('    df_today = pd.read_csv(files[-1])')
a('    today_date = os.path.basename(files[-1]).split(' + Q + '_' + Q + ')[0]')
a('    fmt_date = f' + Q + '{today_date[:4]}-{today_date[4:6]}-{today_date[6:8]}' + Q)
a('')
a('    # filter out zero positions')
a('    df_today = df_today[df_today[' + Q + 'VolumeTotal' + Q + '] > 0]')
a('    if df_today.empty:')
a('        return None, fmt_date')
a('')
a('    # merge previous day data (calc daily mv change)')
a('    if len(files) >= 2:')
a('        df_yest = pd.read_csv(files[-2])')
a('        df_today = df_today.merge(')
a('            df_yest[[' + Q + 'SecurityID' + Q + ', ' + Q + 'MarketValue' + Q + ']],')
a('            on=' + Q + 'SecurityID' + Q + ', how=' + Q + 'left' + Q + ', suffixes=(' + Q + Q + ', ' + Q + '_yest' + Q + ')')
a('        )')
a('        df_today[' + Q + 'mv_change' + Q + '] = df_today[' + Q + 'MarketValue' + Q + '] - df_today[' + Q + 'MarketValue_yest' + Q + ']')
a('    else:')
a('        df_today[' + Q + 'mv_change' + Q + '] = 0.0')
a('')
a('    # calc holding pnl')
a('    df_today[' + Q + 'hold_pnl' + Q + '] = df_today[' + Q + 'MarketValue' + Q + '] - df_today[' + Q + 'Cost' + Q + ']')
a('')
a('    # build record list (name from CSV, truncate to 10 chars)')
a('    records = []')
a('    for _, row in df_today.iterrows():')
a('        sid = int(row[' + Q + 'SecurityID' + Q + '])')
a('        records.append({')
a('            ' + Q + 'SecurityID' + Q + ': sid,')
a('            ' + Q + 'name' + Q + ': str(row[' + Q + 'SecurityName' + Q + '])[:10],')
a('            ' + Q + 'volume' + Q + ': int(row[' + Q + 'VolumeTotal' + Q + ']),')
a('            ' + Q + 'cost' + Q + ': round(float(row[' + Q + 'Cost' + Q + ']), 2),')
a('            ' + Q + 'price' + Q + ': round(float(row[' + Q + 'MarketPrice' + Q + ']), 4),')
a('            ' + Q + 'market_value' + Q + ': round(float(row[' + Q + 'MarketValue' + Q + ']), 2),')
a('            ' + Q + 'mv_change' + Q + ': round(float(row[' + Q + 'mv_change' + Q + ']), 2) if pd.notna(row[' + Q + 'mv_change' + Q + ']) else 0.0,')
a('            ' + Q + 'hold_pnl' + Q + ': round(float(row[' + Q + 'hold_pnl' + Q + ']), 2),')
a('        })')
a('')
a('    # sort by market value desc')
a('    records.sort(key=lambda x: x[' + Q + 'market_value' + Q + '], reverse=True)')
a('    return records, fmt_date')
a('')
a('')
# ========== _esc ==========
a('def _esc(text):')
a('    return str(text).replace(' + Q + '&' + Q + ', ' + Q + '&amp;' + Q + ').replace(' + Q + '<' + Q + ', ' + Q + '&lt;' + Q + ').replace(' + Q + '>' + Q + ', ' + Q + '&gt;' + Q + ')')
a('')
a('')

# ========== generate_position_html ==========
# This is the long function - write it in chunks
# For now, write what we have and verify it compiles
# Actually, let me just write the whole thing using chr() for quotes in f-strings

a('def generate_position_html(records, date_str, output_path=None):')
a('    """generate position HTML, return HTML string"""')
a('    total_mv = sum(r[' + Q + 'market_value' + Q + '] for r in records)')
a('    total_cost = sum(r[' + Q + 'cost' + Q + '] for r in records)')
a('    total_pnl = round(total_mv - total_cost, 2)')
a('    total_mv_change = sum(r[' + Q + 'mv_change' + Q + '] for r in records)')
a('    now_str = datetime.now().strftime(' + Q + '%Y-%m-%d %H:%M' + Q + ')')
a('')
a('    # ---- table rows ----')
a('    tbody_rows = ' + Q + Q)
a('    for r in records:')
a('        pnl_cls = ' + Q + 'positive' + Q + ' if r[' + Q + 'hold_pnl' + Q + '] >= 0 else ' + Q + 'negative' + Q)
a('        chg_cls = ' + Q + 'positive' + Q + ' if r[' + Q + 'mv_change' + Q + '] >= 0 else ' + Q + 'negative' + Q)
print('Generator script is getting complex. Let me just write the file directly via a different method.')
exit(1)

with open(out, 'w', encoding='utf-8') as f:
    f.write(NL.join(lines) + NL)

print(f"Written to {out}")
print(f"Lines: {len(lines)}")
