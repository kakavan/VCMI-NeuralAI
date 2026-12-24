"""Raw journal is append-only; reconstruct active branch from root/selection markers."""
def branch(raw):
    if raw and not raw.endswith(b'\n'):
        raw=raw[:raw.rfind(b'\n')+1]
    logical=[];roots={};active=[];ai=[];serial=0;pending=None;plays=[]
    for line in raw.decode().splitlines():
        if line.startswith('ROOT049 '):
            i=int(line.split()[1])
            if i!=len(roots)+1 or pending is not None or not logical or not logical[-1].startswith('PROMPT '):
                raise ValueError('root sequence/prompt')
            actor=int(logical[-1].split()[1])
            roots[i]=(list(logical[:-1]),list(ai),actor)
            active.append(i);pending=i
        elif line.startswith('PLAY049 '):
            _,cur,src,actor=line.split();cur,src,actor=map(int,(cur,src,actor))
            if pending!=cur or src not in active or roots[src][2]!=actor:
                raise ValueError('invalid branch selection')
            old,old_ai,_=roots[src]
            logical=list(old)+[f'PROMPT {actor}'];ai=list(old_ai)
            active=active[:active.index(src)+1]
            plays.append((cur,src,actor));pending=None
        elif line.startswith('ACTION '):
            if pending is not None:raise ValueError('action without confirmation')
            if "side '1'," in line:
                serial+=1;ai.append(serial)
            logical.append(line)
        elif line=='AUTO':
            raise ValueError('autofight forbidden')
        else:
            logical.append(line)
    return ('\n'.join(logical)+'\n').encode(),ai,plays,pending
