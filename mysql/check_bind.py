import pymysql
c = pymysql.connect(host='localhost', port=3306, user='root', password='root123')
cur = c.cursor()
cur.execute("SHOW VARIABLES LIKE 'bind_address'")
print(cur.fetchall())
c.close()
print("连接正常")
