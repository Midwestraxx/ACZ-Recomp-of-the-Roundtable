"""Order-free ranking of Zero candidates for given AC5 functions, plus strings.

    python tools/port_symbols/find.py 35A974 34B998 ...
"""
import sys
from common import *
import match

if __name__ == "__main__":
    ac, zi = load_ac5(), load_zero()
    A = match.Lib(ac, ac.lo, ac.lo)
    Z = match.Lib(zi, zi.lo, zi.hi)
    for arg in sys.argv[1:]:
        a = int(arg, 16)
        A.tok[a] = [match.token(i) for i in ac.insns(a)]
        A.str[a] = frozenset(ac.strings(a)); A.sys[a] = ac.syscall(a)
        A.ids[a] = frozenset()
        Z.ids = {z: frozenset() for z in Z.funcs}
        r = sorted(((match.base_score(A, Z, a, z), z) for z in Z.funcs), reverse=True)[:4]
        print("%06X %d words %s" % (a, len(A.tok[a]), sorted(A.str[a])[:3]))
        for s, z in r:
            print("    %06X %.3f %d words %s" % (z, s, len(Z.tok[z]), sorted(Z.str[z])[:3]))
