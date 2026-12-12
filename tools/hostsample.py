"""Sample the threads of a running recompiled build and name what they run.

usage: python tools/hostsample.py <pid> <exe> [--samples N]

Windows x64 only.  Each thread is suspended briefly, its instruction pointer
and stack are read, and addresses inside the executable are named with nm.
The stack walk is a scan for code addresses, so stale entries can appear:
read it as evidence, not as an exact backtrace.
"""
import bisect
import collections
import ctypes as C
import ctypes.wintypes as W
import struct
import subprocess
import sys
import time

NM = r"C:\msys64\ucrt64\bin\nm.exe"
OBJDUMP = r"C:\msys64\ucrt64\bin\objdump.exe"

k32 = C.WinDLL("kernel32", use_last_error=True)
psapi = C.WinDLL("psapi", use_last_error=True)
for f, res, args in (
        (k32.OpenProcess, W.HANDLE, (W.DWORD, W.BOOL, W.DWORD)),
        (k32.OpenThread, W.HANDLE, (W.DWORD, W.BOOL, W.DWORD)),
        (k32.CreateToolhelp32Snapshot, W.HANDLE, (W.DWORD, W.DWORD)),
        (k32.SuspendThread, W.DWORD, (W.HANDLE,)),
        (k32.ResumeThread, W.DWORD, (W.HANDLE,)),
        (k32.GetThreadContext, W.BOOL, (W.HANDLE, C.c_void_p)),
        (k32.ReadProcessMemory, W.BOOL,
         (W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.c_void_p)),
        (k32.CloseHandle, W.BOOL, (W.HANDLE,)),
        (psapi.EnumProcessModules, W.BOOL,
         (W.HANDLE, C.c_void_p, W.DWORD, C.c_void_p)),
        (psapi.GetModuleBaseNameW, W.DWORD,
         (W.HANDLE, C.c_void_p, W.LPWSTR, W.DWORD)),
        (psapi.GetModuleInformation, W.BOOL,
         (W.HANDLE, C.c_void_p, C.c_void_p, W.DWORD))):
    f.restype, f.argtypes = res, args


class THREADENTRY32(C.Structure):
    _fields_ = [(n, W.DWORD) for n in (
        "size", "usage", "tid", "pid", "base", "delta", "flags")]


class MODULEINFO(C.Structure):
    _fields_ = [("base", C.c_void_p), ("size", W.DWORD), ("entry", C.c_void_p)]


def modules(proc):
    arr = (C.c_void_p * 1024)()
    need = W.DWORD()
    psapi.EnumProcessModules(proc, arr, C.sizeof(arr), C.byref(need))
    out = []
    for h in arr[:need.value // C.sizeof(C.c_void_p)]:
        name = C.create_unicode_buffer(260)
        psapi.GetModuleBaseNameW(proc, h, name, 260)
        info = MODULEINFO()
        psapi.GetModuleInformation(proc, h, C.byref(info), C.sizeof(info))
        out.append((h, h + info.size, name.value))
    return sorted(out)


def symbols(exe):
    base = 0
    for line in subprocess.run([OBJDUMP, "-p", exe], capture_output=True,
                               text=True).stdout.splitlines():
        if line.startswith("ImageBase"):
            base = int(line.split()[1], 16)
    syms = []
    for line in subprocess.run([NM, "-n", "--defined-only", exe],
                               capture_output=True, text=True).stdout.splitlines():
        p = line.split()
        if len(p) == 3 and p[1] in "tT" and not p[2].startswith("."):
            syms.append((int(p[0], 16) - base, p[2]))
    return syms


def main():
    pid, exe = int(sys.argv[1]), sys.argv[2]
    count = int(sys.argv[sys.argv.index("--samples") + 1]) \
        if "--samples" in sys.argv else 5
    syms = symbols(exe)
    keys = [a for a, _ in syms]
    proc = k32.OpenProcess(0x0410, False, pid)
    if not proc:
        sys.exit("cannot open process %d" % pid)
    mods = modules(proc)
    exe_name = exe.replace("\\", "/").rsplit("/", 1)[-1].lower()
    lo, hi = next((a, b) for a, b, n in mods if n.lower() == exe_name)

    def name(addr):
        if lo <= addr < hi:
            i = bisect.bisect_right(keys, addr - lo) - 1
            return syms[i][1] if i >= 0 else None
        return None

    snap = k32.CreateToolhelp32Snapshot(4, 0)
    te = THREADENTRY32()
    te.size = C.sizeof(te)
    tids = []
    ok = k32.Thread32First(snap, C.byref(te))
    while ok:
        if te.pid == pid:
            tids.append(te.tid)
        ok = k32.Thread32Next(snap, C.byref(te))
    k32.CloseHandle(snap)

    seen = collections.defaultdict(collections.Counter)
    # CONTEXT must be 16-byte aligned.
    raw = C.create_string_buffer(1232 + 16)
    ctx = (C.addressof(raw) + 15) & ~15
    for _ in range(count):
        for tid in tids:
            th = k32.OpenThread(0x004A, False, tid)
            if not th:
                continue
            if k32.SuspendThread(th) != 0xFFFFFFFF:
                C.memset(ctx, 0, 1232)
                C.c_uint32.from_address(ctx + 0x30).value = 0x100001
                if k32.GetThreadContext(th, ctx):
                    rsp = C.c_uint64.from_address(ctx + 0x98).value
                    rip = C.c_uint64.from_address(ctx + 0xF8).value
                    buf = C.create_string_buffer(65536)
                    got = C.c_size_t()
                    size = 65536
                    while size >= 512 and not k32.ReadProcessMemory(
                            proc, rsp, buf, size, C.byref(got)):
                        size //= 2
                    where = next((n for a, b, n in mods if a <= rip < b), "?")
                    chain = []
                    if name(rip):
                        chain.append(name(rip))
                    for (v,) in struct.iter_unpack("<Q", buf.raw[:got.value & ~7]):
                        n = name(v)
                        if n and (not chain or chain[-1] != n):
                            chain.append(n)
                    seen[tid][(where, tuple(chain[:60]))] += 1
                k32.ResumeThread(th)
            k32.CloseHandle(th)
        time.sleep(0.2)

    for tid, c in seen.items():
        (where, chain), n = c.most_common(1)[0]
        if chain:
            print("thread %d  (%d/%d samples, in %s)" % (tid, n, count, where))
            for s in chain:
                print("    " + s)


if __name__ == "__main__":
    main()
