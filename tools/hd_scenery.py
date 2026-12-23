"""Scenery, machines and effects for the image model, and back.

`pack` cuts the maps into sheets of 128x128 that together show every tile, and lays out what is built from single tiles
-> extracted/hd/ref_*.png, ref_*_mask.png, scenery.json. Another program redraws them -> new_*.png.
`build` turns those back into pixel pictures in the original colours -> extracted/hd/scenery.pkl, which hd_build.py uses.
Sheets that are missing are left out."""
from hd_smooth import *
import json,pickle
from collections import Counter
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace('\\','/')
from shubibinman import hd as H
from hd_redrawn import cd,colours,stats,three,NEW,O
from hd_build import turnkey
N,K,SIDE=1024,2,128
def cover(T):
    need={q[0] for *_,cells,pats in T.values() for q in pats.values() if len(q[4])>1};cand=[];out=[]
    for m,(w,h,cells,pats) in T.items():
        for y0 in range(0,max(1,h-7),2):
            for x0 in range(0,max(1,w-7),2):
                s={pats[cells[x,y]][0] for x in range(x0,min(w,x0+8)) for y in range(y0,min(h,y0+8))}&need
                if s:cand.append((m,x0,y0,s))
    while need:
        cand=[(m,x,y,s&need) for m,x,y,s in cand if s&need];m,x,y,s=max(cand,key=lambda c:len(c[3]));need=need-s;out.append((m,x,y))
    return out
def paint(a):
    n,num,cols,W,HH=a;s=pygame.Surface((SIDE,SIDE),pygame.SRCALPHA)
    for x,y,w,h,v,c in num:s.blit(pygame.image.frombuffer(b''.join(bytes((*c[i-1],255)) if i else bytes(4) for i in v),(w,h),'RGBA'),(x,y))
    im=load(s)
    for _ in range(3):im=smooth2(im)
    b=save(im);pygame.image.save(b,O+f'ref_{n}_mask.png');f=pygame.Surface(b.get_size());f.fill((150,156,164));f.blit(b,(0,0));pygame.image.save(f,O+f'ref_{n}.png');return n
def things(P,F):
    """what the game draws that is neither a sprite of a set nor a letter"""
    from hd_collect import canon
    known={canon(*q[:3]) for _,r in F.values() for q in r.values()};out={}
    for part,v in P.items():
        if part<40:
            for k,q in v.items():
                if k not in known and k not in out and len(q[3])>=4 and q[0]*q[1]>=250 and max(q[:2])<=120:out[k]=q
    return out
def pack():
    P,T,F=pickle.load(open(O+'hdc.pkl','rb'));info={};J=[]
    for i,(m,x0,y0) in enumerate(cover(T)):
        w,h,cells,pats=T[m];n=f'map{m:03}-{i:03}';pos=[]
        for y in range(y0,min(h,y0+8)):
            for x in range(x0,min(w,x0+8)):
                q=pats[cells[x,y]];pos.append(((x-x0)*16,(y-y0)*16,16,16,q[3],q[4]))
        info[n]=[m,x0,y0];J.append((n,pos,0,0,0))
    X=Y=G=4;row=0;cur=[];k=0
    for q in sorted(things(P,F).values(),key=lambda q:-q[1]):
        w,h,v,c=q
        if X+w+G>SIDE:X=G;Y+=row+G;row=0
        if Y+h+G>SIDE:J.append((f'thing-{k:02}',cur,0,0,0));k+=1;cur=[];X=Y=G;row=0
        cur.append((X,Y,w,h,v,c));X+=w+G;row=max(row,h)
    J.append((f'thing-{k:02}',cur,0,0,0))
    for n,pos,*_ in J:
        if n.startswith('thing'):info[n]=[[x,y,w,h] for x,y,w,h,*_ in pos]
    with Pool(9) as p:list(p.imap_unordered(paint,J,2))
    pickle.dump({n:pos for n,pos,*_ in J},open(O+'scenery_parts.pkl','wb'));json.dump(info,open(O+'scenery.json','w'));print(len(J),'sheets',Counter(n.split('-')[0] for n in info))
def back(a):
    n,parts=a;R,B,M=three(n);k,v=stats(n);v=[z/max(1,k) for z in v];T=[]
    for c in range(3):T.append((v[2*c],v[6+2*c],((v[7+2*c]-v[6+2*c]**2)/max(1,v[1+2*c]-v[2*c]**2))**.5))
    out={};step=N//SIDE//K;tile=n.startswith('map')
    for x0,y0,w,h,num,cols in parts:
        if len(cols)<2:continue
        pairs,pal=colours(w,h,num,cols);Q=bytearray(w*h*4);memo={}
        for y in range(2*h):
            for x in range(2*w):
                o=num[y//2*w+x//2];cnt=Counter()
                # near the edge of a tile the original has more say: it meets others elsewhere
                edge=.7*max(0,2-min(x,y,2*w-1-x,2*h-1-y)) if tile else 0
                for j in range(step):
                    for i in range(step):
                        at=((y0*2+y)*step+j)*N+(x0*2+x)*step+i
                        if tile and not o or not tile and M[at][3]<128:cnt[0]+=1;continue
                        r=[(R[at][c]-T[c][0])*T[c][2]+T[c][1] for c in range(3)];oc=pal[o] if o else B[at];b=[.6*oc[c]+.4*B[at][c] for c in range(3)]
                        lr=sum(r)/3;lb=sum(b)/3;ch=sum(abs((r[c]-lr)-(b[c]-lb)) for c in range(3));kk=.5+edge+3*max(0,min(1,(ch-50)/80))
                        t=tuple(int(max(0,min(255,(r[c]+kk*b[c])/(1+kk))))//4*4+2 for c in range(3))
                        if t not in memo:memo[t]=min(range(1,len(pal)),key=lambda c:cd(pal[c],t))
                        cnt[memo[t]]+=1
                Q[y*2*w+x]=cnt.most_common(1)[0][0]
        key,val=turnkey(w,h,num,pairs,bytes(Q));out.setdefault(key,val)
        if not tile:
            k,t,vw,_=H.upright(w,h,bytes(bool(z) for z in num));out.setdefault(k,(w,h,vw,[],H.turned(2*w,bytes(bool(z) for z in Q),t)))
    return out
def build():
    t=time.time();parts=pickle.load(open(O+'scenery_parts.pkl','rb'));J=[(n,p) for n,p in parts.items() if os.path.exists(O+f'new_{n}{NEW}')];A={}
    with Pool(9) as p:
        for r in p.imap(back,J,1):
            for k,v in r.items():A.setdefault(k,v)
    pickle.dump(A,open(O+'scenery.pkl','wb'));print(len(J),'of',len(parts),'sheets',len(A),'pictures',round(time.time()-t),'s')
if __name__=='__main__':(pack if sys.argv[1:]==['pack'] else build)()
