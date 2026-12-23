"""Enemy sheets redrawn by an image model -> pixel pictures in the original colours -> extracted/hd/redrawn.pkl

Reads extracted/hd/enemies.json (which frame is where), ref_*.png, ref_*_mask.png and new_*.png. hd_build.py puts the result
over its own drawings. Sheets that are missing are left out.
"""
from hd_smooth import *
import json,pickle
from collections import Counter,defaultdict
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace('\\','/')
from shubibinman import hd as H,rom
from shubibinman.sprites import ENEMIES
from shubibinman.viewer import frame_surface
O=ROOT+'/extracted/hd/';K=2;N=1024;NEW='_0.8_0.5_0.6_1.png'
def cd(a,b):
    r=a[0]-b[0];g=a[1]-b[1];c=a[2]-b[2];m=(a[0]+b[0])/512;return (2+m)*r*r+4*g*g+(3-m)*c*c
def raw(path):b=pygame.image.tobytes(pygame.image.load(path),'RGBA');return [b[i:i+4] for i in range(0,len(b),4)]
def three(n):return raw(O+f'new_{n}{NEW}'),raw(O+f'ref_{n}.png'),raw(O+f'ref_{n}_mask.png')
def stats(n):
    R,B,M=three(n);r=[];idx=[i for i in range(0,N*N,5) if M[i][3]>127]
    for P in(R,B):
        for c in range(3):v=[P[i][c] for i in idx];r+=[sum(v),sum(x*x for x in v)]
    return len(idx),r
def colours(w,h,num,cols):
    """the picture's own colours, then the middle of those that touch"""
    adj=Counter()
    for y in range(h):
        for x in range(w):
            a=num[y*w+x]
            for X,Y in((x+1,y),(x,y+1)):
                if X<w and Y<h and a and num[Y*w+X] not in(0,a):adj[tuple(sorted((a,num[Y*w+X])))]+=1
    pairs=[list(k) for k,v in adj.most_common(40) if v>=2 and cd(cols[k[0]-1],cols[k[1]-1])<60000]
    return pairs,[None]+[tuple(c) for c in cols]+[tuple((a+b)//2 for a,b in zip(cols[i-1],cols[j-1])) for i,j in pairs]
def sheet(a):
    n,pos,T,frames=a;R,B,M=three(n);out={};step=N//128//K
    for f,x0,y0,w,h in pos:
        _,_,num,cols=frames[f];pairs,pal=colours(w,h,num,cols);W,HH=w*K,h*K;Q=[0]*(W*HH);memo={}
        dark=min(range(1,len(cols)+1),key=lambda i:sum(pal[i]))
        for y in range(HH):
            for x in range(W):
                o=num[(y//K)*w+x//K];cnt=Counter()
                for j in range(step):
                    for i in range(step):
                        at=((y0*K+y)*step+j)*N+(x0*K+x)*step+i
                        if M[at][3]<128:cnt[0]+=1;continue
                        r=[(R[at][c]-T[c][0])*T[c][2]+T[c][1] for c in range(3)];oc=pal[o] if o else B[at];b=[.6*oc[c]+.4*B[at][c] for c in range(3)]
                        # where the model changed the hue, the original has more say
                        lr=sum(r)/3;lb=sum(b)/3;ch=sum(abs((r[c]-lr)-(b[c]-lb)) for c in range(3));k=.6+3*max(0,min(1,(ch-50)/80))
                        t=tuple(int(max(0,min(255,(r[c]+k*b[c])/(1+k))))//4*4+2 for c in range(3))
                        if t not in memo:memo[t]=min(range(1,len(pal)),key=lambda c:cd(pal[c],t))
                        cnt[memo[t]]+=1
                Q[y*W+x]=cnt.most_common(1)[0][0]
        g=lambda x,y:Q[y*W+x] if 0<=x<W and 0<=y<HH else 0
        res=Q[:]
        for y in range(HH):
            for x in range(W):
                i=y*W+x;e=Q[i]
                if not e:continue
                nb=[g(x+1,y),g(x-1,y),g(x,y+1),g(x,y-1)]
                if 0 in nb:                             # close the outline, but only where the original has one
                    o=[num[Y*w+X] for Y in range(max(0,y//K-1),min(h,y//K+2)) for X in range(max(0,x//K-1),min(w,x//K+2))];o0=num[(y//K)*w+x//K] or e
                    if o0==dark or sum(pal[o0])<200 or o.count(dark)>=2 and sum(pal[o0])<600:res[i]=dark
                    continue
                al=nb+[g(x+1,y+1),g(x-1,y-1),g(x+1,y-1),g(x-1,y+1)]
                if e not in al:                         # single pixels
                    c=Counter(z for z in al if z).most_common(1)
                    if c and c[0][1]>=3:res[i]=c[0][0]
        out[f]=(pairs,pal,res)
    return out
def steady(frames,made,anchors):
    """the same original surroundings get the same new pixels in every frame, so that nothing flickers"""
    par={};first={}
    def find(a):
        while par[a]!=a:par[a]=par[par[a]];a=par[a]
        return a
    for f in sorted(made):
        w,h,num,cols=frames[f];ax,ay=anchors[f];c=[None]+[tuple(z) for z in cols];q=[c[v] for v in num]
        pad=lambda x,y:q[y*w+x] if 0<=x<w and 0<=y<h else None
        for y in range(h):
            for x in range(w):
                if not q[y*w+x]:continue
                me=(f,y,x);par[me]=me
                for key in((5,)+tuple(pad(x+i,y+j) for j in range(-2,3) for i in range(-2,3)),(3,x-ax,y-ay)+tuple(pad(x+i,y+j) for j in(-1,0,1) for i in(-1,0,1))):
                    o=first.setdefault(key,me)
                    if o!=me:
                        a,b=find(o),find(me)
                        if a!=b:par[max(a,b)]=min(a,b)
    out={f:list(v[2]) for f,v in made.items()}
    for me in par:
        r=find(me)
        if r==me:continue
        (f,y,x),(F,Y,X)=me,r;w,W=frames[f][0]*2,frames[F][0]*2;pal,PAL=made[f][1],made[F][1]
        for j in(0,1):
            for i in(0,1):
                v=made[F][2][(2*Y+j)*W+2*X+i];out[f][(2*y+j)*w+2*x+i]=min(range(1,len(pal)),key=lambda c:cd(pal[c],PAL[v])) if v else 0
    return out
def one(a):
    name,frames,made=a;d=rom.load().data;s={e.name.lower():e for e in ENEMIES}[name.lower()];out={}
    anchors={f:frame_surface(d,s,f)[1] for f in made};new=steady(frames,made,anchors)
    for f,q in new.items():
        w,h,num,cols=frames[f];pairs=made[f][0]
        key,turn,view,order=H.upright(w,h,num);at={n:i+1 for i,n in enumerate(order)};n=len(order);q=bytes(q)
        table=bytes([0]+[at.get(i,0) for i in range(1,n+1)]+list(range(n+1,256)))
        out[key]=(w,h,view,[[at[a],at[b]] for a,b in pairs],H.turned(2*w,q,turn).translate(table))
        k,t,v,_=H.upright(w,h,bytes(bool(z) for z in num));out[k]=(w,h,v,[],H.turned(2*w,bytes(bool(z) for z in q),t))  # the white flash
    return name,len(new),len(frames),out
if __name__=='__main__':
    t=time.time();F=pickle.load(open(O+'hdc.pkl','rb'))[2];info=json.load(open(O+'enemies.json'));info={n:p for n,p in info.items() if os.path.exists(O+f'new_{n}{NEW}')}
    with Pool(8) as p:
        st=dict(zip(info,p.map(stats,info,1)));jobs=[];sets=defaultdict(dict)
        for name in F:
            ns=[n for n in info if n.rsplit('-',1)[0]==name]
            if not ns:continue
            tot=sum(st[n][0] for n in ns);v=[sum(st[n][1][i] for n in ns)/tot for i in range(12)];T=[]
            for c in range(3):ra,rb=v[2*c],v[6+2*c];T.append((ra,rb,((v[7+2*c]-rb*rb)/max(1,v[1+2*c]-ra*ra))**.5))
            jobs+=[(n,info[n],T,{f[0]:F[name][1][f[0]] for f in info[n]}) for n in ns]
        for job,r in zip(jobs,p.map(sheet,jobs,1)):sets[job[0].rsplit('-',1)[0]].update(r)
        A={}
        for name,n,of,out in p.imap_unordered(one,[(n,F[n][1],m) for n,m in sets.items()],1):A.update(out);print(name,n,'of',of,flush=True)
    pickle.dump(A,open(O+'redrawn.pkl','wb'));print(len(A),'pictures',round(time.time()-t),'s')
