@echo off
rem 双击本文件:启动看板并自动打开浏览器(免手敲命令)
cd /d "%~dp0"
start "" http://localhost:8501
.venv\Scripts\python.exe -m streamlit run app.py
pause
