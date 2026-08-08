@echo off
REM ============================================================
REM  check_env.bat — Warfare Survival Suite
REM  Verifies ufbt SDK, Python deps, HackRF tools are present
REM ============================================================

echo.
echo ============================================================
echo   WARFARE SURVIVAL SUITE — Environment Check
echo ============================================================
echo.

SET MISSING=0

REM ── Python ──────────────────────────────────────────────────
echo [Python]
python --version 2>nul && echo   OK: Python found || (echo   MISSING: python not in PATH & SET MISSING=1)
python -c "import numpy" 2>nul && echo   OK: numpy & SET _NP=1 || (echo   MISSING: numpy & SET _NP=0)
python -c "import matplotlib" 2>nul && echo   OK: matplotlib & SET _MPL=1 || (echo   MISSING: matplotlib & SET _MPL=0)
python -c "import scipy" 2>nul && echo   OK: scipy || echo   MISSING: scipy
echo.

REM ── ufbt (Flipper SDK) ───────────────────────────────────────
echo [ufbt / Flipper SDK]
where ufbt 2>nul && echo   OK: ufbt in PATH || (echo   MISSING: ufbt not found & SET MISSING=1)
IF EXIST "%USERPROFILE%\.ufbt\current\sdk_headers" (
    echo   OK: SDK headers found at %USERPROFILE%\.ufbt\current\sdk_headers
) ELSE (
    echo   MISSING: SDK headers not at %USERPROFILE%\.ufbt\current\
    echo   Run: ufbt update
    SET MISSING=1
)
IF EXIST "%USERPROFILE%\.ufbt\current\toolchain\bin\arm-none-eabi-gcc.exe" (
    echo   OK: ARM GCC toolchain found
) ELSE (
    echo   MISSING: ARM GCC toolchain not found under ufbt
    SET MISSING=1
)
echo.

REM ── HackRF ──────────────────────────────────────────────────
echo [HackRF Tools]
where hackrf_info 2>nul && echo   OK: hackrf_info in PATH || echo   NOT FOUND: hackrf tools (install from https://github.com/greatscottgadgets/hackrf/releases)
echo.

REM ── Summary and fix commands ─────────────────────────────────
echo ============================================================
echo   FIXES (run these if anything is missing above)
echo ============================================================
echo.
IF "%_NP%"=="0" (
    echo   numpy/matplotlib missing. Run:
    echo     pip install numpy matplotlib scipy pyserial colorama rich
    echo.
)
echo   ufbt install / SDK update:
echo     pip install ufbt
echo     ufbt update
echo.
echo   HackRF tools (Windows):
echo     winget install GreatScottGadgets.HackRF
echo   or download from:
echo     https://github.com/greatscottgadgets/hackrf/releases
echo.
echo ============================================================
pause
