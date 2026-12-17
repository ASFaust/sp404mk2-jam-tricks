#!/usr/bin/env python3
"""Does a loop that started too short grow into the right one (Recognizer.grow)?"""
import collections
import multiprocessing
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect  # noqa: E402
import riffs  # noqa: E402


def run(c):
    r=detect.Recognizer(); cur=None; hist=[]
    N=[x for x in c.notes if x[0]<=c.end]
    for k,(t,q) in enumerate(N):
        r.hear(t,q)
        if k+1<len(N) and N[k+1][0]-t<r.p.chord: continue
        new=r.find() if cur is None else r.grow(cur)
        if new: cur=new; hist.append((round((new.at-c.starts[0])/c.length,2),round(new.length,2),new.beats))
    def cls(L):
        x=L/c.length
        return 'right' if abs(x-1)<.05 else 'multiple' if x>1.5 and abs(x-round(x))<.08 else 'short' if x<.95 else 'other'
    return c.kind,c.name,(cls(hist[0][1]) if hist else 'none'),(cls(hist[-1][1]) if hist else 'none'),hist
if __name__=='__main__':
    cs=[c for c in riffs.cases(21,200) if c.kind in('recorded','varied','synthetic')]
    with multiprocessing.Pool() as p: R=p.map(run,cs,chunksize=4)
    for r in R:
        if r[0]=='recorded': print(r[1],r[4])
    for kind in('varied','synthetic'):
        S=[r for r in R if r[0]==kind]
        print(kind,len(S),'first:',dict(collections.Counter(r[2] for r in S)),'| end of riff:',dict(collections.Counter(r[3] for r in S)))
        print('   changes:',collections.Counter((r[2],r[3]) for r in S if r[2]!=r[3]).most_common())
