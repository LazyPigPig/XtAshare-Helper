"""Test calc_daily_pnl_by_stock with actual date format"""
import pandas as pd
from pnl_engine import calc_daily_pnl_by_stock, POSITION_DIR
import os

# Read latest date from pnl_series.csv
df = pd.read_csv("pnl_series.csv")
last_date = str(df['date'].iloc[-1])
print(f"pnl_series.csv latest date: '{last_date}'")

# Test with dash format
r1 = calc_daily_pnl_by_stock(last_date, None)
print(f"With dash format: {len(r1) if r1 else 0} records")

# Test without dash
d2 = last_date.replace("-", "")
r2 = calc_daily_pnl_by_stock(d2, None)
print(f"Without dash (NO{d2}'): {len(r2) if r2 else 0} records")

if r2:
    print("First 3 records:")
    for r in r2[:3]:
        print(f"  {r}")
else:
    # Debug: check if position file exists
    fname = f"{d2}_position.csv"
    fpath = os.path.join(POSITION_DIR, fname)
    print(f"Looking for: {fpath}")
    print(f"Exists: {os.path.exists(fpath)}")
    # List available files
    files = [f for f in os.listdir(POSITION_DIR) if f.endswith('_position.csv')]
    print(f"Available position files (last 5): {sorted(files)[-5:]}")
