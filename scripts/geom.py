"""手順1: 国土数値情報(N02)の線路形状から、駅間ごとの実際の線形を求めて build/geo.json に、線路上の駅の位置を build/anchor.json に出力する"""
import json,csv,math,collections,numpy as np,networkx as nx
from scipy.spatial import cKDTree
RAW='data/raw/'
N=json.load(open(RAW+'N02-25_RailroadSection.geojson',encoding='utf-8'))['features']
BB=(139.40,35.45,140.05,35.92)
segs=[]  # (op,name,coords)
for f in N:
  co=f['geometry']['coordinates']
  if any(BB[0]<x<BB[2] and BB[1]<y<BB[3] for x,y in co):
    segs.append((f['properties']['N02_004'],f['properties']['N02_003'],co))
K=math.cos(35.7*math.pi/180)
LAT0,LON0=35.69,139.74   # 距離計算の基準点
def xy(lo,la): return ((lo-LON0)*K*111.32,(la-LAT0)*110.57)  # km
_st=list(csv.DictReader(open(RAW+'station.csv',encoding='utf-8-sig')))
ln={r['line_cd']:r for r in csv.DictReader(open(RAW+'line.csv',encoding='utf-8-sig'))}
OPS={'2':['東日本旅客鉄道'],'3':['東海旅客鉄道'],'11':['東武鉄道'],'12':['西武鉄道'],'13':['京成電鉄','北総鉄道'],'14':['京王電鉄'],'15':['小田急電鉄'],'16':['東急電鉄'],'17':['京浜急行電鉄'],'18':['東京地下鉄'],'19':['相模鉄道','東日本旅客鉄道'],'119':['東京都'],'121':['埼玉高速鉄道'],'123':['首都圏新都市鉄道'],'125':['ゆりかもめ'],'148':['東京モノレール'],'149':['東京臨海高速鉄道'],'152':['北総鉄道','京成電鉄']}
# segment arrays per op for nearest-name detection
def seg_arr(filt):
  A=[];B=[];NM=[]
  for op,nm,co in segs:
    if not filt(op,nm): continue
    p=[xy(*c) for c in co]
    for i in range(len(p)-1): A.append(p[i]);B.append(p[i+1]);NM.append(nm)
  return np.array(A),np.array(B),NM
def pdist(P,A,B):
  AB=B-A;AP=P-A;t=np.clip((AP*AB).sum(1)/np.maximum((AB*AB).sum(1),1e-12),0,1)
  C=A+AB*t[:,None];return np.hypot(*(P-C).T)
def build(filt):
  G=nx.Graph();pts={}
  for op,nm,co in segs:
    if not filt(op,nm): continue
    p=[xy(*c) for c in co]
    for i in range(len(p)):
      k=(round(p[i][0],4),round(p[i][1],4));pts[k]=p[i]
      if i: 
        k0=(round(p[i-1][0],4),round(p[i-1][1],4))
        G.add_edge(k0,k,weight=math.dist(p[i-1],p[i]))
  keys=list(G.nodes);
  if not keys: return None
  arr=np.array(keys);T=cKDTree(arr)
  for i,j in T.query_pairs(0.02):
    G.add_edge(keys[i],keys[j],weight=math.dist(keys[i],keys[j])*3+0.3)   # 別の線路への乗り移り。並んだ線路を行き来してジグザグにならないよう重くする（1回0.3km分）
  return G,T,keys
EXCL={'11328','11311'}
jn=list(csv.DictReader(open(RAW+'join.csv',encoding='utf-8-sig')))
# which ekidata lines are in data, keyed by name? rebuild mapping using build.py order
import re
WARD=re.compile(r'^(?:東京都)?(千代田区|中央区|港区|新宿区|文京区|台東区|墨田区|江東区|品川区|目黒区|大田区|世田谷区|渋谷区|中野区|杉並区|豊島区|北区|荒川区|板橋区|練馬区|足立区|葛飾区|江戸川区)')
# 新幹線を足す（build.py と同じ。scripts/shinkansen.py）
from shinkansen import extend as _sk, ROUTE as SK_ROUTE
_sk(_st,ln,jn)
st={s['station_cd']:s for s in _st}
act={k:s for k,s in st.items() if s['e_status']=='0'}
inw={k for k,s in act.items() if s['pref_cd']=='13' and WARD.match(s['address'] or '')}
edges=collections.defaultdict(list)
for j in jn:
  a,b,l=j['station_cd1'],j['station_cd2'],j['line_cd']
  if l in EXCL or a not in act or b not in act: continue
  if a in inw or b in inw: edges[l].append((a,b))
cache={}
def graph_for(key,filt):
  if key not in cache: cache[key]=build(filt)
  return cache[key]
def route(G,T,keys,pa,pb,lim=1.6):
  comp=G.graph.get('comp')
  if comp is None:
    comp={};[comp.update({n:i for n in c}) for i,c in enumerate(nx.connected_components(G))];G.graph['comp']=comp
  da,ia=T.query(pa,k=12,distance_upper_bound=0.5);db,ib=T.query(pb,k=12,distance_upper_bound=0.5)
  cand=sorted((x+y,i,j) for x,i in zip(da,ia) for y,j in zip(db,ib) if x<1 and y<1 and comp[keys[i]]==comp[keys[j]])
  s=math.dist(pa,pb)
  for tot,i,j in cand[:6]:
    path=nx.shortest_path(G,keys[i],keys[j],weight='weight')
    L=sum(math.dist(path[m],path[m+1]) for m in range(len(path)-1))+tot
    if L<=max(lim*s,s+0.6): return [pa]+[list(p) for p in path]+[pb]
  return None
def trim(r):
  """駅の座標から最寄りの線路までを直線で継ぎ足すのをやめ、線路上で駅に最も近い点から始めて最も近い点で終える。
  駅データ.jp では同じ駅の各路線が同じ座標を持つことが多く、継ぎ足すと別々の線路を走る路線が駅の1点に
  無理やり集まって折れ曲がって見えるため。戻り値は (線形, 始点側の駅と線路の距離km, 終点側の距離km)"""
  pa,pb,path=r[0],r[-1],[tuple(p) for p in r[1:-1]]
  if len(path)<2: return r,0.0,0.0
  def near(p):
    best=None
    for k in range(len(path)-1):
      a,b=np.array(path[k]),np.array(path[k+1]);ab=b-a;L2=float((ab*ab).sum())
      t=0.0 if L2==0 else max(0.0,min(1.0,float(((np.array(p)-a)*ab).sum())/L2))
      q=a+ab*t;d=math.dist(p,q)
      if best is None or d<best[0]-1e-12: best=(d,k,t,(float(q[0]),float(q[1])))
    return best
  da,i,ti,qa=near(pa);db,j,tj,qb=near(pb)
  if (i,ti)>=(j,tj): return r,da,db   # 始点と終点の順が逆になるときは切りそろえない
  return [qa]+path[i+1:j+1]+[qb],da,db
def despike(pts,ang=100,short=0.08):
  """経路に残る短い行き戻り（向きが100度以上変わり、前後どちらかが80m未満の点）を取り除く"""
  pts=list(pts);changed=True
  while changed and len(pts)>2:
    changed=False
    for i in range(1,len(pts)-1):
      a,b,c=pts[i-1],pts[i],pts[i+1]
      ux,uy=b[0]-a[0],b[1]-a[1];vx,vy=c[0]-b[0],c[1]-b[1];la,lb=math.hypot(ux,uy),math.hypot(vx,vy)
      if la==0 or lb==0 or math.degrees(math.acos(max(-1,min(1,(ux*vx+uy*vy)/la/lb))))>ang and min(la,lb)<short:
        del pts[i];changed=True;break
  return pts
def _turn(a,b,c):
  ux,uy=b[0]-a[0],b[1]-a[1];vx,vy=c[0]-b[0],c[1]-b[1];la,lb=math.hypot(ux,uy),math.hypot(vx,vy)
  if la==0 or lb==0: return 0
  return math.degrees(math.acos(max(-1,min(1,(ux*vx+uy*vy)/la/lb))))
def dejog(pts,short=0.06):
  """並んだ線路へ乗り移る Z 字形の段（大きく曲がる→短い線→逆に曲がって元の向き）と、区間の端の折り返しを取り除く"""
  pts=list(pts);changed=True
  while changed and len(pts)>3:
    changed=False
    for i in range(1,len(pts)-2):
      a,b,c,d=pts[i-1],pts[i],pts[i+1],pts[i+2]
      if math.dist(b,c)<short and _turn(a,b,c)>40 and _turn(b,c,d)>40 and _turn(a,b,d)<35:
        del pts[i:i+2];changed=True;break
    if not changed:
      for i in (1,len(pts)-2):   # 端の折り返し（向きが150度以上変わる）
        if 0<i<len(pts)-1 and _turn(pts[i-1],pts[i],pts[i+1])>150:
          del pts[i];changed=True;break
  return pts
def dp(pts,eps=0.004):
  if len(pts)<3: return pts
  a,b=np.array(pts[0]),np.array(pts[-1]);P=np.array(pts[1:-1])
  d=pdist(P,np.repeat(a[None],len(P),0),np.repeat(b[None],len(P),0));i=int(d.argmax())
  if d[i]<eps: return [pts[0],pts[-1]]
  return dp(pts[:i+2],eps)[:-1]+dp(pts[i+1:],eps)
VIA={}
import os
if os.path.exists('data/via_points.csv'):
  for row in csv.DictReader(l for l in open('data/via_points.csv',encoding='utf-8') if not l.startswith('#')):
    VIA.setdefault((row['路線名'],row['駅1'],row['駅2']),[]).append((float(row['緯度']),float(row['経度'])))
# CSV の路線名はアプリの表示名（「(東京～熱海)」のような区間の注記を外したもの）で書く
import re as _re
_lname=lambda l:_re.sub(r'\([^)]*～[^)]*\)','',ln[l]['line_name'])
# 路線ごとの駅の位置の指定（data/station_pos.csv）。なければ駅データ.jp の座標
POS={}
if os.path.exists('data/station_pos.csv'):
  for row in csv.DictReader(l for l in open('data/station_pos.csv',encoding='utf-8') if not l.startswith('#')):
    POS[row['路線名'],row['駅名']]=(float(row['緯度']),float(row['経度']))
def spos(l,c):
  q=POS.get((_lname(l),act[c]['station_name']))
  return xy(q[1],q[0]) if q else xy(float(act[c]['lon']),float(act[c]['lat']))
geo={};anchor={};stats=collections.Counter()  # anchor: 駅コード → 線路上の駅の位置（km）
for l,es in edges.items():
  co=ln[l]['company_cd'];ops=OPS.get(co)
  if not ops: stats['noop']+=len(es);continue
  # detect N02 line names near this line's stations
  A,B,NM=seg_arr(lambda op,nm:op in ops)
  cs={c for e in es for c in e};cnt=collections.Counter()
  for c in cs:
    P=np.array(xy(float(act[c]['lon']),float(act[c]['lat'])))[None]
    d=pdist(np.repeat(P,len(A),0),A,B)
    for nm in {NM[i] for i in np.where(d<0.12)[0]}: cnt[nm]+=1
  names=frozenset(n for n,v in cnt.items() if v>=max(2,0.25*len(cs)) or (len(cs)<=3 and v>=1))
  if l in SK_ROUTE: names=frozenset([SK_ROUTE[l]])   # 新幹線は新幹線の線路だけを使う
  g1=graph_for((tuple(ops),names),lambda op,nm,ops=ops,names=names:op in ops and nm in names) if names else None
  g2=graph_for((tuple(ops),None),lambda op,nm,ops=ops:op in ops)
  rs={};ends=collections.defaultdict(list)
  for a,b in es:
    pa=spos(l,a);pb=spos(l,b)
    # 経由点（data/via_points.csv。スイッチバックの信号場など）があれば、駅→経由点→…→駅 の順にたどる
    key=(_lname(l),act[a]['station_name'],act[b]['station_name']);vs=VIA.get(key)
    if vs is None and (key[0],key[2],key[1]) in VIA: vs=VIA[(key[0],key[2],key[1])][::-1]
    pts=[pa]+[xy(lo,la) for la,lo in (vs or [])]+[pb];r=[];src='via' if vs else 'name'
    for p,q in zip(pts,pts[1:]):
      rr=route(*g1,p,q) if g1 else None
      if rr is None: rr=route(*g2,p,q);src='op' if not vs else src
      # 最後の手段: その路線自身の線路だけなら、直線距離の3倍まで遠回りを認める（急なカーブ・山岳路線）
      if rr is None and g1: rr=route(*g1,p,q,lim=3.0);src='name_long' if not vs else src
      if rr is None: r=None;break
      r+=rr if not r else rr[1:]
    if r is None: stats['straight']+=1;continue
    stats[src]+=1
    r,da,db=trim(r)
    for x in (da,db):
      if x>0.03: stats['station_off_track_30m']+=1
      stats['max_off_m']=max(stats['max_off_m'],round(x*1000))
    rs[a,b]=r;ends[a].append(r[0]);ends[b].append(r[-1])
  # この路線での駅の位置（その駅に接する区間の、線路上の端点の平均）。前後の区間の端をここにそろえてつなげる
  for c,ps in ends.items():
    anchor[c]=(sum(p[0] for p in ps)/len(ps),sum(p[1] for p in ps)/len(ps))
  for (a,b),r in rs.items():
    r=[anchor[a]]+list(r[1:-1])+[anchor[b]]
    r=dp(dejog(despike([tuple(p) for p in r])))
    geo[f'{l}|{a}|{b}']=[[round(35.69+y/110.57,5),round(139.74+x/(K*111.32),5)] for x,y in r]
# 直通運転の路線（data/through.csv）は、駅で2つの路線の線の端を同じ点にそろえる
if os.path.exists('data/through.csv'):
  import re as _re2
  nm=lambda n:_re2.sub(r'[〈（(].*?[〉）)]','',n).replace('ヶ','ケ').strip()
  bycode={}
  for row in csv.DictReader(l for l in open('data/through.csv',encoding='utf-8') if not l.startswith('#')):
    cs=[]
    for ln_name in (row['路線1'],row['路線2']):
      c=[c for c,s_ in act.items() if nm(s_['station_name'])==nm(row['駅名']) and _lname(s_['line_cd'])==ln_name and c in anchor] if any(_lname(l)==ln_name for l in edges) else []
      cs+=c[:1]
    if len(cs)<2: print('through: not found',row);continue
    pts=[bycode.get(c,anchor[c]) for c in cs]
    m=(sum(p[0] for p in pts)/len(pts),sum(p[1] for p in pts)/len(pts))
    for c in cs: bycode[c]=m
  ll=lambda p:[round(LAT0+p[1]/110.57,5),round(LON0+p[0]/(K*111.32),5)]
  for key,v in geo.items():
    l,a,b=key.split('|')
    if a in bycode: v[0]=ll(bycode[a])
    if b in bycode: v[-1]=ll(bycode[b])
  for c,m in bycode.items(): anchor[c]=m
  stats['through']=len(bycode)
print(stats,sum(len(v) for v in geo.values()))
json.dump(geo,open('build/geo.json','w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
# 駅の位置（線路上）。build.py が駅の丸の位置と、線形がない区間の端に使う
json.dump({c:[round(35.69+y/110.57,5),round(139.74+x/(K*111.32),5)] for c,(x,y) in sorted(anchor.items())},open('build/anchor.json','w',encoding='utf-8'),separators=(',',':'))
