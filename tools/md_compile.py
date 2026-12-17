"""Compile the DOS scene graph into one ROM bank. All addresses are relative."""
from pathlib import Path
import json
import struct
import sys

from md_index import Library, read_file
from md_routes import routes

SENTINELS = {'@title': 0, '@town': 1, '@die': 2, '@win': 3, '@practice': 4}
KINDS = {'hit': 0, 'hazard': 1, 'choice': 2, 'bonus': 3}
BASE = 32
ROW = struct.Struct('<8H')
TARGET = struct.Struct('<HH4BHHHH')


def compile_game(source, folder):
    library = Library(source)
    counts = {key: clip.count for key,clip in library.items()}
    ids = {name:i for i,name in enumerate(counts,BASE)}
    if len(ids)!=272:
        raise ValueError('The 272-scene PC version of Mad Dog McCree is required')
    scenes = routes(read_file(source, 'MADDOG.SCN'), counts)
    if set(scenes)!=set(ids):
        raise ValueError(f'Unmatched scenes: {set(scenes)^set(ids)}')
    labels = {**ids, **SENTINELS}
    folder.mkdir(parents=True,exist_ok=True)
    data = bytearray(ROW.size*(BASE+len(ids)))
    # Publish dispatch constants here, keeping the assembler independent
    # of the archive order and of the DOS scene name spelling.
    constants = ['scene4','scene24','scene7','scene186','scene45','scene67','scene114','scene122']
    # A bit set in each of the 16 original town photographs means a closed
    # destination. Their bit order differs from the illustrated Assist map.
    for i in range(16):
        mask = ((i&1)<<2) | ((i&2)>>1) | ((i&4)<<1) | ((i&8)>>2)
        constants.append('scene28' if mask==0 else 'scene'+str(29+mask))
    struct.pack_into('<24H',data,0,*(ids[k] for k in constants))
    for key,seq in scenes.items():
        if 'after_saloon' in seq:
            struct.pack_into('<HH',data,48,ids[key],ids[seq['after_saloon']])
        cid = ids[key]
        seq.update(id=cid, count=counts[key])
        zones = seq.get('zones',[])
        hold = seq.get('hold')
        delay = seq.get('delay',0)
        if hold is None or not delay:
            hold, delay = 65535, 0
        else:
            if not 0<=hold<counts[key] or not 0<delay<10000:
                raise ValueError((key,hold,delay))
        ROW.pack_into(data,ROW.size*cid,labels[seq['next']], labels[seq.get('retry') or key],
                      hold, delay, int(seq.get('clear',0)), int(seq.get('skip',False)),
                      len(data), len(data)+TARGET.size*len(zones))
        for n,z in enumerate(zones):
            l,r,t,b=z['rect']
            if not (0<=l<=r<256 and 0<=t<=b<160 and 0<=z['first']<=z['last']<counts[key]):
                raise ValueError((key,z))
            kind = KINDS[z['kind']]
            if kind==3 and n>=16:
                raise ValueError('More than 16 per-clip bonus flags')
            data.extend(TARGET.pack(z['first'],z['last'],l,r,t,b,labels[z['dest']],
                                    z['score'],kind,1<<n if kind==3 else 0))
    if len(data)>65528:
        raise ValueError('Scene data crossed bank boundary')
    (folder/'campaign.json').write_text(json.dumps({'scenes':scenes},indent=2)+'\n',encoding='utf-8')
    (folder/'md-records.bin').write_bytes(data)
    print(f'Compiled {len(scenes)} scenes and {sum(len(s.get("zones",[])) for s in scenes.values())} target records')


if __name__=='__main__':
    compile_game(sys.argv[1], Path(sys.argv[2]))
