import pymysql
import sys
sys.stdout.reconfigure(encoding='utf-8')

passwords = ['', 'root', 'root123', '123456', 'mysql', 'admin', '12345678']
for pwd in passwords:
    try:
        conn = pymysql.connect(host='localhost', port=3306, user='root', password=pwd, charset='utf8mb4')
        print(f"[OK] password='{pwd}'")
        conn.close()
        break
    except pymysql.err.OperationalError as e:
        if '1045' in str(e):
            print(f"[WRONG] password='{pwd}'")
        else:
            print(f"[ERROR] password='{pwd}' -> {e}")
            break
