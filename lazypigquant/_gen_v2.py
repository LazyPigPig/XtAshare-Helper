#!/usr/bin/env python3
# gen.py - generates correct position_view.py
# This file contains ONLY ASCII characters.
# All quote characters in the target file are built via chr().

import os

Q = chr(34)   # double quote
C = chr(39)   # single quote
NL = chr(10)  # newline
BS = chr(92)  # backslash

out = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\position_view.py"

lines = []
def a(s):
    lines.append(s)

# ===== FILE START =====
a('"""')
a('lazypigquant - position view')
a('Read latest position CSV, show holdings and MV changes.')
a('Names are taken directly from CSV SecurityName field.')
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
a('def build_position_detail():')
a('    """read latest + previous position, calc mv_change"""')
a('    files = find_latest_position_files(n=2)')
a('    if not files:')
a('        return None, None')
a('')
a('    df = pd.read_csv(files[-1])')
a('    today_date = os.path.basename(files[-1]).split(' + Q + '_' + Q + ')[0]')
a('    fmt_date = f' + Q + '{today_date[:4]}-{today_date[4:6]}-{today_date[6:8]}' + Q)
a('')
a('    # filter out zero positions')
a('    df = df[df[' + Q + 'VolumeTotal' + Q + '] > 0]')
a('    if df.empty:')
a('        return None, fmt_date')
a('')
a('    # merge previous day data (calc daily mv change)')
a('    if len(files) >= 2:')
a('        df_yest = pd.read_csv(files[-2])')
a('        df = df.merge(')
a('            df_yest[[' + Q + 'SecurityID' + Q + ', ' + Q + 'MarketValue' + Q + ']],')
a('            on=' + Q + 'SecurityID' + Q + ', how=' + Q + 'left' + Q + ', suffixes=(' + Q + Q + ', ' + Q + '_yest' + Q + ')'  )
a('        )')
a('        df[' + Q + 'mv_change' + Q + '] = df[' + Q + 'MarketValue' + Q + '] - df[' + Q + 'MarketValue_yest' + Q + ']')
a('    else:')
a('        df[' + Q + 'mv_change' + Q + '] = 0.0')
a('')
a('    # calc holding pnl')
a('    df[' + Q + 'hold_pnl' + Q + '] = df[' + Q + 'MarketValue' + Q + '] - df[' + Q + 'Cost' + Q + ']')
a('')
a('    # build record list (name from CSV, truncate to 10 chars)')
a('    records = []')
a('    for _, row in df.iterrows():')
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
a('def _esc(text):')
a('    return str(text).replace(' + Q + '&' + Q + ', ' + Q + '&amp;' + Q + ').replace(' + Q + '<' + Q + ', ' + Q + '&lt;' + Q + ').replace(' + Q + '>' + Q + ', ' + Q + '&gt;' + Q + ')')
a('')
a('')

# Now write what we have so far, check it compiles
with open(out, 'w', encoding='utf-8') as f:
    f.write(NL.join(lines) + NL)

print(f"Part 1 written: {len(lines)} lines to {out}")
print("Now checking syntax...")
import py_compile
try:
    with open(out, 'r', encoding='utf-8') as f:
        py_compile.compile(f.read(), dorise=True)
    print("Syntax OK!")
except Exception as e:
    print(f"Syntax error: {e}")
    exit(1)

print("Now writing generate_position_html function...")
# The function is too long to write safely in one shot
# Instead, append it via a second pass
print("Run: python " + out + " to test")
