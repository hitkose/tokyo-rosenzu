"""手順3: 同じ線路（または近くを並行する線路）を走る路線を、横にずらして描くための情報を付ける
   build/data.json → build/data_off.json

並行区間の見つけ方:
  各路線の線形を 20m おきにたどり、その点から 40m 以内に、ほぼ同じ向き（25度以内）で走る他の路線を探す。
  その点で並ぶ路線の並び順は、実際の線路の左右の位置で決める（8m 以内の差は同じ位置とみなし、
  路線番号の小さい順に左から並べる）。左右の基準の向きは、並ぶ路線のうち番号が最も小さい路線の進行方向。
出力:
  各路線の "w" に、"e" と同じ順で区間ごとの [頂点番号, ずらし量] を入れる（今は区間ごとに1つで、頂点番号は常に0）。
  ずらし量は「線幅の半分」単位の整数で、正なら進行方向の右へずらす。0 はずらさない。
  区間の中で切り替えると線が途切れて見えるため、切り替えは駅の上（区間の境目）だけにしている。
"""
import json,math,collections

D=0.040      # km: これより近くを並行していれば同じ区間とみなす
STEP=0.020   # km: 調べる間隔
PAR=math.cos(math.radians(25))
SAME=0.008   # km: 左右の位置の差がこれ以下なら同じ位置とみなす
SHARE=0.3    # 区間のうち、他路線と並んで走る部分がこの割合以上ならずらす
CELL=0.05

d=json.load(open('build/data.json',encoding='utf-8'))
L=d['L']
K=math.cos(math.radians(35.69))
xy=lambda la,lo:((lo-139.74)*K*111.32,(la-35.69)*110.57)

# 線形を km 単位の折れ線にする
poly={}
for li,l in enumerate(L):
  for k,(a,b) in enumerate(l['e']):
    g=l['g'][k]
    pts=[(g[m],g[m+1]) for m in range(0,len(g),2)] if g else [(l['s'][a][1],l['s'][a][2]),(l['s'][b][1],l['s'][b][2])]
    poly[li,k]=pts

# 線分を格子に登録する
segs=[];grid=collections.defaultdict(list)
for (li,k),pts in poly.items():
  P=[xy(*p) for p in pts]
  for j in range(len(P)-1):
    (x1,y1),(x2,y2)=P[j],P[j+1]
    if x1==x2 and y1==y2: continue
    si=len(segs);segs.append((li,x1,y1,x2,y2))
    for cx in range(math.floor((min(x1,x2)-D)/CELL),math.floor((max(x1,x2)+D)/CELL)+1):
      for cy in range(math.floor((min(y1,y2)-D)/CELL),math.floor((max(y1,y2)+D)/CELL)+1):
        grid[cx,cy].append(si)

def near(li,x,y,dx,dy):
  """点(x,y)・向き(dx,dy)の近くを並行する他路線ごとに、最も近い点と向きを返す"""
  best={}
  for si in grid.get((math.floor(x/CELL),math.floor(y/CELL)),()):
    lj,x1,y1,x2,y2=segs[si]
    if lj==li: continue
    vx,vy=x2-x1,y2-y1;n=math.hypot(vx,vy);ux,uy=vx/n,vy/n
    if abs(ux*dx+uy*dy)<PAR: continue
    t=max(0,min(n,(x-x1)*ux+(y-y1)*uy));px,py=x1+ux*t,y1+uy*t
    dd=math.hypot(px-x,py-y)
    if dd<D and (lj not in best or dd<best[lj][0]): best[lj]=(dd,px,py,ux,uy)
  return best

def offset_at(li,x,y,dx,dy):
  nb=near(li,x,y,dx,dy)
  if not nb: return 0
  mem=sorted([li]+list(nb))
  ref=mem[0]
  cx,cy=(dx,dy) if ref==li else nb[ref][3:5]
  # 基準の向きに対して右がプラスの横位置
  lat={li:0.0}
  for lj,(dd,px,py,ux,uy) in nb.items():
    lat[lj]=-(cx*(py-y)-cy*(px-x))
  order=sorted(mem,key=lambda m:(lat[m],m))
  # 近い位置どうしをまとめ、まとまりの中は路線番号順（左から）
  groups=[];cur=[order[0]]
  for m in order[1:]:
    if lat[m]-lat[cur[-1]]<=SAME: cur.append(m)
    else: groups.append(cur);cur=[m]
  groups.append(cur)
  seq=[m for gp in groups for m in sorted(gp)]
  n=len(seq);slot2=2*seq.index(li)-(n-1)   # 半線幅単位、基準の向きの右がプラス
  return slot2 if cx*dx+cy*dy>0 else -slot2

stat=collections.Counter()
for li,l in enumerate(L):
  W=[];G2=[]
  for k in range(len(l['e'])):
    pts=poly[li,k];P=[xy(*p) for p in pts]
    # 20m おきの点（各点がどの線分の上か、線分の始点からの距離）
    samp=[]
    for j in range(len(P)-1):
      (x1,y1),(x2,y2)=P[j],P[j+1];n=math.hypot(x2-x1,y2-y1)
      if n==0: continue
      ux,uy=(x2-x1)/n,(y2-y1)/n
      t=STEP/2
      while t<n:
        samp.append((j,t,x1+ux*t,y1+uy*t,ux,uy));t+=STEP
      if not samp or samp[-1][0]!=j: samp.append((j,n/2,x1+ux*n/2,y1+uy*n/2,ux,uy))
    # 区間ごとに1つのずらし量にする（駅の上でだけ切り替わる）。他路線と並ぶ部分が SHARE 以上なら、その部分で最も多い値
    raw=[offset_at(li,x,y,ux,uy) for j,t,x,y,ux,uy in samp]
    par=[v for v,(j,t,x,y,ux,uy) in zip(raw,samp) if near(li,x,y,ux,uy)]
    v=0
    if par and len(par)>=SHARE*len(raw):
      c=collections.Counter(par);v=min(c,key=lambda x:(-c[x],abs(x),x))
    w=[0,v];newpts=pts
    stat['pieces']+=len(w)//2;stat['offset_pieces']+=sum(1 for v in w[1::2] if v)
    W.append(w);G2.append([c for p in newpts for c in p])
  l['g']=G2;l['w']=W
print(dict(stat))
json.dump(d,open('build/data_off.json','w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
