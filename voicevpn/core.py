"""Windows VPN integration and app services. VPN state is verified independently."""
from __future__ import annotations
import json, logging, os, subprocess, sys, threading, winreg, socket, ctypes
import base64
from dataclasses import dataclass, asdict
from pathlib import Path

APP = "VoiceVPNAssistant"
BASE = Path(os.environ.get("APPDATA", Path.home())) / APP
BASE.mkdir(parents=True, exist_ok=True)
CONFIG = BASE / "settings.json"
LOG = BASE / "assistant.log"
logging.basicConfig(filename=LOG, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

@dataclass
class Settings:
    client: str = "Не выбран"
    client_path: str = ""
    connect_command: list[str] | None = None
    disconnect_command: list[str] | None = None
    adapter_keyword: str = ""
    proxy_server: str = ""
    proxy_bypass: str = "<local>"
    proxy_backup: dict | None = None
    keyword_on: str = "включи vpn"
    keyword_off: str = "выключи vpn"
    keyword_status: str = "статус vpn"
    model_path: str = str(BASE / "model")
    language: str = "ru"
    ui_language: str = "ru"
    sensitivity: float = 0.55
    microphone: str = ""
    listen: bool = False
    autostart: bool = False
    notifications: bool = True
    run_in_background: bool = True

def load_settings() -> Settings:
    try:
        return Settings(**json.loads(CONFIG.read_text(encoding="utf-8")))
    except Exception:
        return Settings()

def save_settings(s: Settings):
    CONFIG.write_text(json.dumps(asdict(s), ensure_ascii=False, indent=2), encoding="utf-8")

def find_clients():
    pf86 = os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")
    candidates = [
        ("HAPP", Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "FlyFrogLLC/Happ/Happ.exe"),
        ("HAPP", Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/HAPP/HAPP.exe"),
        ("v2rayN", Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "v2rayN/v2rayN.exe"),
        ("v2rayN", Path(os.environ.get("LOCALAPPDATA", "")) / "v2rayN/v2rayN.exe"),
        ("v2rayTun", Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "v2rayTun/v2rayTun.exe"),
        ("v2rayTun", Path(pf86) / "v2RayTun/v2RayTun.exe"),
        ("v2rayTun", Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/v2RayTun/v2RayTun.exe"),
    ]
    return [(n, str(p)) for n, p in candidates if p.exists()]

def resolve_vosk_model(path: str) -> Path:
    """Accept either the model folder itself or a parent containing the extracted model."""
    root = Path(path).expanduser()
    if not root.is_dir():
        raise RuntimeError(f"Папка модели не найдена: {root}. Скачайте и распакуйте модель Vosk, затем выберите её папку.")
    def valid(p): return (p / "am" / "final.mdl").is_file() and (p / "conf" / "model.conf").is_file()
    if valid(root): return root
    for candidate in root.iterdir():
        if candidate.is_dir() and valid(candidate): return candidate
    raise RuntimeError(f"В папке {root} не найдена модель Vosk (ожидаются am/final.mdl и conf/model.conf). Возможно, архив не распакован или выбрана не та вложенная папка.")

def list_adapters():
    if os.name != "nt": return []
    try:
        script = "Get-NetAdapter | Where-Object Status -eq 'Up' | Select-Object -ExpandProperty Name"
        out = subprocess.check_output(["powershell", "-NoProfile", "-Command", script], text=True, timeout=5, creationflags=0x08000000)
        return [x.strip() for x in out.splitlines() if x.strip()]
    except Exception:
        logging.exception("Adapter enumeration failed")
        return []

class VPNController:
    def __init__(self, settings: Settings): self.s = settings
    def connected(self):
        key = self.s.adapter_keyword.strip().lower()
        return bool(key and any(key in a.lower() for a in list_adapters()))
    def _run(self, command):
        if not command: return False, "Команда управления не настроена для этого клиента."
        exe = self.s.client_path
        args = [str(x).replace("{exe}", exe) for x in command]
        if args and args[0] == "{exe}": args[0] = exe
        if args and args[0] != exe and not Path(args[0]).is_absolute(): args.insert(0, exe)
        try:
            subprocess.Popen(args, cwd=str(Path(exe).parent) if exe else None, close_fds=True, creationflags=0x08000000)
            return True, "Команда отправлена; проверяю состояние адаптера."
        except Exception as e:
            logging.exception("VPN command failed")
            return False, f"Не удалось выполнить команду: {e}"
    def connect(self):
        if self.connected(): return True, "VPN уже подключён."
        if not self.s.client_path or not Path(self.s.client_path).is_file(): return False, "Выберите корректный EXE-файл VPN-клиента."
        if not self.s.connect_command:
            try: os.startfile(self.s.client_path)
            except Exception as e: return False, f"Не удалось открыть клиент: {e}"
            return False, "Клиент открыт, но автоматическое подключение не настроено. Подключение не подтверждено."
        ok, msg = self._run(self.s.connect_command)
        return ok, msg + (" Статус появится после обнаружения адаптера." if ok else "")
    def disconnect(self):
        if not self.connected(): return True, "VPN отключён (адаптер не активен)."
        if not self.s.disconnect_command: return False, "Отключение не настроено: укажите документированную команду клиента."
        return self._run(self.s.disconnect_command)

def set_autostart(enabled: bool):
    if os.name != "nt": return
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
    try:
        if enabled:
            command = f'"{sys.executable}"' if getattr(sys,"frozen",False) else f'"{sys.executable}" "{Path(__file__).resolve().parents[1] / "main.py"}"'
            winreg.SetValueEx(key, APP, 0, winreg.REG_SZ, command)
        else:
            try: winreg.DeleteValue(key, APP)
            except FileNotFoundError: pass
    finally: winreg.CloseKey(key)

class WindowsProxyController:
    """Switch the current Windows user's WinINET system proxy to a loopback HAPP listener."""
    VALUES = ("ProxyEnable", "ProxyServer", "ProxyOverride", "AutoConfigURL", "AutoDetect")
    KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    def __init__(self, settings: Settings): self.s=settings
    def _read(self):
        result={}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,self.KEY,0,winreg.KEY_QUERY_VALUE) as key:
            for name in self.VALUES:
                try: result[name]=winreg.QueryValueEx(key,name)[0]
                except FileNotFoundError: result[name]=None
        return result
    def current_proxy_address(self):
        """Read (never change) the current Windows proxy; support only one loopback endpoint."""
        try:
            current=self._read()
            value=str(current.get("ProxyServer") or "").strip()
            if not value: return None
            if "=" in value:
                parts={}
                for item in value.split(";"):
                    if "=" in item:
                        k,v=item.split("=",1); parts[k.strip().lower()]=v.strip()
                value=parts.get("http") or parts.get("https") or ""
                if not value: return None
            host,sep,port=value.rpartition(":")
            if not sep or host.lower() not in ("127.0.0.1","localhost","::1") or not port.isdigit(): return None
            return value
        except Exception:
            logging.exception("Could not read current Windows proxy endpoint")
            return None
    def _write(self, values):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,self.KEY) as key:
            for name in self.VALUES:
                val=values.get(name)
                if val is None:
                    try: winreg.DeleteValue(key,name)
                    except FileNotFoundError: pass
                else:
                    kind=winreg.REG_DWORD if name in ("ProxyEnable","AutoDetect") else winreg.REG_SZ
                    winreg.SetValueEx(key,name,0,kind,val)
        self._refresh_windows()
    @staticmethod
    def _refresh_windows():
        try:
            wininet=ctypes.WinDLL("wininet",use_last_error=True)
            wininet.InternetSetOptionW(None,39,None,0) # INTERNET_OPTION_SETTINGS_CHANGED
            wininet.InternetSetOptionW(None,37,None,0) # INTERNET_OPTION_REFRESH
            ctypes.windll.user32.SendMessageTimeoutW(0xffff,0x001A,0,"Internet Settings",2,3000,None)
        except Exception: logging.exception("Could not broadcast proxy setting change")
    def _endpoint(self):
        address=(self.s.proxy_server or "").strip()
        if not address: raise RuntimeError("Укажите локальный адрес и порт HTTP-прокси HAPP в настройках.")
        if "://" in address or "/" in address or "=" in address or ";" in address:
            raise RuntimeError("Введите только адрес host:port, без http:// и дополнительных схем.")
        host,sep,port_text=address.rpartition(":")
        if not sep or not host or not port_text.isdigit() or not (1<=int(port_text)<=65535):
            raise RuntimeError("Адрес прокси должен быть в формате 127.0.0.1:порт.")
        if host.lower() not in ("127.0.0.1","localhost","::1"):
            raise RuntimeError("Разрешён только локальный адрес HAPP (localhost/127.0.0.1), чтобы не перенаправлять весь системный трафик неизвестному прокси.")
        return host,int(port_text),address
    def is_happ_proxy(self):
        try:
            state=self._read()
            return bool(state.get("ProxyEnable") and state.get("ProxyServer")==self.s.proxy_server)
        except Exception: return False
    def use_happ(self):
        if os.name!="nt": return False,"Переключение прокси Windows доступно только в Windows."
        try:
            host,port,address=self._endpoint()
            with socket.create_connection((host,port),timeout=1.5): pass
            current=self._read()
            if not self.s.proxy_backup:
                self.s.proxy_backup=current
            target={"ProxyEnable":1,"ProxyServer":address,"ProxyOverride":self.s.proxy_bypass or "<local>","AutoConfigURL":"","AutoDetect":0}
            self._write(target)
            save_settings(self.s)
            return True,f"Системный прокси Windows переключён на HAPP ({address}). Это действует только для программ, использующих системный прокси."
        except (OSError,ConnectionError) as e:
            return False,f"Не удалось подключиться к локальному прокси HAPP {self.s.proxy_server}: {e}. Сначала включите подключение в HAPP и проверьте его локальный порт."
        except Exception as e:
            logging.exception("Could not switch Windows to HAPP proxy")
            return False,f"Не удалось включить прокси HAPP: {e}"
    def use_direct(self):
        if os.name!="nt": return False,"Переключение прокси Windows доступно только в Windows."
        try:
            current=self._read(); current["ProxyEnable"]=0; current["AutoConfigURL"]=""; current["AutoDetect"]=0
            self._write(current)
            return True,"Системный прокси Windows выключен: прямое подключение."
        except Exception as e:
            logging.exception("Could not switch Windows to direct connection")
            return False,f"Не удалось выключить прокси Windows: {e}"
    def restore_previous(self):
        if not self.s.proxy_backup: return False,"Нет сохранённых исходных настроек прокси для восстановления."
        try:
            current=self._read()
            if current.get("ProxyServer") not in (self.s.proxy_server,self.s.proxy_backup.get("ProxyServer")):
                return False,"Прокси Windows изменён другой программой после сохранения исходных настроек. Не стал перезаписывать её изменения."
            self._write(self.s.proxy_backup)
            self.s.proxy_backup=None
            save_settings(self.s)
            return True,"Исходные настройки прокси Windows восстановлены."
        except Exception as e:
            logging.exception("Could not restore original Windows proxy settings")
            return False,f"Не удалось восстановить исходные настройки: {e}"
    def status(self):
        try:
            state=self._read()
            if self.s.proxy_server and state.get("ProxyEnable") and state.get("ProxyServer")==self.s.proxy_server: return "Через HAPP"
            if state.get("ProxyEnable"): return "Другой системный прокси"
            if state.get("AutoConfigURL") or state.get("AutoDetect"): return "Автопрокси Windows"
            return "Напрямую"
        except Exception: return "Статус прокси недоступен"

def speak_local(text: str):
    """Use built-in Windows Speech API; status text stays on-device."""
    if os.name != "nt": return
    encoded=base64.b64encode(text.encode("utf-16le")).decode("ascii")
    script=f"Add-Type -AssemblyName System.Speech; $t=[Text.Encoding]::Unicode.GetString([Convert]::FromBase64String('{encoded}')); $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak($t)"
    try: subprocess.Popen(["powershell","-NoProfile","-WindowStyle","Hidden","-Command",script],creationflags=0x08000000)
    except Exception: logging.exception("Local speech output failed")

class SpeechListener:
    """Vosk microphone reader, offline only; callbacks contain recognized text."""
    def __init__(self, settings, callback, status): self.s=settings; self.callback=callback; self.status=status; self.stop_event=threading.Event(); self.thread=None
    def start(self):
        if self.thread and self.thread.is_alive(): return
        self.stop_event.clear(); self.thread=threading.Thread(target=self._run, daemon=True); self.thread.start()
    def stop(self): self.stop_event.set()
    def _run(self):
        try:
            import sounddevice as sd
            from vosk import Model, KaldiRecognizer
            model_path=resolve_vosk_model(self.s.model_path)
            model=Model(str(model_path)); rec=KaldiRecognizer(model, 16000)
            import queue
            q=queue.Queue()
            def audio(indata, frames, time, status): q.put(bytes(indata))
            device = self.s.microphone if self.s.microphone else None
            with sd.RawInputStream(samplerate=16000, blocksize=8000, device=device, dtype="int16", channels=1, callback=audio):
                self.status("Микрофон активен · распознавание локально")
                while not self.stop_event.is_set():
                    data=q.get()
                    if rec.AcceptWaveform(data):
                        txt=json.loads(rec.Result()).get("text", "")
                        if txt: self.callback(txt)
        except Exception as e:
            logging.exception("Speech listener failed")
            self.s.listen=False
            if isinstance(e, ModuleNotFoundError):
                detail=f"Не установлена библиотека {e.name}. Установите зависимости: python -m pip install -r requirements.txt"
            elif isinstance(e, OSError) and "PortAudio" in str(e):
                detail=f"Не удалось открыть аудиоустройство (PortAudio): {e}. Проверьте микрофон и его доступ в настройках конфиденциальности Windows."
            else:
                detail=str(e)
            self.status(f"Голос недоступен: {detail}")
