"""Partition native Q43 instruction streams at DMA boundaries. A tile starts with empty SRAM."""
from pathlib import Path
import csv
import json


def make_tiles(package, limit=120000):
    native = list((package / "program").glob("*.inst32"))
    if len(native) != 1:
        raise ValueError("one native stream required")
    words = [int(x, 2) for x in native[0].read_text().split()]
    rows = csv.DictReader((package/"program/dma_relocation_manifest.csv").open())
    dma = {int(r["instruction_index"]): (int(r["line_offset"]), int(r["line_count"])) for r in rows}
    spans = sorted(set(dma.values()))
    if any(a+n>b for (a,n),(b,_) in zip(spans,spans[1:])):
        raise ValueError("overlapping DMA allocations require alias tracking")
    base = json.loads((package/"memory/hpu_mem_config.json").read_text())["used_lines"]
    if words[-1]!=0x7000005b or words.count(words[-1])!=1:
        raise ValueError("expected one terminal PSYNC")
    live, selected, tiles = {}, None, []
    start, addresses, occupied = 0, set(), 0
    def state():
        return dict(live), selected
    initial = state()
    # Read-only residents can be loaded again. Save computed regular banks explicitly.
    def savepoint(slot):
        return base + slot*1024, 1024
    def load_or_save(residents, restore):
        cmds = []
        for slot,(word,span,dirty) in sorted(residents.items()):
            if dirty:
                addr,n=savepoint(slot)
                enc=(slot<<26)|0x00b5002b
                if not restore:
                    enc|=0x5000  # DSTORE, REL=1
            elif restore:
                enc=word
                addr,n=span
            else:
                enc=0x8000005b|(slot<<16)  # PFREE
                addr,n=0,0
            cmds.append((enc,addr,n))
        return cmds
    def finish(end, last):
        residents,mod=initial
        seq=load_or_save(residents,True)
        if mod is not None:seq.append((mod,0,0))
        seq.extend((words[i],*dma.get(i,(0,0))) for i in range(start,end))
        if not last:
            seq.extend(load_or_save(live,False))
        seq.append((0x7000005b,0,0))
        offsets, accesses, packed, stream = {}, {}, 0, []
        for word,addr,n in seq:
            if n:
                if addr not in offsets:
                    offsets[addr]=(packed,n)
                    accesses[addr]=[not bool(word&0x1000),False]
                    packed+=n
                local,length=offsets[addr]
                if length!=n:raise ValueError("DMA length mismatch")
                if word&0x1000:accesses[addr][1]=True
            else:local=0
            stream.append((word,local,n))
        if packed+64>limit:raise ValueError("tile exceeds budget")
        layout=[(a,l,n,int(accesses[a][0]),int(accesses[a][1])) for a,(l,n) in offsets.items()]
        tiles.append((packed,layout,stream))
    for i,word in enumerate(words[:-1]):
        op=word>>28
        if i in dma:
            span=dma[i]
            if span not in addresses and occupied+span[1]+16384>=limit and i>start:
                finish(i,False);start=i;addresses=set();occupied=0;initial=state()
            if span not in addresses:addresses.add(span);occupied+=span[1]
            slot=word>>26
            if word&0x1000:
                if word&0x4000:del live[slot]
            else:
                # Workspace can be overwritten in DDR after loading. Preserve its resident copy.
                dirty=not (word&0x4000 or word&0x02000000) and span[1]==1024
                live[slot]=(word,span,dirty)
        elif op in (0,1,2,3,4,5):
            slot=(word>>22)&63
            live[slot]=(0,(0,1024),True)
        elif op==6:selected=word
        elif op==8:del live[(word>>16)&63]
        else:raise ValueError("unsupported native opcode")
    finish(len(words)-1,True)
    return tiles, base+64*1024
