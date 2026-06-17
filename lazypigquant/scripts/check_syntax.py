"""Fix syntax errors in position_view.py and app.py."""
import re

# ===================== FIX position_view.py =====================
path1 = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\position_view.py"
with open(path1, "r", encoding="utf-8") as f:
    content1 = f.read()

# Fix line 151: max_name_len - missing closing paren on r['name']
old1 = "    max_name_len = max((len(r['name']) for r in records) if records else 10"
new1 = "    max_name_len = max((len(r['name']) for r in records), default=10)"
if old1 in content1:
    content1 = content1.replace(old1, new1, 1)
    print("Fixed position_view.py line 151")
else:
    # Try to find the broken line and fix it
    # The broken line: max_name_len = max((len(r['name']) for r in records) if records else 10
    # Actually the error is: max((len(r['name']) for r in records) if records else 10
    # Should be: max((len(r['name']) for r in records), default=10) if records else 10
    print("WARNING: Could not find exact line 151 pattern in position_view.py")

with open(path1, "w", encoding="utf-8") as f:
    f.write(content1)

# ===================== FIX app.py =====================
path2 = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\app.py"
with open(path2, "r", encoding="utf-8") as f:
    content2 = f.read()

# The today_section string has a problem: the opening `today_section = (` 
# is followed by string fragments that don't properly concatenate.
# Let me find the exact issue.
# Line 209: today_section = (
# Line 210: '    <!-- 今日表现 -->\n'
# This looks fine actually. The issue might be an extra `)` or missing `+`.
# Let me look at the actual file content around line 209-300

print("\n--- app.py around line 205-215 ---")
lines = content2.split("\n")
for i, l in enumerate(lines[204:220], start=205):
    print(f"{i}: {repr(l)}")

print("\n--- app.py around line 256-265 ---")
for i, l in enumerate(lines[255:270], start=256):
    print(f"{i}: {repr(l)}")
