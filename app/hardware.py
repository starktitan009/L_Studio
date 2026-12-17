"""Hardware scan for Lawlite Studio.

Reads CPU, RAM (size/type/speed), GPU (dedicated VRAM vs integrated), the SSD that holds the
Ollama models and free disk space. Uses PowerShell/CIM (wmic is removed on recent Windows 11),
nvidia-smi when present, and the Windows registry for AMD/Intel dedicated VRAM.
Every probe is wrapped so a failure only leaves that field empty.
"""
import os, re, json, time, shutil, subprocess, platform
from pathlib import Path
import psutil
from config import HW_PATH

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GB = 1024 ** 3
STALE_DAYS = 30
MEM_TYPES = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 27: "LPDDR", 28: "LPDDR2",
             29: "LPDDR3", 30: "LPDDR4", 34: "DDR5", 35: "LPDDR5"}


def _run(args, timeout=15):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW, encoding="utf-8", errors="replace")
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _ps_json(cmd):
    """Run a PowerShell query and return a list of dicts (empty on non-Windows or failure)."""
    if os.name != "nt":
        return []
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + cmd + " | ConvertTo-Json -Compress"
    out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
    if not out:
        return []
    try:
        data = json.loads(out)
    except ValueError:
        return []
    return data if isinstance(data, list) else [data]


def model_dir():
    env = os.environ.get("OLLAMA_MODELS")
    return Path(env) if env else Path.home() / ".ollama" / "models"


def _cpu_name():
    rows = _ps_json("Get-CimInstance Win32_Processor | Select-Object -First 1 Name")
    if rows and rows[0].get("Name"):
        return re.sub(r"\s+", " ", str(rows[0]["Name"])).strip()
    if os.path.exists("/proc/cpuinfo"):
        try:
            for line in open("/proc/cpuinfo", encoding="utf-8", errors="replace"):
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or "Unknown CPU"


def _memory():
    mods = _ps_json("Get-CimInstance Win32_PhysicalMemory | "
                    "Select-Object Capacity,Speed,ConfiguredClockSpeed,SMBIOSMemoryType")
    speed = 0; mtype = ""
    for m in mods:
        try:
            speed = max(speed, int(m.get("ConfiguredClockSpeed") or m.get("Speed") or 0))
            mtype = mtype or MEM_TYPES.get(int(m.get("SMBIOSMemoryType") or 0), "")
        except (TypeError, ValueError):
            continue
    n = len(mods)
    bw = None
    if speed:
        bus_bits = 128 if n >= 2 else 64      # assumption: dual-channel / 128-bit in most laptops
        bw = round(speed * bus_bits / 8 / 1000, 1)   # theoretical GB/s
    return {"modules": n, "speed_mts": speed, "type": mtype, "bandwidth_gbps": bw}


def _classify(name):
    n = name.lower()
    if any(x in n for x in ("microsoft basic", "remote", "virtual", "parsec", "indirect", "displaylink", "vmware")):
        return None
    if "nvidia" in n or "geforce" in n or "quadro" in n or re.search(r"\brtx\b", n):
        return "nvidia"
    if re.search(r"arc\W*(pro\W*)?[ab]\d{3}", n):
        return "discrete"                       # Intel Arc A/B-series cards
    if "intel" in n:
        return "integrated"
    if "amd" in n or "radeon" in n:
        if re.search(r"\brx\b|\bpro w|\bpro v|\bfirepro|\binstinct", n):
            return "discrete"
        return "integrated"                     # e.g. Radeon 780M / 890M / Vega graphics
    return "integrated"


def _vendor(name):
    n = name.lower()
    for key, v in (("nvidia", "NVIDIA"), ("geforce", "NVIDIA"), ("amd", "AMD"), ("radeon", "AMD"), ("intel", "Intel")):
        if key in n:
            return v
    return ""


def _registry_vram_gb(name):
    """Dedicated VRAM from the display-adapter registry key (accurate above 4 GB, unlike AdapterRAM)."""
    if os.name != "nt":
        return None
    try:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            for i in range(64):
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                try:
                    with winreg.OpenKey(root, sub) as k:
                        desc = winreg.QueryValueEx(k, "DriverDesc")[0]
                        if desc.strip().lower() != name.strip().lower():
                            continue
                        val = winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0]
                        if isinstance(val, (bytes, bytearray)):
                            val = int.from_bytes(val, "little")
                        if val:
                            return round(int(val) / GB, 1)
                except OSError:
                    continue
    except Exception:
        pass
    return None


def _gpus():
    found = []
    smi = shutil.which("nvidia-smi")
    if smi:
        out = _run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2 and parts[1].replace(".", "").isdigit():
                found.append({"name": parts[0], "vram_gb": round(float(parts[1]) / 1024, 1),
                              "kind": "dedicated", "vendor": "NVIDIA"})
    for v in _ps_json("Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM"):
        name = str(v.get("Name") or "").strip()
        kind = _classify(name) if name else None
        if kind is None:
            continue
        low = name.lower()
        if any(low in f["name"].lower() or f["name"].lower() in low for f in found):
            continue                                       # already reported by nvidia-smi
        if kind in ("nvidia", "discrete"):
            vram = _registry_vram_gb(name)
            if vram is None:
                ar = int(v.get("AdapterRAM") or 0)
                vram = round(ar / GB, 1) if 0 < ar < 4 * GB - 1 else None   # 32-bit field caps at 4 GB
            found.append({"name": name, "vram_gb": vram or 0.0, "kind": "dedicated", "vendor": _vendor(name),
                          "vram_uncertain": vram is None})
        else:
            found.append({"name": name, "vram_gb": 0.0, "kind": "integrated", "vendor": _vendor(name)})
    return found


def _disk(mdir):
    info = {"model_dir": str(mdir), "name": "", "media": "", "bus": "", "free_gb": None, "total_gb": None}
    probe = mdir if mdir.exists() else Path.home()
    try:
        u = shutil.disk_usage(str(probe))
        info["free_gb"] = round(u.free / GB, 1); info["total_gb"] = round(u.total / GB, 1)
    except OSError:
        pass
    if os.name == "nt":
        physical = _ps_json("Get-PhysicalDisk | Select-Object FriendlyName,MediaType,BusType")
        chosen = None
        drive = (probe.drive or "C:")[:1]
        if re.match(r"[A-Za-z]", drive):
            mapped = _ps_json(f"Get-Partition -DriveLetter {drive} | Get-Disk | Select-Object FriendlyName")
            if mapped and mapped[0].get("FriendlyName"):
                chosen = next((d for d in physical if d.get("FriendlyName") == mapped[0]["FriendlyName"]), None)
        chosen = chosen or (physical[0] if physical else None)
        if chosen:
            info["name"] = str(chosen.get("FriendlyName") or ""); info["media"] = str(chosen.get("MediaType") or "")
            info["bus"] = str(chosen.get("BusType") or "")
    return info


def detect():
    """Full scan. Takes a few seconds on Windows (PowerShell). Call from a worker thread."""
    vm = psutil.virtual_memory()
    mem = _memory()
    gpus = _gpus()
    mdir = model_dir()
    disk = _disk(mdir)
    dedicated = [g for g in gpus if g["kind"] == "dedicated" and (g.get("vram_gb") or 0) > 0]
    hw = {
        "scanned_at": time.time(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu_name": _cpu_name(),
        "cores_physical": psutil.cpu_count(logical=False) or 0,
        "cores_logical": psutil.cpu_count(logical=True) or 0,
        "ram_total_gb": round(vm.total / GB, 1),
        "ram_free_gb": round(vm.available / GB, 1),
        "ram_type": mem["type"], "ram_speed_mts": mem["speed_mts"], "ram_modules": mem["modules"],
        "ram_bw_gbps": mem["bandwidth_gbps"],
        "gpus": gpus,
        "dedicated_vram_gb": max((g["vram_gb"] for g in dedicated), default=0.0),
        "gpu_class": "dedicated" if dedicated else ("integrated" if gpus else "none"),
        "disk_name": disk["name"], "disk_media": disk["media"], "disk_bus": disk["bus"],
        "disk_free_gb": disk["free_gb"], "disk_total_gb": disk["total_gb"], "model_dir": disk["model_dir"],
    }
    save(hw)
    return hw


def save(hw):
    try:
        HW_PATH.write_text(json.dumps(hw, indent=2), encoding="utf-8")
    except OSError:
        pass


def load_cached():
    try:
        data = json.loads(HW_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and "ram_total_gb" in data else None
    except Exception:
        return None


def is_stale(hw):
    return not hw or (time.time() - float(hw.get("scanned_at", 0))) > STALE_DAYS * 86400


def gpu_text(hw):
    gpus = hw.get("gpus") or []
    if not gpus:
        return "No GPU detected"
    parts = []
    for g in gpus:
        if g["kind"] == "dedicated":
            v = g.get("vram_gb") or 0
            parts.append(f"{g['name']} ({v:g} GB VRAM{'?' if g.get('vram_uncertain') else ''})")
        else:
            parts.append(f"{g['name']} (integrated, shares system RAM)")
    return " + ".join(parts)


def summary_line(hw):
    if not hw:
        return "Hardware not scanned yet."
    ram = f"{hw.get('ram_total_gb', 0):g} GB RAM"
    kind = " ".join(x for x in (hw.get("ram_type"), f"{hw['ram_speed_mts']} MT/s" if hw.get("ram_speed_mts") else "") if x)
    if kind:
        ram += f" ({kind})"
    disk = " ".join(x for x in (hw.get("disk_bus"), hw.get("disk_media")) if x)
    free = f"{hw['disk_free_gb']:g} GB free" if hw.get("disk_free_gb") is not None else ""
    return " · ".join(x for x in (hw.get("cpu_name"), ram, gpu_text(hw), (disk + (" " if disk and free else "") + free).strip()) if x)


def describe(hw):
    """Multi-line human-readable report."""
    if not hw:
        return "Hardware not scanned yet."
    lines = [f"CPU      {hw.get('cpu_name')}  ({hw.get('cores_physical')} cores / {hw.get('cores_logical')} threads)"]
    ram = f"{hw.get('ram_total_gb'):g} GB total, {hw.get('ram_free_gb'):g} GB free right now"
    if hw.get("ram_type") or hw.get("ram_speed_mts"):
        ram += f"  ({hw.get('ram_type', '')} {hw.get('ram_speed_mts') or '?'} MT/s"
        if hw.get("ram_bw_gbps"):
            ram += f", ~{hw['ram_bw_gbps']:g} GB/s theoretical"
        ram += ")"
    lines.append(f"RAM      {ram}")
    lines.append(f"GPU      {gpu_text(hw)}")
    disk = " ".join(x for x in (hw.get("disk_name"), hw.get("disk_bus"), hw.get("disk_media")) if x) or "unknown drive"
    free = f"{hw['disk_free_gb']:g} GB free" if hw.get("disk_free_gb") is not None else "free space unknown"
    lines.append(f"Storage  {disk}, {free}")
    lines.append(f"Models   {hw.get('model_dir')}")
    return "\n".join(lines)
