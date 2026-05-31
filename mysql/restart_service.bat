@echo off
"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqladmin.exe" -u root -proot123 shutdown
timeout /t 3 /nobreak
net start MySQL80
echo MySQL service started.
