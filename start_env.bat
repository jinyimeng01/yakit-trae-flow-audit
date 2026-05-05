@echo off
setlocal
:: 设置字符集为 GBK，避免在某些中文 Windows 系统下出现乱码
chcp 936 >nul
color 0A

cd /d "%~dp0"

echo ===================================================
echo       Yakit - Trae 流量转发审计环境 一键启动工具
echo ===================================================
echo.
echo [*] 当前目录: %cd%

:: 检查 Python 环境
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [-] 错误: 未检测到 Python 环境！请先安装 Python。
    pause
    exit /b
)

:: 检查依赖
python -c "import flask" >nul 2>&1
if %errorlevel% neq 0 (
    echo [*] 正在安装必需的依赖 ...
    python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
)

:: 创建存放流量记录的目录
if not exist "traffic_records" (
    echo [*] 创建流量记录目录 traffic_records...
    mkdir traffic_records
)

echo [+] 环境检查完毕，正在启动 Flask 接收端服务...
echo [+] 服务将监听: http://127.0.0.1:8088
echo [+] 保存目录: %cd%\traffic_records
echo.
echo ===================================================
echo    请保持此窗口打开！关闭此窗口将停止流量接收！
echo ===================================================
echo.

:: 启动 Flask 服务
python yakit_forward_server.py

pause
