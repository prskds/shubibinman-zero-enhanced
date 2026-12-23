"""Step 1 of the HD book: lets the game play itself and notes every picture it draws -> extracted/hd/hdc.pkl"""
import os,sys,pickle,hashlib,time;os.environ['SDL_VIDEODRIVER']='dummy';os.environ['SDL_AUDIODRIVER']='dummy';ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace('\\','/');sys.path.insert(0,ROOT+'/src')
from multiprocessing import Pool
S=ROOT+'/extracted/hd/';os.makedirs(S,exist_ok=True)
def pat(s):
    import pygame
    w,h=s.get_size();b=pygame.image.tobytes(s.convert_alpha() if not s.get_flags()&pygame.SRCALPHA else s,'RGBA');seen={};n=bytearray()
    for i in range(0,len(b),4):
        c=b[i:i+4]
        if c[3]<128:n.append(0);continue
        n.append(seen.setdefault(c[:3],len(seen)+1)&255)
    return w,h,bytes(n),[tuple(c) for c in seen]
def key(w,h,n):return hashlib.blake2b(bytes((w&255,w>>8,h&255,h>>8))+n,digest_size=8).digest()
def flips(w,h,n):
    r=[n[y*w:y*w+w] for y in range(h)];yield n;yield b''.join(q[::-1] for q in r);yield b''.join(r[::-1]);yield b''.join(q[::-1] for q in r[::-1])
def canon(w,h,n):
    out=[]
    for f in flips(w,h,n):
        m={0:0};out.append(bytes(m.setdefault(c,len(m)) for c in f))
    return min(key(w,h,o) for o in out)
class Rec:
    def __init__(s):s.got={}
    def get_width(s):return 400
    def get_height(s):return 224
    def get_size(s):return 400,224
    def replace(s,*a):pass
    def fill(s,*a,**k):pass
    def get_clip(s):return None
    def set_clip(s,r):pass
    def blit(s,p,at,area=None):
        if p not in s.got:s.got[p]=1
def play(n):
    import pygame;pygame.init();pygame.display.set_mode((400,224))
    from shubibinman import rom,demo,stages,hd
    keep=stages.LayerRenderer.draw;stages.LayerRenderer.draw=lambda *a,**k:None
    g=demo.DemoScene(rom.load(),1);g.enter(n);out={};R=Rec();t0=time.time()
    for t in range(60*90):
        g.update(frozenset())
        for q in g.heroes:q.health=q.most
        if t%3==0:g.draw(R)
        if g.leaving or time.time()-t0>45:break
    for p in R.got:
        try:w,h,m,c=pat(p)
        except Exception as e:print(n,e);continue
        out.setdefault(canon(w,h,m),(w,h,m,c))
    return n,out
def show(part):
    import pygame;pygame.init();pygame.display.set_mode((400,224))
    from shubibinman import rom,opening,title,ending,text,stages
    stages.LayerRenderer.draw=lambda *a,**k:None
    R=Rec();r=rom.load();out={}
    if part==0:
        g=opening.OpeningScene(r)
        for t in range(60*75):
            g.update(frozenset())
            if t%2==0:g.draw(R)
            if g.done:break
    elif part==1:
        g=title.TitleScene(r)
        for t in range(700):
            g.update(frozenset({'start'}) if t in(200,) else frozenset({'down'}) if t==300 else frozenset())
            g.draw(R)
    elif part==2:
        g=ending.EndingScene(r,(1234567890,9876543210))
        for t in range(60*200):
            g.update(frozenset())
            if g.done:break
            if t%4==0:g.draw(R)
    elif part==4:  # who talks, and the Japanese letters
        from shubibinman import talks
        T=talks.TalkPainter(r.data);starts=[*talks.BEFORE.values(),*talks.AFTER.values(),talks.AT_THE_END,*(s for v in talks.BETWEEN.values() for s,_ in v)]
        for s in starts:
            for q in talks.Script(r.data,s).said:
                R.blit(T.face(q.face),(0,0))
                for l in q.lines:
                    for c in l:
                        if T.letter(c):R.blit(T.letter(c),(0,0))
    elif part>=5:  # the scenes acted out, one level each; and the first boss turning red
        from shubibinman import demo,areas,talks
        for n,a in enumerate(areas.AREAS):
            if a.level!=part-4:continue
            for two in(False,True):
                g=demo.DemoScene(r,a.level);g.start(two);g.enter(n)
                if a.name in talks.AFTER:g.talks.append(g._scene_here(talks.AFTER[a.name]))
                for t in range(6000):
                    if not g.talks:break
                    g.update(frozenset({'Y'} if t%4<2 else ()))
                    if t%3==0:g.draw(R)
                if part==5:
                    for i in g.boss_painter.pictures.values():R.blit(i[0] if isinstance(i,tuple) else i,(0,0))
    else:
        T=text.TextPainter(r.data)
        T.tiles_at(R,text.PLACE_TILES,0,0)
        for c in (text.WHITE,text.GOLD):T.write(R,''.join(map(chr,range(33,96))),0,0,c)
        for w in text.WORDS:T.word(R,w,0)
        for i in(0,1):T.face(R,i,0,0)
    for p in R.got:
        w,h,m,c=pat(p)
        if c and len(c)<200:out.setdefault(canon(w,h,m),(w,h,m,c))
    print(part,len(R.got),len(out),[ (v[0],v[1]) for v in out.values() if v[0]*v[1]>9000][:20]);return 100+part,out
def tiles(_):
    import pygame;pygame.init();pygame.display.set_mode((400,224))
    from shubibinman import rom,areas,stages
    d=rom.load().data;I={i.map:i for _,i in stages.layer_infos(d)};M={}
    for m in sorted({a.map for a in areas.AREAS}|{a.background for a in areas.AREAS}|{124,147,122,127,189,138,146}):
        L=stages.LayerRenderer(stages.load_layer(d,I[m]));cells={};pats={}
        for y in range(L.layer.height):
            for x in range(L.layer.width):
                k=L.layer.cell(x,y)
                if k not in pats:w,h,n,c=pat(L.metatile(k));pats[k]=(canon(w,h,n),w,h,n,c)
                cells[x,y]=k
        M[m]=(L.layer.width,L.layer.height,cells,pats)
    return M
OTHER={**{('set_01A7BF',i):0x29B49 for i in range(13,19)},**{('set_01ABB1',i):0x29DFB for i in range(10,24)}}  # two characters in one set
def frames(_):
    import pygame;pygame.init();pygame.display.set_mode((400,224))
    from shubibinman import rom,sprites as sp,viewer
    from shubibinman.tiles import decode_palette
    d=rom.load().data;o={}
    pals=dict(getattr(sp,'ENEMY_PALETTES',{}))
    for s in (*sp.ENEMIES,*[v for v in vars(sp).values() if isinstance(v,sp.SpriteSet) and v not in sp.ENEMIES]):
        if s in sp.HEROES or s.name in o:continue
        p=pals.get(s.name,sp.ROBOT_PALETTE);r={}
        for i in range(s.count):
            q,a=viewer.frame_surface(d,s,i,decode_palette(d,OTHER.get((s.name,i),p)))
            if q.get_width()>1:r[i]=pat(q)
        o[s.name]=(p,r)
    return o
if __name__=='__main__':
    t=time.time()
    with Pool(9) as p:
        a=p.map_async(tiles,[0]);b=p.map_async(frames,[0]);P=dict(p.imap_unordered(play,range(40)));P.update(p.map(show,range(11),1));T=a.get()[0];F=b.get()[0]
    if os.path.exists(S+'hdc.pkl'):  # what an earlier run met and this one did not
        for k,v in pickle.load(open(S+'hdc.pkl','rb'))[0].items():P.setdefault(k,{});[P[k].setdefault(a,b) for a,b in v.items()]
    pickle.dump((P,T,F),open(S+'hdc.pkl','wb'))
    print(round(time.time()-t),'s');fk={canon(w,h,n) for _,r in F.values() for w,h,n,c in r.values()}
    print('sprite sets',{k:len(v[1]) for k,v in F.items()},'unique',len(fk))
    al={};[al.update(v) for v in P.values()];ot={k:v for k,v in al.items() if k not in fk};print('others',len(ot),'big',sum(v[0]*v[1]>4096 for v in ot.values()),'area',sum(v[0]*v[1] for v in ot.values()))
    u={};[u.setdefault(q[0],m) for m,v in T.items() for q in v[3].values() if any(q[3])];print('maps',len(T),'unique tiles',len(u))
