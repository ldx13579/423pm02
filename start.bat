@echo off
echo ========================================
echo     家政服务平台 - 启动脚本
echo ========================================
echo.

echo [1/4] 检查Python环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到Python，请先安装Python 3.8+
    pause
    exit /b 1
)
echo [完成] Python环境已就绪
echo.

echo [2/4] 安装依赖包...
pip install -r requirements.txt -q
if errorlevel 1 (
    echo [警告] 部分依赖安装可能失败，请手动检查
)
echo [完成] 依赖包安装完成
echo.

echo [3/4] 初始化数据库...
set FLASK_APP=run.py
set FLASK_ENV=development

flask db init >nul 2>&1
flask db migrate -m "Initial migration" >nul 2>&1
flask db upgrade >nul 2>&1
flask init-db >nul 2>&1

echo [完成] 数据库初始化完成
echo.

echo [4/4] 初始化测试数据...
python scripts/init_data.py
if errorlevel 1 (
    echo [警告] 测试数据初始化失败
)
echo.

echo ========================================
echo 启动完成！
echo ========================================
echo.
echo 服务地址: http://localhost:5000
echo API文档: http://localhost:5000/api/
echo.
echo 默认账户:
echo   管理员: admin / admin123
echo   普通用户: test_user / 123456
echo   家政人员: test_worker / 123456
echo.
echo 按任意键启动服务...
pause >nul

echo.
echo 启动Flask开发服务器...
flask run --host=0.0.0.0 --port=5000
