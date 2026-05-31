#!/usr/bin/env python3
# gen.py - generates correct position_view.py
# This file contains ONLY ASCII characters - no quoting issues.

import os

Q = chr(34)   # double quote
C = chr(39)   # single quote
NL = chr(10)  # newline

out = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\position_view.py"

lines = []
def a(s):
    lines.append(s)

# ===== FILE START =====
a('"""')
a('lazypigquant - position view')
a('Read latest position CSV, show holdings and MV changes.')
a('Names are taken directly from CSV, no manual NAME_MAP needed.')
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
a('    files = [f for f in os.listdir(POSITION_DIR) if f.endswith("_position.csv")]')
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
a('    today_date = os.path.basename(files[-1]).split("_")[0]')
a('    fmt_date = f"{today_date[:4]}-{today_date[4:6]}-{today_date[6:8]}"')
a('')
a('    # filter out zero positions')
a('    df = df[df["VolumeTotal"] > 0]')
a('    if df.empty:')
a('        return None, fmt_date')
a('')
a('    # merge previous day data (calc daily mv change)')
a('    if len(files) >= 2:')
a('        df_yest = pd.read_csv(files[-2])')
a('        df = df.merge(')
a('            df_yest[["SecurityID", "MarketValue"]],')
a('            on="SecurityID", how="left", suffixes=("", "_yest")')
a('        )')
a('        df["mv_change"] = df["MarketValue"] - df["MarketValue_yest"]')
a('    else:')
a('        df["mv_change"] = 0.0')
a('')
a('    # calc holding pnl')
a('    df["hold_pnl"] = df["MarketValue"] - df["Cost"]')
a('')
a('    # build record list (name from CSV, truncate to 10 chars)')
a('    records = []')
a('    for _, row in df.iterrows():')
a('        sid = int(row["SecurityID"])')
a('        records.append({')
a('            "SecurityID": sid,')
a('            "name": str(row["SecurityName"])[:10],')
a('            "volume": int(row["VolumeTotal"]),')
a('            "cost": round(float(row["Cost"]), 2),')
a('            "price": round(float(row["MarketPrice"]), 4),')
a('            "market_value": round(float(row["MarketValue"]), 2),')
a('            "mv_change": round(float(row["mv_change"]), 2) if pd.notna(row["mv_change"]) else 0.0,')
a('            "hold_pnl": round(float(row["hold_pnl"]), 2),')
a('        })')
a('')
a('    # sort by market value desc')
a('    records.sort(key=lambda x: x["market_value"], reverse=True)')
a('    return records, fmt_date')
a('')
a('')
a('def _esc(text):')
a('    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")')
a('')
a('')

# Now write this partial file and verify it compiles
content = NL.join(lines) + NL
with open(out, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Part 1 written: {len(lines)} lines to {out}")
print("Checking syntax...")
import py_compile
try:
    py_compile.compile(content, doraise=True)
    print("Syntax OK!")
except Exception as e:
    print(f"Syntax Error: {e}")
    exit(1)

print("Now add generate_position_html function...")
print("Run: python", out)
