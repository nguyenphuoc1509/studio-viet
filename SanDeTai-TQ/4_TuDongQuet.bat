@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Tao lich tu dong quet de tai moi 4 gio (Task Scheduler cua Windows).
echo Lich su duoc tich luy de phat hien de tai MOI va dang TANG HANG.
schtasks /Create /F /SC HOURLY /MO 4 /TN "SanDeTaiTQ" /TR "\"%~dp03_SanDeTai.bat\" --khong-mo"
echo.
echo Xong. Muon tat lich: chay 5_TatTuDong.bat
pause
