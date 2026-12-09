"""Lower verified native packages to bounded DDR tiles; preserve live ciphertext edges."""
from pathlib import Path
from collections import OrderedDict
import argparse
import csv
import hashlib
import mmap
import heapq
import struct
from q43_tiles import make_tiles

LINE=256
PACK=struct.Struct("<I").pack


def sequence(fixture):
    seq=["stc0","stc1","stc2","dense_sparse","centered_raise","sparse_dense"]
    for i in range(3):
        tag=f"cts{i}"
        groups=OrderedDict()
        for row in (fixture/(tag+".txt")).read_text().splitlines():
            g,b=map(int,row.split())
            groups.setdefault(g,[]).append(b)
        ready={0}
        for g,inner in groups.items():
            for b in inner:
                if b not in ready:seq.append(f"{tag}-baby{b}");ready.add(b)
            seq.append(f"{tag}-inner{g}")
            if g:seq.append(f"{tag}-outer{g}")
        seq.append(tag)
    seq.append("cts-real")
    seq.extend(row.split()[0] for row in (fixture/"evalmod.ops").read_text().splitlines())
    return seq+["real_projection"]


def producer_edge(stage, name, previous, evlast):
    if stage.startswith("ev"):return name
    if stage.startswith("cts") and stage!="cts-real":
        layer=stage[:4]
        prior="sparse_dense" if layer=="cts0" else f"cts{int(layer[3])-1}"
        if "-baby" in stage:return prior
        if "-outer" in stage:return layer+"-inner"+stage.partition("-outer")[2]
        if "-inner" in stage:return prior if name=="baby0" else layer+"-"+name
        return layer+("-inner0" if name=="outer0" else "-"+name)
    return evlast if stage=="real_projection" else previous


def emit(root,fixture,out):
    out.mkdir(parents=True,exist_ok=False)
    seq=sequence(fixture)
    evlast=seq[-2]
    # Blob pages and golden pages carry raw model words; RAM pages start uninitialised.
    known,objects,ops={},[],set()
    first,last={},{}
    clock=0
    def obj(key,count,initializer=None):
        if key in known:
            index=known[key]
            last[index]=clock
            if objects[index][0]!=count:raise ValueError("object size changed")
            return index
        index=len(objects);known[key]=index
        first[index]=last[index]=clock
        pos=-1
        if initializer is not None:
            pos=blob.tell()//LINE
            blob.write(initializer)
        objects.append((count,pos))
        return index
    def u(*values):
        manifest.write(struct.pack("<"+"I"*len(values),*values))
    with (out/"data.bin").open("wb") as blob,(out/"tiles.bin").open("wb") as manifest:
        u(0x51343331,len(seq))
        for ix,stage in enumerate(seq):
            pack=root/stage
            tiles,extent=make_tiles(pack)
            with (pack/"memory/hpu_mem_image.u32.bin").open("rb") as fh,mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ) as img:
                mem={int(r["line_offset"]):r for r in csv.DictReader((pack/"memory/line_map.csv").open())}
                base=len(img)//LINE
                def ref(addr,n):
                    if addr>=base:return obj((stage,"resident",addr),n)
                    r=mem[addr];name=r["allocation_id"];kind=r["kind"]
                    if int(r["line_count"])!=n:raise ValueError("partial allocation")
                    data=img[addr*LINE:(addr+n)*LINE]
                    if kind=="ciphertext" and stage!="stc0":
                        nm,c,j=name.rsplit("-",2)
                        source=producer_edge(stage,nm,seq[ix-1],evlast)
                        idx=known[(source,"out",int(c),int(j))];last[idx]=clock;return idx
                    if kind=="output":
                        _,c,j=name.split("-");return obj((stage,"out",int(c),int(j)),n)
                    if kind=="workspace":return obj((stage,name),n)
                    # Equal id can occur in different local prime tables. Deduplicate by actual bytes.
                    return obj(("payload",hashlib.sha256(data).digest()),n,data)
                title=stage.encode("ascii")
                u(len(title));manifest.write(title);u(len(tiles))
                for used,layout,stream in tiles:
                    clock+=1
                    u(used,len(layout),len(stream))
                    for addr,local,n,read,write in layout:u(ref(addr,n),local,n,read,write)
                    for word,local,n in stream:
                        ops.add(word);u(word,local,n)
                check=stage in {"stc0","stc1","stc2","dense_sparse","centered_raise","sparse_dense","cts0","cts1","cts2","cts-real",evlast,"real_projection"}
                rows=list(csv.DictReader((pack/"golden/golden_manifest.csv").open())) if check else []
                clock+=1;u(len(rows))
                for r in rows:
                    n=int(r["line_count"]);value=(pack/r["path"]).read_bytes()
                    if len(value)!=n*LINE:raise ValueError("golden size")
                    # Keep the oracle separate even if bytes coincide with a payload.
                    gold=obj(("gold",stage,r["path"]),n,value)
                    u(ref(int(r["line_offset"]),n),gold,n)
            print(stage,len(tiles),flush=True)
    with (out/"objects.bin").open("wb") as f:
        f.write(PACK(len(objects)))
        scratch=[0]*len(objects)
        free,active={},[]
        end=0
        for idx,(n,pos) in enumerate(objects):
            if pos>=0:continue
            while active and active[0][0]<first[idx]:
                _,size,address=heapq.heappop(active);free.setdefault(size,[]).append(address)
            if free.get(n):address=free[n].pop()
            else:address=end;end+=n
            scratch[idx]=address;heapq.heappush(active,(last[idx],n,address))
        for (n,pos),address in zip(objects,scratch):f.write(struct.pack("<IqQ",n,pos,address))
        print("scratch bytes per lane",end*LINE,flush=True)
    with (out/"issue.inc").open("w") as f:
        for word in sorted(ops):
            f.write(f'case 0x{word:08x}u: Q43_WORD(0x{word:08x}); break;\n')


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ["packages","fixture","output"]:p.add_argument(k,type=Path)
    a=p.parse_args();emit(a.packages,a.fixture,a.output)
