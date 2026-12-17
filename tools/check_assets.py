"""Verify generated MSU chapters against complete memory-mapped clips and PCM timing."""
from pathlib import Path
import hashlib
import mmap
import struct
import argparse
import numpy as np
from md_index import Library
from md_encode import NAME, FRAME_BYTES

base = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('disc', type=Path)
parser.add_argument('--output', type=Path, default=base / 'distribution')
parser.add_argument('--cache', type=Path, default=base / 'cache')
args = parser.parse_args()
if not __debug__:
    parser.error('Run these checks without Python optimization')
dest = args.output
lib = Library(args.disc)
cache = args.cache
version = hashlib.sha256()
for name in ('md_encode.py','md_decode.py','tiledpalettequant.py'):
    version.update((base/'tools'/name).read_bytes().replace(b'\r\n',b'\n'))
table={}
for cid,scene in enumerate(lib,32):
    clip=lib[scene]
    file=cache/(hashlib.sha256(version.digest()+clip.payload()).hexdigest()+'.bin')
    if file.stat().st_size!=clip.count*FRAME_BYTES:
        raise ValueError(f'Stale frame cache for {scene} at {file}')
    table[cid]=(clip,file)
assert len(table)==272
with (dest/f'{NAME}.msu').open('rb') as stream:
    b=mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)
    assert b[:6]==b'S-MSU1'
    title=b[6:27]
    assert title==b'MAD DOG MCCREE'.ljust(21)
    assert b[27]==5 and b[28]==10
    if (dest/f'{NAME}.sfc').is_file():
        sfc=(dest/f'{NAME}.sfc').read_bytes()
        assert title==sfc[0xffc0:0xffd5]
        assert sum(sfc)&65535==int.from_bytes(sfc[0xffde:0xffe0],'little')
    slots=struct.unpack_from('<H',b,29)[0]
    assert slots==304
    counts=[]
    audio_bytes=0
    p_prev=-1
    for cid in range(slots):
        addr=struct.unpack_from('<I',b,32+4*cid)[0]
        raw=struct.unpack_from('<I',b,addr)[0]
        if 9<=cid<16:
            assert raw==255
            continue
        n=raw>>8
        assert (raw&255)==(cid&255)
        if cid>=32:
            clip,file=table[cid]
            assert clip.play_count==n
            cachebytes=file.read_bytes()
            cachebytes+=cachebytes[-FRAME_BYTES:]*(n-clip.count)
        else:
            assert n==(11 if cid==8 else 1)
        track=(dest/f'{NAME}-{cid}.pcm').read_bytes()
        if cid>=32:
            assert track==clip.pcm(n),f'Wrong PCM input for {clip.name}'
        else:
            assert track[:8]==b'MSU1'+bytes(4)
        assert len(track)==8+4*4410*n
        audio_bytes+=len(track)
        counts.append(n)
        for i in range(n):
            p=struct.unpack_from('<I',b,addr+4+i*4)[0]
            assert p_prev<0 or p==p_prev, (cid,i,p,p_prev)
            idx,h=struct.unpack_from('<HI',b,p)
            assert idx==i
            tm=(h&2047)*2
            tl=((h>>11)&2047)*32
            cl=(h>>22)*2
            assert (tm,tl,cl)==(1280,20480,256)
            p+=6
            p_prev=p+tm+tl+cl
            if cid>=32:
                assert b[p:p_prev]==cachebytes[i*FRAME_BYTES:(i+1)*FRAME_BYTES],(clip.name,i)
            mp=np.frombuffer(b,'<u2',count=640,offset=p)
            assert np.array_equal(mp&1023,np.arange(640))
            assert not np.any(mp&0xe000)
            pal=np.frombuffer(b,'<u2',count=128,offset=p+tm+tl)
            assert not np.any(pal&0x8000)
            del mp,pal
    assert p_prev==len(b)
    print('Validated',len(counts),'full chapters,',len(lib),'source clips,',sum(cl.count for cl in lib.values()),'source pictures,',sum(counts),'MSU pictures.',len(b),'data bytes,',audio_bytes,'bytes of PCM tracks.')
