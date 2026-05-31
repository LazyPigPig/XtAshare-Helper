@echo off
start "" "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe" --defaults-file="C:\ProgramData\MySQL\MySQL Server 8.0\my.ini" --init-file="C:\Users\Administrator\WorkBuddy\Claw\init_reset.sql"
echo MySQL started with init-file, waiting 8 seconds...
timeout /t 8 /nobreak
echo Now checking connection...
"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -proot123 -e "SELECT 'connected' AS status;"
echo Done.
