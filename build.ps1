# Builds dist\ChurchVerse\ChurchVerse.exe  (used by GitHub Actions; also works on any Windows PC with Python 3.12)
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true   # stop on the first failed command (PowerShell 7.3+)
python -m pip install -r requirements.txt pyinstaller==6.16.0 pytest
python tools/build_db.py
try { python tools/build_embeddings.py } catch { Write-Warning "Meaning search could not be built. The app still works without it." }
python -m pytest -q tests
python tools/fetch_models.py
python -m PyInstaller --noconfirm --clean --windowed --name ChurchVerse `
  --add-data "data;data" --add-data "models;models" `
  --collect-data faster_whisper --collect-all ctranslate2 --collect-all onnxruntime `
  --collect-all _sounddevice_data --collect-all zeroconf app.py
Copy-Item README.md dist/ChurchVerse/READ-ME-FIRST.txt
