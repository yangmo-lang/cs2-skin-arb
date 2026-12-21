@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install --quiet pyinstaller pillow opencc-python-reimplemented pywebview
if errorlevel 1 goto fail
python -m PyInstaller --noconfirm --clean --onefile --windowed --hidden-import PIL.ImageTk --hidden-import PIL._tkinter_finder --hidden-import cs_names --hidden-import buff_login --collect-all opencc --collect-all webview --collect-all pythonnet --collect-all clr_loader --name "CS比價工具" --icon app.ico --add-data "清單範例.txt;." --add-data "presets.json;." --hidden-import cs_presets --hidden-import gui_presets --add-data "app.ico;." gui.py
if errorlevel 1 goto fail
copy /Y "清單範例.txt" "dist\清單範例.txt" >nul
if exist build rmdir /s /q build
if exist "CS比價工具.spec" del /q "CS比價工具.spec"
echo.
echo 完成：dist\CS比價工具.exe
goto :eof
:fail
echo 打包失敗，請確認已安裝 Python 3 並可用 python 指令。
exit /b 1
