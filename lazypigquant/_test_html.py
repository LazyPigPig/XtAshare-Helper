from realized_pnl import build_realized_pnl_html
html = build_realized_pnl_html()
for name, keyword in [("Chart.js","pnlChart"),("Daily table","\u6309\u65e5"),("Cumulative","\u7d2f\u8ba1\u6536\u76ca")]:
    print(f"{name}: {'OK' if keyword in html else 'FAIL'}")
print(f"HTML: {len(html)} bytes, Tables: {html.count('<table')}/{html.count('</table>')}")
