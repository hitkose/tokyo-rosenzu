"""手順3: 同じ線路（または近くを並行する線路）を走る路線を、横にずらして描くための情報を付ける
   build/data.json → build/data_off.json

並行区間の見つけ方:
  各路線の線形を 20m おきにたどり、その点から 40m 以内に、ほぼ同じ向き（25度以内）で走る他の路線を探す。
  その点で並ぶ路線の並び順は、実際の線路の左右の位置で決める（8m 以内の差は同じ位置とみなし、
  路線番号の小さい順に左から並べる）。左右の基準の向きは、並ぶ路線のうち番号が最も小さい路線の進行方向。
出力:
  各路線の "w" に、"e" と同じ順で区間ごとの [頂点番号, ずらし量] を入れる（頂点番号は常に0）。
  ずらし量は「線幅の半分」単位の整数で、正なら進行方向の右へずらす。0 はずらさない。
  ずらし量は乗換駅から乗換駅までの「ひと続き」ごとに1つ。切り替わるのは乗換駅の上だけで、1路線だけの駅では段差が出ない。
"""
import json,math,collections

D=0.012      # km: これより近くを並行していれば同じ線路とみなしてずらす（ユーザー指定: 折れ曲がりのほうが重なりより問題。別々の線路の並走は重なってよい）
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
  if '新幹線' in L[li]['n']: continue   # 新幹線は在来線と別の線路。並びの計算に入れない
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
G=d['G']
def samples(pts):
  """線形を 20m おきにたどった点（各点の位置と向き）"""
  P=[xy(*p) for p in pts];out=[]
  for j in range(len(P)-1):
    (x1,y1),(x2,y2)=P[j],P[j+1];n=math.hypot(x2-x1,y2-y1)
    if n==0: continue
    ux,uy=(x2-x1)/n,(y2-y1)/n
    t=STEP/2;n0=len(out)
    while t<n:
      out.append((x1+ux*t,y1+uy*t,ux,uy));t+=STEP
    if len(out)==n0: out.append((x1+ux*n/2,y1+uy*n/2,ux,uy))   # 短い線分にも1点は取る
  return out
for li,l in enumerate(L):
  E=l['e'];ne=len(E)
  if '新幹線' in l['n']:   # 新幹線はずらさず、線路の上にそのまま描く
    l['w']=[[0,0] for _ in E];l['g']=[[c for p in poly[li,k] for c in p] for k in range(ne)];continue
  # ずらし量は「ひと続き」ごとに1つにする。ひと続き＝乗換駅（2路線以上）または路線の端・分岐から、次の乗換駅・端・分岐まで。
  # 1路線だけの駅の上でずらし量が変わると線が段違いになるため（例: 東急目黒線の不動前、JR横浜線の大口）。
  # 切り替わるのは複数の路線が集まる駅の上だけになる
  adj=collections.defaultdict(list)
  for k,(a,b) in enumerate(E): adj[a].append(k);adj[b].append(k)
  brk=lambda n:len(G[l['s'][n][0]]['l'])>=2 or len(adj[n])!=2
  # 区間ごとの点と、その点でのずらし量（区間の向き基準）
  raw={};par={}
  for k in range(ne):
    sm=samples(poly[li,k])
    raw[k]=[offset_at(li,x,y,ux,uy) for x,y,ux,uy in sm]
    par[k]=[bool(near(li,x,y,ux,uy)) for x,y,ux,uy in sm]
  val=[0]*ne;seen=set()
  for k0 in range(ne):
    if k0 in seen: continue
    # k0 を含むひと続きを、1路線だけの駅を通ってたどる。向き f: 区間を a→b の向きにたどるなら +1
    run=[(k0,1)];seen.add(k0)
    for end,sign in ((E[k0][1],1),(E[k0][0],-1)):
      node=end
      while not brk(node):
        nxt=[k for k in adj[node] if k not in seen]
        if not nxt: break
        k=nxt[0];seen.add(k);a,b=E[k]
        f=1 if a==node else -1
        run.append((k,f*sign));node=b if a==node else a
    # ひと続き全体で、他路線と並ぶ部分が SHARE 以上なら、その部分で最も多い値（ひと続きの向き基準）
    tot=sum(len(raw[k]) for k,f in run)
    pv=[v*f for k,f in run for v,pp in zip(raw[k],par[k]) if pp]
    v=0
    if pv and len(pv)>=SHARE*tot:
      c=collections.Counter(pv);v=min(c,key=lambda x:(-c[x],abs(x),x))
    for k,f in run: val[k]=v*f
    stat['runs']+=1
  # ずらし量は路線全体で1つにする（駅で値が変わると線に段差＝折れ曲がりができるため。ユーザー指定: 重なりより折れ曲がりのほうが問題）
  # 路線を端からたどって各区間の向き o（+1: a→b の向き）をそろえ、区間の長さで重み付けした最も多い値を使う
  o={};start=next((n for n in adj if len(adj[n])==1),E[0][0] if E else None);seen_n={start};q=[start]
  while q:
    n=q.pop()
    for k in adj[n]:
      if k in o: continue
      a,b=E[k];o[k]=1 if a==n else -1;m=b if a==n else a
      if m not in seen_n: seen_n.add(m);q.append(m)
  for k in range(ne): o.setdefault(k,1)
  wt=collections.Counter()
  for k in range(ne): wt[val[k]*o[k]]+=max(1,len(raw[k]))
  V=max(wt,key=lambda v:(wt[v],-abs(v),v)) if wt else 0
  val=[V*o[k] for k in range(ne)]
  W=[[0,val[k]] for k in range(ne)];G2=[[c for p in poly[li,k] for c in p] for k in range(ne)]
  stat['pieces']+=ne;stat['offset_pieces']+=sum(1 for v in val if v)
  l['g']=G2;l['w']=W
print(dict(stat))
json.dump(d,open('build/data_off.json','w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
