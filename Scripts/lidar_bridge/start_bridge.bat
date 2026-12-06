@echo off
rem 라이다 브릿지를 감시기와 함께 시작한다 (죽거나 멈추면 자동으로 다시 시작). 끄려면 이 창에서 Ctrl+C.
rem python이 PATH에 없으면 아래 python을 전체 경로로 바꾼다. 예: C:\Users\ym167\miniconda3\python.exe
cd /d "%~dp0"
python run_bridge.py %*
echo.
echo 감시기가 끝났습니다. 위 메시지를 확인하세요.
pause
