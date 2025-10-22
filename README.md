# 💡 Mnemosyne Setup & Build Guide

Mnemosyne is a local assistant application designed for speech and text processing. This guide helps you get it up and running quickly on Windows.

---

## ✅ Requirements

- **Python 3.11** 
- **FFmpeg** (must be added to your system PATH)
- **PyInstaller** (for building the executable)

---

## 📦 Installation

1. **Install Python 3.11**  
   Download and install Python 3.11 from:  
   👉 https://www.python.org/downloads/release/python-3110/  
   Make sure to check “Add Python to PATH” during installation.

2. **Clone this repository** (or download it)  
   ```bash
   git clone https://github.com/your-user/mnemosyne.git
   cd mnemosyne
   ```

3. **Create a virtual environment**  
   ```bash
   python -m venv .venv
   .\.venv\Scripts\activate
   ```

4. **Install dependencies**  
   ```bash
   pip install -r requirements.txt
   ```

---

## 🎨 FFmpeg Installation

Mnemosyne requires FFmpeg for audio processing. If it's missing or misconfigured, you'll see errors like:
```
FileNotFoundError: [WinError 2] The system cannot find the file specified
```

### How to Fix It:

1. Download FFmpeg from:  
   👉 https://www.gyan.dev/ffmpeg/builds/

2. Extract it (e.g., to `C:\ffmpeg-7.1.1-full_build\`)

3. Add FFmpeg to your system `PATH`:
   - Press `Win + S` → type **"Environment Variables"** → open **"Edit the system environment variables"**
   - Click **"Environment Variables…"**
   - Under **System variables**, find `Path`, click **Edit**
   - Add:  
     ```
     C:\ffmpeg-7.1.1-full_build\bin
     ```
   - Click OK on all windows.

4. Restart PowerShell or your terminal, then test:
   ```bash
   ffmpeg -version
   ```

If you still have issues, try this temporary fix:
```powershell
$env:Path += ";C:\ffmpeg-7.1.1-full_build\bin"
```

---

## 🛠 Building Mnemosyne

1. **Install PyInstaller**
   ```bash
   pip install pyinstaller
   ```

2. **Build the executable**
   ```bash
   pyinstaller mnemosyne.spec
   ```

The output will be in the `dist/` folder.

---

## 💬 Troubleshooting

- ❌ **Whisper throws a FileNotFoundError**  
  Make sure `ffmpeg` is in your PATH and the terminal sees it (`ffmpeg -version`).

- ❌ **PyInstaller fails with missing modules**  
  Double-check your virtual environment is activated, and re-run:
  ```bash
  pip install -r requirements.txt
  ```

---

## 📁 Folder Structure (simplified)

```
mnemosyne/
│
├── src/
├── requirements.txt
├── mnemosyne.spec
└── README.md
```

---

## 💡 Enjoy using Mnemosyne!

