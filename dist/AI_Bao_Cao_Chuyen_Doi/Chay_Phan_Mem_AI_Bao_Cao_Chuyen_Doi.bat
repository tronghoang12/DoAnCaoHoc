@echo off
chcp 65001 >nul
title AI BAO CAO CHUYEN DOI - MP TRANSFORMATION
echo ======================================================================
echo   DANG KHOI DONG PHAN MEM: AI BAO CAO CHUYEN DOI (MP TRANSFORMATION)
echo   He thong Phan tich Bao cao Thuong nien theo 06 Tru cot - 18 Chi bao DTI
echo ======================================================================
cd /d "%~dp0"
if exist "AI_Bao_Cao_Chuyen_Doi\AI_Bao_Cao_Chuyen_Doi.exe" (
    start "" "AI_Bao_Cao_Chuyen_Doi\AI_Bao_Cao_Chuyen_Doi.exe"
    exit /b 0
)
if exist "AI_Bao_Cao_Chuyen_Doi.exe" (
    start "" "AI_Bao_Cao_Chuyen_Doi.exe"
    exit /b 0
)
if exist "AI_Bao_Cao_Chuyen_Doi_Standalone.html" (
    start "" "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
    exit /b 0
)
