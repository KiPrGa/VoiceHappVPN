# VoiceHappVPN

Windows desktop helper that switches the current Windows user's system proxy between direct access and HAPP's local HTTP inbound. It includes a dark dashboard, system-tray controls, and optional offline speech recognition with Vosk.

## What it controls

The app points Windows Internet Settings (WinINET) at HAPP's local HTTP endpoint, such as `127.0.0.1:PORT`, after checking that the loopback port accepts connections. “Direct” disables the Windows proxy, PAC URL, and auto-detect settings. Before the first switch, the app saves the previous proxy settings so they can be restored from Settings.

This is a system-proxy switch, not a full-tunnel VPN. Apps that ignore Windows system proxy settings, including some games and UDP-based software, may continue to connect directly. HAPP must already be connected and its HTTP inbound must remain available.

## Run from source

Use Python 3.12 or newer on Windows. In PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

For voice control, install a Vosk model separately from the [official model list](https://alphacephei.com/vosk/models), extract it, then choose its folder in Settings. Keep the model path ASCII-only on Windows (for example, `C:\VoskModels\vosk-model-small-ru-0.22`); the Vosk native library may fail to load a model from a path containing Cyrillic characters. The model is not committed or bundled in the release.

To connect HAPP, enable `Enable HTTP inbound` in HAPP and bind it to `127.0.0.1`. In the app's Settings, use “Import current Windows proxy” if HAPP has set a local system proxy, or enter the HTTP endpoint manually. The app checks the port before switching Windows.

Voice phrases default to “Включи VPN”/“VPN” (use HAPP), “Выключи VPN” (direct), and “Статус VPN” (speak current proxy mode). Recognition runs locally; audio is not sent to a service.

## Build the EXE

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build.ps1
```

The executable is written to `dist\VoiceVPNAssistant.exe`. The PyInstaller build includes application dependencies and the app icon. The Vosk speech model remains external.

## Data and privacy

Settings and logs are stored under `%APPDATA%\VoiceVPNAssistant`. They are local runtime data and are not part of this repository.
