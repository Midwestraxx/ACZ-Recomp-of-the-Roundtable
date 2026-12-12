"""Record a running game over time without pausing it (Windows x64).

  python tools/debug/dev.py watchtime <pid> <log> <out.csv> [--every 2] [--minutes 60]

One row every few seconds: the title bar's rates, processor and graphics load,
processor speed relative to its base clock, memory, power, and what the game's
log gained since the last row.  Reads counters and the log only: no thread is
suspended and the game's memory is not read.  Ends when the game does."""
import ctypes as C
import ctypes.wintypes as W
import re
import sys
import time

k32 = C.WinDLL("kernel32", use_last_error=True)
u32 = C.WinDLL("user32", use_last_error=True)
pdh = C.WinDLL("pdh")
k32.OpenProcess.restype = k32.OpenThread.restype = W.HANDLE
k32.CreateToolhelp32Snapshot.restype = W.HANDLE
for fn in (k32.GetThreadTimes, k32.GetProcessTimes):
    fn.argtypes = (W.HANDLE,) + (C.c_void_p,) * 4
k32.GetSystemTimes.argtypes = (C.c_void_p,) * 3
k32.CloseHandle.argtypes = (W.HANDLE,)
u32.GetForegroundWindow.restype = W.HWND
u32.GetWindowThreadProcessId.argtypes = (W.HWND, C.c_void_p)
u32.GetWindowTextW.argtypes = (W.HWND, W.LPWSTR, C.c_int)
u32.IsIconic.argtypes = u32.IsWindowVisible.argtypes = (W.HWND,)
ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u32.EnumWindows.argtypes = (ENUM, W.LPARAM)


class THREADENTRY32(C.Structure):
    _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("tid", W.DWORD),
                ("pid", W.DWORD), ("pri", W.LONG), ("delta", W.LONG), ("flags", W.DWORD)]


class MEMSTAT(C.Structure):
    _fields_ = [("length", W.DWORD), ("load", W.DWORD)] + [
        (n, C.c_uint64) for n in ("total", "avail", "tpf", "apf", "tv", "av", "ave")]


class PROCMEM(C.Structure):
    _fields_ = [("cb", W.DWORD), ("faults", W.DWORD)] + [
        (n, C.c_size_t) for n in ("peakws", "ws", "qpp", "qp", "qnp", "qn", "pf",
                                  "peakpf", "private")]


class POWER(C.Structure):
    _fields_ = [("ac", C.c_ubyte), ("flag", C.c_ubyte), ("percent", C.c_ubyte),
                ("saver", C.c_ubyte), ("life", W.DWORD), ("full", W.DWORD)]


class VALUE(C.Structure):
    _fields_ = [("status", W.DWORD), ("value", C.c_double)]


class ITEM(C.Structure):
    _fields_ = [("name", W.LPWSTR), ("fmt", VALUE)]


k32.K32GetProcessMemoryInfo.argtypes = (W.HANDLE, C.c_void_p, W.DWORD)

query = C.c_void_p()
pdh.PdhOpenQueryW(None, 0, C.byref(query))


def counter(path):
    h = C.c_void_p()
    rc = pdh.PdhAddEnglishCounterW(query, path, 0, C.byref(h))
    return h if rc == 0 else None


COUNTERS = {
    "engine": counter(r"\GPU Engine(*)\Utilization Percentage"),
    "vram": counter(r"\GPU Adapter Memory(*)\Dedicated Usage"),
    "shared": counter(r"\GPU Adapter Memory(*)\Shared Usage"),
    "perf": counter(r"\Processor Information(*)\% Processor Performance"),
    "pages": counter(r"\Memory\Pages Input/sec"),
}


def values(name):
    h = COUNTERS[name]
    if h is None:
        return []
    size, count = W.DWORD(0), W.DWORD(0)
    pdh.PdhGetFormattedCounterArrayW(h, 0x200, C.byref(size), C.byref(count), None)
    if not size.value:
        return []
    buf = C.create_string_buffer(size.value)
    if pdh.PdhGetFormattedCounterArrayW(h, 0x200, C.byref(size), C.byref(count), buf):
        return []
    items = C.cast(buf, C.POINTER(ITEM))
    return [(items[i].name, items[i].fmt.value) for i in range(count.value)
            if items[i].fmt.status in (0, 1)]


def times(fn, handle):
    t = [C.c_uint64() for _ in range(4)]
    if not fn(handle, *(C.byref(x) for x in t)):
        return None
    return (t[2].value + t[3].value) / 1e7


def system_times():
    idle, kern, user = C.c_uint64(), C.c_uint64(), C.c_uint64()
    k32.GetSystemTimes(C.byref(idle), C.byref(kern), C.byref(user))
    return idle.value, kern.value + user.value


def threads(pid):
    snap = k32.CreateToolhelp32Snapshot(4, 0)
    te = THREADENTRY32()
    te.size = C.sizeof(te)
    ok = k32.Thread32First(snap, C.byref(te))
    while ok:
        if te.pid == pid:
            yield te.tid
        ok = k32.Thread32Next(snap, C.byref(te))
    k32.CloseHandle(snap)


def window(pid):
    found = []

    def each(h, _):
        owner = W.DWORD()
        u32.GetWindowThreadProcessId(h, C.byref(owner))
        if owner.value == pid and u32.IsWindowVisible(h):
            text = C.create_unicode_buffer(300)
            u32.GetWindowTextW(h, text, 300)
            if "Ace Combat" in text.value:
                found.append((h, text.value))
        return True

    u32.EnumWindows(ENUM(each), 0)
    return found[0] if found else (None, "")


def main():
    pid, log, out = int(sys.argv[1]), sys.argv[2], sys.argv[3]
    every = float(sys.argv[sys.argv.index("--every") + 1]) if "--every" in sys.argv else 2.0
    minutes = float(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 60
    k32.SetPriorityClass(k32.GetCurrentProcess(), 0x4000)       # below normal
    proc = k32.OpenProcess(0x1000, False, pid)                  # query only
    if not proc:
        sys.exit("cannot open process %d" % pid)
    logf = open(log, "rb")
    logf.seek(0, 2)
    pending = b""
    handles, last_thread = {}, {}
    last_proc, last_sys, last = times(k32.GetProcessTimes, proc), system_times(), time.perf_counter()
    dropped = None
    pdh.PdhCollectQueryData(query)
    cols = ("time fg minimised fields fps dropping game_cores t1 t1_pct t2 t2_pct t3 t3_pct "
            "cpu_total_pct cpu_speed_pct gpu3d_game gpu3d_other gpucopy_game vram_mb shared_mb "
            "ram_free_mb pages_in_s private_mb ws_mb ac battery log_vblank log_skipped "
            "tex_loads log_notes").split()
    started = time.time()
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write(",".join(cols) + "\n")
        n = 0
        while time.time() - started < minutes * 60:
            time.sleep(every)
            code = W.DWORD()
            k32.GetExitCodeProcess(proc, C.byref(code))
            if code.value != 259:
                break
            if n % 5 == 0:
                for t in threads(pid):
                    if t not in handles:
                        h = k32.OpenThread(0x0800, False, t)    # query limited
                        if h:
                            handles[t] = h
            n += 1
            now = time.perf_counter()
            wall, last = now - last, now
            cur = times(k32.GetProcessTimes, proc)
            cores, last_proc = (cur - last_proc) / wall, cur
            use = []
            for t, h in handles.items():
                v = times(k32.GetThreadTimes, h)
                if v is None:
                    continue
                if t in last_thread:
                    use.append(((v - last_thread[t]) / wall * 100, t))
                last_thread[t] = v
            use = sorted(use, reverse=True)[:3]
            use += [(0, 0)] * (3 - len(use))
            idle, busy = system_times()
            total = 100.0 * (1 - (idle - last_sys[0]) / max(1, busy - last_sys[1]))
            last_sys = (idle, busy)

            pdh.PdhCollectQueryData(query)
            mine = "pid_%d_" % pid
            engines = values("engine")
            game3d = sum(v for k, v in engines if mine in k and k.endswith("engtype_3D"))
            other3d = sum(v for k, v in engines if mine not in k and "engtype_3D" in k)
            copy = sum(v for k, v in engines if mine in k and "engtype_Copy" in k)
            vram = max([v for _, v in values("vram")] or [0]) / 1048576
            shared = max([v for _, v in values("shared")] or [0]) / 1048576
            speed = dict(values("perf")).get("_Total", 0)
            pages = sum(v for _, v in values("pages"))
            mem = MEMSTAT()
            mem.length = C.sizeof(mem)
            k32.GlobalMemoryStatusEx(C.byref(mem))
            pm = PROCMEM()
            pm.cb = C.sizeof(pm)
            k32.K32GetProcessMemoryInfo(proc, C.byref(pm), pm.cb)
            power = POWER()
            k32.GetSystemPowerStatus(C.byref(power))
            hwnd, title = window(pid)
            m = re.search(r"(\d+) fields/s, (\d+) fps", title)

            data = pending + logf.read()
            lines = data.split(b"\n")
            pending = lines.pop()
            vblank, skipped, loads, notes = "", "", 0, []
            for raw in lines:
                s = raw.decode("utf-8", "replace").strip()
                if s.startswith("texrep: using"):
                    loads += 1
                elif s.startswith("alive: vblank"):
                    got = re.search(r"([\d.]+) fields/s", s)
                    vblank = got.group(1) if got else ""
                elif s.startswith("alive: present"):
                    got = re.search(r"dropped=(\d+)", s)
                    if got:
                        d = int(got.group(1))
                        if dropped is not None:
                            skipped = str(d - dropped)
                        dropped = d
                elif s.startswith(("vk:", "texhd:", "vu1", "nustream: open", "ipu", "movie")) \
                        or "swap 0x0" in s:
                    notes.append(s[:120])
            row = [time.strftime("%H:%M:%S"),
                   int(bool(hwnd) and u32.GetForegroundWindow() == hwnd),
                   int(bool(hwnd) and bool(u32.IsIconic(hwnd))),
                   m.group(1) if m else "", m.group(2) if m else "",
                   int("dropping" in title), "%.2f" % cores]
            for pct, t in use:
                row += [t, "%.0f" % pct]
            row += ["%.0f" % total, "%.0f" % speed, "%.0f" % game3d, "%.0f" % other3d,
                    "%.0f" % copy, "%.0f" % vram, "%.0f" % shared,
                    mem.avail // 1048576, "%.0f" % pages, pm.private // 1048576,
                    pm.ws // 1048576, power.ac, power.percent, vblank, skipped, loads,
                    '"%s"' % " | ".join(notes[:3]).replace('"', "'")]
            f.write(",".join(str(x) for x in row) + "\n")
            f.flush()
    print("recording ended after %d rows: %s" % (n, out))


main()
