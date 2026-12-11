"""Backend de Soporte TI: consultas a Windows (CIM), Windows Update, winget y utilidades OEM.

Solo libreria estandar. Todo lo que toca Windows pasa por PowerShell o winget.
"""
from __future__ import annotations

import ctypes
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote_plus

IS_WIN = sys.platform == "win32"
_NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_GUID = re.compile(r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")


# --------------------------------------------------------------------------- base
def is_admin() -> bool:
    if not IS_WIN:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _need_windows() -> None:
    if not IS_WIN:
        raise RuntimeError("Esta funcion solo esta disponible en Windows.")


def _ps_cmd(script: str) -> list[str]:
    prefix = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ProgressPreference='SilentlyContinue';"
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-Command", prefix + script]


def run_ps(script: str, timeout: int = 180) -> str:
    _need_windows()
    p = subprocess.run(_ps_cmd(script), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, creationflags=_NOWIN)
    if p.returncode != 0 and not p.stdout.strip():
        raise RuntimeError((p.stderr or "PowerShell devolvio un error").strip()[:500])
    return p.stdout


def _loads(out: str):
    out = out.strip()
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        starts = [i for i in (out.find("{"), out.find("[")) if i >= 0]
        if not starts:
            raise RuntimeError("Respuesta inesperada de PowerShell: " + out[:200])
        return json.loads(out[min(starts):])


def _as_list(x) -> list:
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def clean_line(raw: str) -> str:
    """Quita retornos de carro y spinners de winget (-, \\, |, /)."""
    s = raw.replace("\r\n", "\n").split("\r")[-1].rstrip("\n").rstrip()
    return "" if s.strip() in {"-", "\\", "|", "/"} else s


def stream_cmd(cmd: list[str], on_line, cancel=None) -> int:
    """Ejecuta cmd mostrando cada linea por on_line. Devuelve el codigo de salida."""
    _need_windows()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", creationflags=_NOWIN)
    for raw in p.stdout:
        if cancel is not None and cancel.is_set():
            p.terminate()
            on_line("Cancelado por el usuario.")
            break
        line = clean_line(raw)
        if line:
            on_line(line)
    return p.wait()


# --------------------------------------------------------------------------- equipo
_SYSINFO_PS = r"""
$ErrorActionPreference='SilentlyContinue'
$cs=Get-CimInstance Win32_ComputerSystem; $bios=Get-CimInstance Win32_BIOS
$bb=Get-CimInstance Win32_BaseBoard; $os=Get-CimInstance Win32_OperatingSystem
$cpu=@(Get-CimInstance Win32_Processor)[0]
$cv=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$fw=(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control').PEFirmwareType
$sb=$null; try{ $sb=[bool](Confirm-SecureBootUEFI) }catch{}
function D($d){ if($d){ $d.ToString('yyyy-MM-dd') } else { '' } }
$o=[ordered]@{
 Name=$cs.Name; Manufacturer=$cs.Manufacturer; Model=$cs.Model; Serial=$bios.SerialNumber
 Domain=$cs.Domain; User=$cs.UserName
 BiosVersion=$bios.SMBIOSBIOSVersion; BiosVendor=$bios.Manufacturer; BiosDate=(D $bios.ReleaseDate)
 FwMode=$(if($fw -eq 2){'UEFI'}elseif($fw -eq 1){'BIOS Legacy'}else{''}); SecureBoot=$sb
 Board=("{0} {1}" -f $bb.Manufacturer,$bb.Product).Trim()
 OsCaption=$os.Caption; OsVersion=$cv.DisplayVersion; OsBuild=("{0}.{1}" -f $os.BuildNumber,$cv.UBR)
 OsArch=$os.OSArchitecture; OsInstall=(D $os.InstallDate); OsBoot=$(if($os.LastBootUpTime){$os.LastBootUpTime.ToString('yyyy-MM-dd HH:mm')}else{''})
 CpuName=($cpu.Name -replace '\s+',' ').Trim(); CpuCores=$cpu.NumberOfCores; CpuThreads=$cpu.NumberOfLogicalProcessors
 RamGB=[math]::Round($cs.TotalPhysicalMemory/1GB,1)
 RamModules=@(Get-CimInstance Win32_PhysicalMemory | ForEach-Object { [pscustomobject]@{GB=[math]::Round($_.Capacity/1GB);MHz=$_.Speed;Maker=($_.Manufacturer+'').Trim()} })
 Gpu=@(Get-CimInstance Win32_VideoController | ForEach-Object { [pscustomobject]@{Name=$_.Name;Driver=$_.DriverVersion} })
 Disks=@(Get-CimInstance Win32_DiskDrive | ForEach-Object { [pscustomobject]@{Model=$_.Model;GB=[math]::Round($_.Size/1GB)} })
 Volumes=@(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object { [pscustomobject]@{Letter=$_.DeviceID;GB=[math]::Round($_.Size/1GB);FreeGB=[math]::Round($_.FreeSpace/1GB)} })
 Net=@(Get-CimInstance Win32_NetworkAdapterConfiguration -Filter "IPEnabled=true" | ForEach-Object { [pscustomobject]@{Desc=$_.Description;IP=(@($_.IPAddress)[0]);MAC=$_.MACAddress} })
}
ConvertTo-Json -InputObject $o -Depth 5 -Compress
"""


def collect_sysinfo() -> dict:
    return _loads(run_ps(_SYSINFO_PS, timeout=90)) or {}


def headline(d: dict) -> dict:
    """Los tres datos grandes de la cabecera."""
    os_name = " ".join(x for x in [d.get("OsCaption"), d.get("OsVersion")] if x)
    return {
        "name": d.get("Name") or "-",
        "bios": d.get("BiosVersion") or "-",
        "os": os_name or "-",
        "os_build": f"Compilacion {d['OsBuild']}" if d.get("OsBuild") else "",
        "bios_sub": " · ".join(x for x in [d.get("BiosVendor"), d.get("BiosDate"), d.get("FwMode")] if x),
        "name_sub": " ".join(x for x in [d.get("Manufacturer"), d.get("Model")] if x),
    }


def sysinfo_sections(d: dict) -> list[tuple[str, list[tuple[str, str]]]]:
    def v(k):
        x = d.get(k)
        return "" if x is None else str(x)

    sb = d.get("SecureBoot")
    sb_txt = "" if sb is None else ("Activado" if sb else "Desactivado")
    mods = _as_list(d.get("RamModules"))
    ram_detail = ", ".join(f"{m.get('GB')} GB" + (f" {m['MHz']} MHz" if m.get("MHz") else "") for m in mods)
    sections = [
        ("Equipo", [("Nombre del equipo", v("Name")), ("Fabricante", v("Manufacturer")),
                    ("Modelo", v("Model")), ("Numero de serie", v("Serial")),
                    ("Dominio / grupo", v("Domain")), ("Usuario", v("User"))]),
        ("BIOS / firmware", [("Version de BIOS", v("BiosVersion")), ("Proveedor", v("BiosVendor")),
                             ("Fecha de BIOS", v("BiosDate")), ("Modo de arranque", v("FwMode")),
                             ("Secure Boot", sb_txt), ("Placa base", v("Board"))]),
        ("Sistema operativo", [("Sistema", v("OsCaption")), ("Version", v("OsVersion")),
                               ("Compilacion", v("OsBuild")), ("Arquitectura", v("OsArch")),
                               ("Instalado el", v("OsInstall")), ("Ultimo arranque", v("OsBoot"))]),
        ("Procesador y memoria", [("Procesador", v("CpuName")),
                                  ("Nucleos / hilos", f"{v('CpuCores')} / {v('CpuThreads')}"),
                                  ("Memoria RAM", f"{v('RamGB')} GB" if d.get("RamGB") is not None else ""),
                                  ("Modulos RAM", ram_detail)]),
        ("Graficos", [(f"GPU {i + 1}", f"{g.get('Name')}  (driver {g.get('Driver')})")
                      for i, g in enumerate(_as_list(d.get("Gpu")))]),
        ("Almacenamiento", [(f"Disco {i + 1}", f"{x.get('Model')}  ({x.get('GB')} GB)")
                            for i, x in enumerate(_as_list(d.get("Disks")))]
         + [(f"Unidad {x.get('Letter')}", f"{x.get('FreeGB')} GB libres de {x.get('GB')} GB")
            for x in _as_list(d.get("Volumes"))]),
        ("Red", [(f"Adaptador {i + 1}", f"{n.get('Desc')}  ·  {n.get('IP') or '-'}  ·  {n.get('MAC') or '-'}")
                 for i, n in enumerate(_as_list(d.get("Net")))]),
    ]
    return [(t, [(k, x) for k, x in rows if x not in ("", " / ", None)]) for t, rows in sections if rows]


def sysinfo_text(d: dict) -> str:
    out = []
    for title, rows in sysinfo_sections(d):
        out.append(f"== {title} ==")
        out += [f"{k:<22}{x}" for k, x in rows]
        out.append("")
    return "\n".join(out)


# --------------------------------------------------------------------------- drivers
_WU_SEARCH_PS = r"""
$ErrorActionPreference='Stop'
$s=New-Object -ComObject Microsoft.Update.Session
$r=$s.CreateUpdateSearcher().Search("IsInstalled=0 and Type='Driver'")
$rows=@($r.Updates | ForEach-Object {
 [pscustomobject]@{Id=$_.Identity.UpdateID; Title=$_.Title; Class=$_.DriverClass; Maker=$_.DriverManufacturer
  Model=$_.DriverModel; Date=$(if($_.DriverVerDate){$_.DriverVerDate.ToString('yyyy-MM-dd')}else{''})
  MB=[math]::Round($_.MaxDownloadSize/1MB,1)} })
ConvertTo-Json -InputObject $rows -Compress
"""

_PNP_PS = r"""
$ErrorActionPreference='SilentlyContinue'
$rows=@(Get-CimInstance Win32_PnPEntity | Where-Object { $_.ConfigManagerErrorCode -ne 0 } | ForEach-Object {
 [pscustomobject]@{Name=$_.Name; Class=$_.PNPClass; Code=$_.ConfigManagerErrorCode; Maker=$_.Manufacturer}})
ConvertTo-Json -InputObject $rows -Compress
"""


def pending_wu_drivers() -> list[dict]:
    rows = []
    for d in _as_list(_loads(run_ps(_WU_SEARCH_PS, timeout=420))):
        rows.append({"iid": "wu:" + d["Id"], "origen": "Windows Update",
                     "dispositivo": d.get("Title") or d.get("Model") or "",
                     "clase": d.get("Class") or "", "fabricante": d.get("Maker") or "",
                     "version": "", "fecha": d.get("Date") or "",
                     "mb": "" if d.get("MB") is None else str(d["MB"])})
    return rows


def problem_devices() -> list[dict]:
    rows = []
    for i, d in enumerate(_as_list(_loads(run_ps(_PNP_PS, timeout=90)))):
        code = d.get("Code")
        why = "sin driver instalado" if code == 28 else f"error de dispositivo, codigo {code}"
        rows.append({"iid": f"pnp:{i}", "origen": "Administrador de dispositivos",
                     "dispositivo": f"{d.get('Name') or 'Dispositivo desconocido'} ({why})",
                     "clase": d.get("Class") or "", "fabricante": d.get("Maker") or "",
                     "version": "", "fecha": "", "mb": ""})
    return rows


def list_pending_drivers(log=lambda s: None) -> list[dict]:
    log("Consultando Windows Update (puede tardar uno o dos minutos)...")
    rows = pending_wu_drivers()
    log(f"Windows Update: {len(rows)} driver(s) pendiente(s).")
    log("Revisando dispositivos con problemas en el Administrador de dispositivos...")
    probs = problem_devices()
    log(f"Dispositivos con problema: {len(probs)}.")
    return rows + probs


def install_wu_drivers(update_ids: list[str], on_line, cancel=None) -> int:
    ids = [i for i in update_ids if _GUID.match(i)]
    if not ids:
        raise ValueError("No hay drivers de Windows Update seleccionados.")
    arr = ",".join(f"'{i}'" for i in ids)
    script = (
        "$ErrorActionPreference='Stop';"
        f"$ids=@({arr});$s=New-Object -ComObject Microsoft.Update.Session;"
        "$r=$s.CreateUpdateSearcher().Search(\"IsInstalled=0 and Type='Driver'\");"
        "$c=New-Object -ComObject Microsoft.Update.UpdateColl;"
        "foreach($u in $r.Updates){if($ids -contains $u.Identity.UpdateID){if(-not $u.EulaAccepted){$u.AcceptEula()};[void]$c.Add($u)}};"
        "if($c.Count -eq 0){'Los drivers seleccionados ya no estan pendientes.';exit 0};"
        "'Descargando '+$c.Count+' driver(s)...';$d=$s.CreateUpdateDownloader();$d.Updates=$c;[void]$d.Download();"
        "'Instalando...';$i=$s.CreateUpdateInstaller();$i.Updates=$c;$res=$i.Install();"
        "$n=@{2='OK';3='OK con advertencias';4='FALLO';5='Cancelado'};"
        "for($k=0;$k -lt $c.Count;$k++){$rc=$res.GetUpdateResult($k).ResultCode;$c.Item($k).Title+' -> '+$n[[int]$rc]};"
        "if($res.RebootRequired){'REQUIERE REINICIO'}"
    )
    return stream_cmd(_ps_cmd(script), on_line, cancel)


# --------------------------------------------------------------------------- winget
def winget_path() -> str | None:
    return shutil.which("winget") if IS_WIN else None


_FOOTER = re.compile(r"^\d+\s+[^\d]*\.\s*$")


def parse_winget_table(text: str) -> list[dict]:
    """Parsea la tabla de `winget upgrade` sin depender del idioma (usa la fila de guiones)."""
    lines = [clean_line(l) for l in text.splitlines()]
    sep = next((i for i, l in enumerate(lines) if re.match(r"^-{8,}\s*$", l)), None)
    if sep is None or sep == 0:
        return []
    header = lines[sep - 1]
    starts = [m.start() for m in re.finditer(r"\S+(?:\s\S+)*", header)]
    if len(starts) < 4:
        return []
    bounds = starts + [None]
    rows = []
    for l in lines[sep + 1:]:
        if not l.strip() or _FOOTER.match(l.strip()):
            break
        cells = [l[bounds[i]:bounds[i + 1]].strip() for i in range(len(starts))]
        if cells[1]:
            rows.append({"name": cells[0], "id": cells[1], "version": cells[2],
                         "available": cells[3], "source": cells[4] if len(cells) > 4 else ""})
    return rows


def winget_list_upgrades(include_unknown: bool = False) -> list[dict]:
    exe = winget_path()
    if not exe:
        raise RuntimeError("winget no esta instalado. Instala 'App Installer' desde Microsoft Store.")
    cmd = [exe, "upgrade", "--accept-source-agreements"]
    if include_unknown:
        cmd.append("--include-unknown")
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=240, creationflags=_NOWIN)
    return parse_winget_table(p.stdout)


def winget_upgrade(ids: list[str] | None, on_line, cancel=None, include_unknown: bool = False) -> int:
    """ids=None actualiza todo; si no, un paquete a la vez. Devuelve cuantos terminaron con error."""
    exe = winget_path()
    if not exe:
        raise RuntimeError("winget no esta instalado.")
    common = ["--silent", "--accept-package-agreements", "--accept-source-agreements"]
    if ids is None:
        extra = ["--include-unknown"] if include_unknown else []
        return 0 if stream_cmd([exe, "upgrade", "--all"] + common + extra, on_line, cancel) == 0 else 1
    fails = 0
    for pid in ids:
        if cancel is not None and cancel.is_set():
            break
        on_line(f"--- {pid} ---")
        rc = stream_cmd([exe, "upgrade", "--id", pid, "--exact"] + common, on_line, cancel)
        if rc != 0:
            fails += 1
            on_line(f"{pid}: termino con codigo {rc}")
    return fails


def winget_install(pkg_id: str, on_line, cancel=None) -> int:
    exe = winget_path()
    if not exe:
        raise RuntimeError("winget no esta instalado.")
    return stream_cmd([exe, "install", "--id", pkg_id, "--exact", "--silent",
                       "--accept-package-agreements", "--accept-source-agreements"], on_line, cancel)


# --------------------------------------------------------------------------- fabricante (OEM)
def detect_vendor(manufacturer: str) -> str:
    m = (manufacturer or "").lower()
    if "dell" in m:
        return "dell"
    if "lenovo" in m:
        return "lenovo"
    if re.search(r"\bhp\b|hewlett", m):
        return "hp"
    if "acer" in m:
        return "acer"
    if "asus" in m:
        return "asus"
    return "otro"


_HP_DIR = os.path.join(tempfile.gettempdir(), "SoporteTI_HPIA")

_PF = [os.environ.get("ProgramFiles", r"C:\Program Files"),
       os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]


def _find_exe(patterns: list[str]) -> str | None:
    for pat in patterns:
        hits = glob.glob(pat, recursive=True)
        if hits:
            return hits[0]
    return None


def oem_profile(manufacturer: str, model: str, serial: str) -> dict:
    """Describe que herramienta oficial usar y como invocarla."""
    vendor = detect_vendor(manufacturer)
    q = quote_plus(f"{manufacturer} {model} drivers")
    prof = {"vendor": vendor, "tool": "", "winget_id": "", "exe": None, "scan": None, "apply": None,
            "gui_exe": None,
            "url": f"https://www.google.com/search?q={q}", "auto": False}
    if vendor == "dell":
        prof.update(tool="Dell Command | Update", winget_id="Dell.CommandUpdate.Universal", auto=True,
                    exe=_find_exe([os.path.join(p, "Dell", "CommandUpdate", "dcu-cli.exe") for p in _PF]),
                    url="https://www.dell.com/support/home/en-us/product-support/servicetag/"
                        f"{quote_plus(serial or '')}/drivers",
                    scan=["/scan"], apply=["/applyUpdates", "-reboot=disable"])
    elif vendor == "hp":
        prof.update(tool="HP Image Assistant", winget_id="HP.ImageAssistant", auto=True,
                    exe=_find_exe([r"C:\SWSetup\**\HPImageAssistant.exe"]
                                  + [os.path.join(p, "HP", "**", "HPImageAssistant.exe") for p in _PF]),
                    url="https://support.hp.com/us-en/drivers",
                    scan=["/Operation:Analyze", "/Action:List", "/Category:Drivers", "/Silent",
                          f"/ReportFolder:{_HP_DIR}"],
                    apply=["/Operation:Analyze", "/Action:Install", "/Category:Drivers", "/Silent",
                           "/AutoCleanup", f"/ReportFolder:{_HP_DIR}"])
    elif vendor == "lenovo":
        prof.update(tool="Lenovo System Update", winget_id="Lenovo.SystemUpdate",
                    gui_exe=_find_exe([os.path.join(p, "Lenovo", "System Update", "tvsu.exe") for p in _PF]),
                    url=f"https://pcsupport.lenovo.com/us/en/search?query={quote_plus(serial or '')}")
    elif vendor == "acer":
        prof.update(tool="Acer Care Center (manual)",
                    url="https://www.acer.com/us-en/support/drivers-and-manuals")
    elif vendor == "asus":
        prof.update(tool="MyASUS (manual)", url="https://www.asus.com/support/download-center/")
    return prof


def run_oem(prof: dict, mode: str, on_line, cancel=None) -> int:
    """mode: 'scan' o 'apply'. Solo para fabricantes con CLI (Dell, HP)."""
    if not prof.get("auto"):
        raise RuntimeError("Este fabricante no tiene modo automatico; usa la herramienta o la pagina oficial.")
    if not prof.get("exe"):
        raise RuntimeError(f"{prof['tool']} no esta instalado. Usa 'Instalar herramienta oficial'.")
    os.makedirs(_HP_DIR, exist_ok=True)
    return stream_cmd([prof["exe"]] + prof[mode], on_line, cancel)


# --------------------------------------------------------------------------- Bitacora TI
def config_path() -> str:
    """Config junto al .exe (o al script) para que viaje en la USB."""
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    return os.path.join(base, "bitacora_ti.json")


def load_config() -> dict:
    try:
        with open(config_path(), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_config(d: dict) -> None:
    try:
        with open(config_path(), "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=2)
    except OSError:
        pass  # USB protegida contra escritura: se pedira de nuevo la proxima vez


def send_to_bitacora(server: str, token: str, payload: dict, timeout: int = 20) -> dict:
    """POST de la ficha al servidor Bitacora TI. Devuelve data o lanza RuntimeError legible."""
    import urllib.error
    import urllib.request
    server = server.strip().rstrip("/")
    if not re.match(r"^https?://[^\s/]+", server):
        raise RuntimeError("Direccion de servidor invalida. Ejemplo: http://10.0.0.5:5000")
    req = urllib.request.Request(server + "/api/importar", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "X-API-Token": token.strip()},
                                 method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # servidor de la LAN: sin proxy
    try:
        with opener.open(req, timeout=timeout) as r:
            j = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error")
        except ValueError:
            msg = None
        raise RuntimeError(msg or f"El servidor respondio HTTP {e.code}")
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"No se pudo conectar con {server}: {getattr(e, 'reason', e)}")
    if not j.get("ok"):
        raise RuntimeError(j.get("error") or "Respuesta inesperada del servidor")
    return j["data"]
