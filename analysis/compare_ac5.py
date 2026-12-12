import json, struct, sys, collections, re
repo, a_path, z_path = sys.argv[1:4]
sys.path.insert(0, repo + '/tools')
from ps2recomp import elf as E
def load(p):
    d = open(p,'rb').read()
    shoff = struct.unpack_from('<I',d,32)[0]; shentsize, shnum, shstr = struct.unpack_from('<HHH',d,46)
    secs=[struct.unpack_from('<10I',d,shoff+i*shentsize) for i in range(shnum)]
    strt=secs[shstr][4]
    out={}
    for s in secs:
        name=d[strt+s[0]:d.index(b'\0',strt+s[0])].decode()
        out[name]=(s[3], d[s[4]:s[4]+s[5]] if s[1]!=8 else b'', s[5])
    return out
A, Z = load(a_path), load(z_path)
for n,S_ in (('AC5',A),('ZERO',Z)):
    print(n, ' '.join(f'{k}={v[2]}' for k,v in S_.items() if k in ('.text','.vutext','.data','.rodata','.bss')))
def words(b): return struct.unpack('<%dI'%(len(b)//4), b[:len(b)//4*4])
IMM = {9,13,15,32,33,34,35,36,37,38,39,40,41,42,43,46,49,55,57,63,30,31,26,27,44,45,54,62}
def mask(w):
    op=w>>26
    if op in (2,3): return w & 0xFC000000
    if op in IMM:
        if ((w>>21)&31)==29: return w
        return w & 0xFFFF0000
    return w
ab, at, _ = A['.text']; zb, zt, _ = Z['.text']
aw=[mask(w) for w in words(at)]; zw=[mask(w) for w in words(zt)]
K=8
idx=collections.defaultdict(list)
for i in range(len(zw)-K+1): idx[tuple(zw[i:i+K])].append(i)
db=json.load(open(repo+'/config/ida_db.json'))
match={}; tot=totb=0; mb=0; small=0
for f in db['functions']:
    s,e=f['chunks'][0]
    if not (ab<=s<ab+len(at)): continue
    seq=aw[(s-ab)//4:(e-ab)//4]
    while seq and seq[-1]==0: seq=seq[:-1]
    if len(seq)<K: small+=1; continue
    tot+=1; totb+=len(seq)*4
    hits=[i for i in idx.get(tuple(seq[:K]),()) if zw[i:i+len(seq)]==seq]
    if hits: match[s]=[zb+i*4 for i in hits]; mb+=len(seq)*4
uniq={a:h[0] for a,h in match.items() if len(h)==1}
print(f'AC5 functions >=8 insns: {tot} (skipped small {small}); found in Zero: {len(match)} ({100*len(match)/tot:.1f}%), unique {len(uniq)}; bytes {100*mb/totb:.1f}%')
def rep(title, addrs):
    n=len(addrs); m=sum(a in match for a in addrs); u=sum(a in uniq for a in addrs)
    print(f'{title}: {m}/{n} matched, {u} unique')
sdk={int(k,16):v['name'] for k,v in json.load(open(repo+'/config/sdk_symbols.json')).items()}
man={int(k,16):v['name'] for k,v in json.load(open(repo+'/config/manual_symbols.json')).items()}
names={**sdk,**man}
rep('SDK+manual symbols', list(names))
ov=json.load(open(repo+'/config/overrides.json'))
ovn=set(ov)
ova=[a for a,n in names.items() if n in ovn]+[int(k,16) for k in ovn if k.startswith('0x')]
rep(f'overrides with an address (of {len(ov)} entries)', ova)
print('  override misses:', sorted(names.get(a,hex(a)) for a in ova if a not in uniq))
hk=json.load(open(repo+'/config/hooks.json'))
for k,v in hk.items(): print('  hook',v,k,'->',[hex(x) for x in match.get(int(k,16),[])][:3])
src=open(repo+'/runtime/src/rn/rn_vp.c').read()
progs=re.findall(r'\{ "([^"]+)",\s*0x([0-9A-F]+)u, 0x([0-9A-F]+)u, (\w+)',src)
av,ad,_=A['.vutext']; zv,zd,_=Z['.vutext']
print('VU1 microprograms (exact bytes):')
for n,s,e,fn in progs:
    s,e=int(s,16),int(e,16); blob=ad[s-av:e-av]
    p=zd.find(blob)
    chunks=[blob[i:i+64] for i in range(0,len(blob)-63,64)]
    frac=sum(zd.find(c)>=0 for c in chunks)/len(chunks)
    print(f'  {n:18s} native={"yes" if fn!="NULL" else "no ":3s} exact={"@"+hex(zv+p) if p>=0 else "no":10s} 64B-chunks found {100*frac:.0f}%')
def sdkver(S_):
    blob=S_['.data'][1]+S_.get('.rodata',(0,b''))[1]
    return sorted(set(m.decode() for m in re.findall(rb'PsII(?:lib[a-z0-9_]+|[a-z]+)\s*\d{4}',blob)))
print('AC5 lib tags', sdkver(A)); print('ZERO lib tags', sdkver(Z))
