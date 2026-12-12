"""Profile a running build without restarting it (Windows x64).

  python tools/debug/dev.py liveprofile <pid> <exe> [--seconds 8]

Prints, for each thread that used processor time: its share of one core, and
where samples of its instruction pointer fell.  A sample outside the program is
named by its module, with the nearest program function found on the stack (what
called into it).  The stack scan can include stale entries.  Each sample pauses
the thread for a moment."""
import collections
import ctypes as C
import ctypes.wintypes as W
import os
import struct
import sys
import time
import bisect

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import hostsample as hs  # noqa: E402

k32 = hs.k32
k32.GetThreadTimes.restype = W.BOOL
k32.GetThreadTimes.argtypes = (W.HANDLE,) + (C.c_void_p,) * 4


def thread_ids(pid):
    snap = k32.CreateToolhelp32Snapshot(4, 0)
    te = hs.THREADENTRY32()
    te.size = C.sizeof(te)
    out = []
    ok = k32.Thread32First(snap, C.byref(te))
    while ok:
        if te.pid == pid:
            out.append(te.tid)
        ok = k32.Thread32Next(snap, C.byref(te))
    k32.CloseHandle(snap)
    return out


def cpu_time(handle):
    t = [C.c_uint64() for _ in range(4)]
    if not k32.GetThreadTimes(handle, *(C.byref(x) for x in t)):
        return 0
    return t[2].value + t[3].value          # kernel + user, 100 ns units


def main():
    pid, exe = int(sys.argv[1]), sys.argv[2]
    seconds = float(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else 8
    syms = hs.symbols(exe)
    keys = [a for a, _ in syms]
    proc = k32.OpenProcess(0x0410, False, pid)
    if not proc:
        sys.exit("cannot open process %d" % pid)
    mods = hs.modules(proc)
    exe_name = os.path.basename(exe).lower()
    lo, hi = next((a, b) for a, b, n in mods if n.lower() == exe_name)

    def name(addr):
        if lo <= addr < hi:
            i = bisect.bisect_right(keys, addr - lo) - 1
            return syms[i][1] if i >= 0 else None
        return None

    handles = {t: k32.OpenThread(0x004A, False, t) for t in thread_ids(pid)}
    handles = {t: h for t, h in handles.items() if h}
    start = {t: cpu_time(h) for t, h in handles.items()}
    t0 = time.perf_counter()
    time.sleep(3.0)                          # processor use, before sampling
    wall = time.perf_counter() - t0
    use = {t: (cpu_time(h) - start[t]) / 1e7 / wall * 100 for t, h in handles.items()}
    watch = [t for t, u in sorted(use.items(), key=lambda kv: -kv[1]) if u >= 2.0][:5]

    leaf = {t: collections.Counter() for t in watch}
    caller = {t: collections.Counter() for t in watch}
    marks = {t: collections.Counter() for t in watch}
    raw = C.create_string_buffer(1232 + 16)
    ctx = (C.addressof(raw) + 15) & ~15
    buf = C.create_string_buffer(8192)
    got = C.c_size_t()
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        for t in watch:
            h = handles[t]
            if k32.SuspendThread(h) == 0xFFFFFFFF:
                continue
            C.memset(ctx, 0, 1232)
            C.c_uint32.from_address(ctx + 0x30).value = 0x100001
            ok = k32.GetThreadContext(h, ctx)
            rsp = C.c_uint64.from_address(ctx + 0x98).value
            rip = C.c_uint64.from_address(ctx + 0xF8).value
            size = 8192
            while ok and size >= 256 and not k32.ReadProcessMemory(proc, rsp, buf, size, C.byref(got)):
                size //= 2
            k32.ResumeThread(h)
            if not ok:
                continue
            chain = []
            for (v,) in struct.iter_unpack("<Q", buf.raw[:got.value & ~7]):
                n = name(v)
                if n and n != "register_frame_ctor" and (not chain or chain[-1] != n):
                    chain.append(n)
                    if len(chain) >= 24:
                        break
            for n in set(chain):
                marks[t][n] += 1
            own = name(rip)
            if own:
                leaf[t][own] += 1
            else:
                mod = next((n for a, b, n in mods if a <= rip < b), "?")
                leaf[t]["[" + mod + "]"] += 1
                caller[t][(mod, " < ".join(chain[:3]))] += 1
        time.sleep(0.004)

    print("processor use per thread over %.1f s (100%% = one core):" % wall,
          ", ".join("%d: %.0f%%" % (t, use[t]) for t in watch))
    for t in watch:
        total = sum(leaf[t].values()) or 1
        role = [m for m in ("q_main", "renderer_main", "thread_trampoline", "vblank_timer",
                            "worker_main", "ps2_loop_service") if marks[t][m] > total * 0.3]
        print("\n== thread %d  %.0f%% of a core  %d samples  stack shows: %s" % (t, use[t], total, ", ".join(role) or "-"))
        for n, c in leaf[t].most_common(14):
            print("  %5.1f%%  %s" % (100.0 * c / total, n))
        for (mod, ch), c in caller[t].most_common(5):
            print("    outside %4.1f%%  %s from %s" % (100.0 * c / total, mod, ch))


main()
