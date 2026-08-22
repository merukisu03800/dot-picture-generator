@echo off
rem Run this on Windows. Builds gui.py into a single exe and zips it.

python -m pip install -r requirements.txt
python -m pip install pyinstaller

rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul
del DotPictureGenerator.zip 2>nul

python -m PyInstaller --onefile --noconsole --name DotPictureGenerator gui.py
if errorlevel 1 goto :error

powershell -Command "Compress-Archive -Path dist\DotPictureGenerator.exe -DestinationPath DotPictureGenerator.zip -Force"

echo.
echo Done: distribute DotPictureGenerator.zip
goto :eof

:error
echo Build failed.
exit /b 1
