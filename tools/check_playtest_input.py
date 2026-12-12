from pathlib import Path
import re
root=Path(__file__).resolve().parents[1]
s=(root/'runtime/src/ps2_hle_pad.c').read_text()
iso=(root/'runtime/src/ps2_vfs.c').read_text()
assert '_fseeki64(fp, (long long)off, SEEK_SET)' in iso
assert not re.search(r'\bfseek\(',iso)
assert 'seek64(image_fp, (u64)lsn * SECTOR)' in iso
assert 'seek64(image_fp, n->image_off + pos)' in iso
print('ISO offsets stay 64-bit at seek call sites: PASS')
assert 'PAD_PATH_' not in s   # libpad2 is the only input path (the DBCMAN report was AC5's)
assert 'if (buf) ps2_w8(buf, 3);' in s
assert 'd[14] = (buttons >> PAD_L1) & 1 ? ((st->buttons >> PAD_L1) & 1 ? st->l1 : 255) : 0;' in s
assert 'd[15] = (buttons >> PAD_R1) & 1 ? ((st->buttons >> PAD_R1) & 1 ? st->r1 : 255) : 0;' in s
assert 'd[16] = (buttons >> PAD_L2) & 1 ? ((st->buttons >> PAD_L2) & 1 ? st->l2 : 255) : 0;' in s
assert 'd[17] = (buttons >> PAD_R2) & 1 ? ((st->buttons >> PAD_R2) & 1 ? st->r2 : 255) : 0;' in s
def c_to_py(e):
    e=e.strip().replace('st->buttons','host').replace('st->','')
    m=re.fullmatch(r'(.+?) \? \((.+?) \? (.+?) : (.+?)\) : (.+)',e)
    if m:return f'(({m[3]}) if ({m[2]}) else ({m[4]})) if ({m[1]}) else ({m[5]})'
    m=re.fullmatch(r'(.+?) \? (.+?) : (.+)',e)
    return f'({m[2]}) if ({m[1]}) else ({m[3]})'
report=s[s.index('    d[14] ='):s.index('    if (buf) ps2_put_mem')]
assign=dict((int(i),c_to_py(e)) for i,e in re.findall(r'd\[(\d+)\]\s*=\s*([^;]+);',report))
physical={'PAD_L1':10,'PAD_R1':11,'PAD_L2':8,'PAD_R2':9}
for source in ('host','script'):
    for combination in range(16):
        buttons=sum(1<<bit for j,bit in enumerate(physical.values()) if combination & (1<<j))
        host=buttons if source=='host' else 0
        values={**physical,'buttons':buttons,'host':host,
                'l1':255 if host>>10&1 else 0,'r1':255 if host>>11&1 else 0,
                'l2':255 if host>>8&1 else 0,'r2':255 if host>>9&1 else 0}
        decoded=[eval(assign[i],{},values) for i in (14,15,16,17)]
        assert decoded==[255 if combination & (1<<j) else 0 for j in range(4)],(source,combination,decoded)
partial={**physical,'buttons':1<<8|1<<10,'host':1<<8|1<<10,'l1':60,'r1':0,'l2':100,'r2':0}
assert [eval(assign[i],{},partial) for i in (14,15,16,17)]==[60,0,100,0]
# the same pressure from a script (no host bits) or a mod press stays 255
script={**physical,'buttons':1<<10|1<<11,'host':0,'l1':60,'r1':60,'l2':0,'r2':0}
assert [eval(assign[i],{},script) for i in (14,15)]==[255,255]
# host holds R1 at partial pressure while a script also presses L1: only the host button is analog
mixed={**physical,'buttons':1<<10|1<<11,'host':1<<11,'l1':0,'r1':90,'l2':0,'r2':0}
assert [eval(assign[i],{},mixed) for i in (14,15)]==[255,90]
assert 'pad_press_fill(&ps2_pad_host[i], (u16)(ps2_pad_host[i].buttons & ~before[i]));' in s  # mod presses -> 255
assert 'st->l1 = 255' in s and 'st->r1 = 255' in s
print('Standard pad capabilities, map selection, 16 simultaneous shoulder combinations '
      'from host and script, and analogue shoulder pressure: PASS')
