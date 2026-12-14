# Reply time to audible speech rather than playback start. Run from eval/: python audible-onset.py ../results/raw
import sys,os,json,numpy as np
sys.path.insert(0,'.')
import compare as C, demos as D
raw=sys.argv[1] if len(sys.argv)>1 else '../results/raw'
def onset(x, sr, t0, thr):
    k=int(t0*sr); w=int(0.02*sr)
    seg=x[k:k+sr*6]
    n=len(seg)//w
    r=np.sqrt((seg[:n*w].reshape(n,w)**2).mean(1))
    i=np.argmax(r>thr) if (r>thr).any() else None
    return None if i is None else i*w/sr
env,mt=C.matched_turns(raw)
res=[]
for t in mt:
    if t["e2e_s"] is None: continue
    d=os.path.join(raw,'matched',t['clip'])
    x,sr=D.read_wav(os.path.join(d,'model_audio.wav'))
    thr=np.abs(x).max()*10**(-40/20)
    st=t['t_end']+t['e2e_s']
    o=onset(x,sr,st,thr)
    res.append((t['group'],t['e2e_s'],t['e2e_s']+(o or 0),o))
p=lambda a,q: round(float(np.percentile(a,q)),2)
c=[r for r in res if r[0]!='noise']
a=[r[1] for r in c]; b=[r[2] for r in c]; g=[r[3] for r in c]
print(len(c),'before',p(a,50),p(a,90),'after',p(b,50),p(b,90),'gap p50',p(g,50),'max',max(g))
# cascade leading silence from voiced files
v=os.path.join(raw,'runs/cascade-A100/voiced')
ls=[]
for f in sorted(os.listdir(v)):
    x,sr=D.read_wav(os.path.join(v,f)); thr=np.abs(x).max()*10**(-40/20)
    ls.append(onset(x,sr,0,thr))
print('cascade lead',ls)
