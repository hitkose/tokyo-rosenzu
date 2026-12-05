"""手順7（試験的機能）: OpenStreetMap の航路・貨物線・ケーブルカー/ロープウェイを site/osm.json に書き出す
元データ: data/raw/osm/*.json（Overpass API の結果。航路 route=ferry、貨物線 railway=rail かつ usage=freight/industrial、
  ケーブルカー railway=funicular、ロープウェイ aerialway=cable_car/gondola/mixed_lift）
ロープウェイ・ケーブルカー: ケーブルカーは国土数値情報（鉄道）の鋼索鉄道（線形・駅・事業者）、ロープウェイは OSM（名前・運営・両端の駅名）。
  ロープウェイの駅名は国土地理院最適化ベクトルタイルの注記を優先（data/raw/gsi/ に保存）。
  aerial の各要素: n 名前, k 種類, o 運営, src 出典(n02/osm), c 線形, st 駅[[名前,経度,緯度]...], len 長さkm
出力: site/osm.json = {"ferry":[{"n":名前,"c":[[経度,緯度],...]}...], "freight":[{"n":名前,"c":[...]}...]}
ライセンス: OpenStreetMap のデータは ODbL 1.0。site/osm.json も ODbL で提供する（アプリに「© OpenStreetMap contributors」を表示する）
範囲: 路線図の全駅を囲む範囲＋余白約20km（航路は一部でもかかっていれば全体を出す）。線は約10mの許容誤差で間引く
除外: 駅構内・操車場の線路（service=yard/siding/spur/crossover、名前に「番線」など）、遊園地の乗り物、撤去・廃止されたもの
"""
import json,glob,math,os,re,collections
# 範囲: 路線図の全駅（site/data.json）を囲む範囲＋余白約20km
_G=json.load(open('site/data.json',encoding='utf-8'))['G']
BBOX=(min(g['lo'] for g in _G)-0.25,min(g['la'] for g in _G)-0.2,max(g['lo'] for g in _G)+0.25,max(g['la'] for g in _G)+0.2)

def dp(pts,eps):
  if len(pts)<3: return pts
  (x1,y1),(x2,y2)=pts[0],pts[-1];dx,dy=x2-x1,y2-y1;L=math.hypot(dx,dy) or 1e-12
  i,dm=0,-1
  for k in range(1,len(pts)-1):
    x,y=pts[k];d=abs(dy*(x-x1)-dx*(y-y1))/L
    if d>dm: i,dm=k,d
  if dm<eps: return [pts[0],pts[-1]]
  return dp(pts[:i+1],eps)[:-1]+dp(pts[i:],eps)

out={'ferry':[],'freight':[],'aerial':[]};seen=set()
for p in sorted(glob.glob('data/raw/osm/[pf]*.json')):
  try: els=json.load(open(p,encoding='utf-8')).get('elements',[])
  except ValueError: print('skip (not JSON):',p);continue   # 取得に失敗した区画
  for e in els:
    if e['type']!='way' or e['id'] in seen or not e.get('geometry'): continue
    t=e.get('tags',{})
    kind=('ferry' if t.get('route')=='ferry' else 'freight' if t.get('railway')=='rail' and t.get('usage') in ('freight','industrial')
      else 'aerial' if t.get('railway')=='funicular' or t.get('aerialway') in ('cable_car','gondola','mixed_lift') else None)
    if not kind: continue
    n=t.get('name:ja') or t.get('name') or ''
    # 表示しないもの: 駅構内・操車場の線路、遊園地などの乗り物、撤去・廃止されたもの
    if t.get('service') in ('yard','siding','spur','crossover') or re.search(r'番線|引上|機回|仕訳|仕業|着発|機待|荷役|側線|留置|入換',n): continue
    if re.search(r'撤去|廃止|サイクリング|スカイサイクル|ジャングルクルーズ|マークトウェイン|スプラッシュ|ゴンドラ$|トランジット|カヌー|トムズ|セトラーズ|ヴェネツィアン',n): continue
    if any(t.get(k)=='yes' for k in ('disused','abandoned','amusement')) or t.get('leisure') or t.get('attraction'): continue
    c=[(g['lon'],g['lat']) for g in e['geometry']]
    if not any(BBOX[0]<x<BBOX[2] and BBOX[1]<y<BBOX[3] for x,y in c): continue
    seen.add(e['id'])
    # 往復を1本の輪で描いた線（始点と終点が同じ）は、始点から最も遠い点までの片道にする（そのままだと間引きで長さ0になる）
    if kind=='aerial' and len(c)>2 and c[0]==c[-1]:
      k=max(range(len(c)),key=lambda k:(c[k][0]-c[0][0])**2+(c[k][1]-c[0][1])**2);c=c[:k+1]
    c=dp(c,0.0001)
    if kind=='aerial':
      out[kind].append({'n':n,'k':{'gondola':'ゴンドラ','mixed_lift':'ゴンドラ'}.get(t.get('aerialway'),'ロープウェイ'),'o':t.get('operator',''),'src':'osm','fun':t.get('railway')=='funicular','c':[[round(x,5),round(y,5)] for x,y in c]});continue
    out[kind].append({'n':n,'c':[[round(x,5),round(y,5)] for x,y in c]})
# ---- ロープウェイ・ケーブルカーの路線情報と駅 ----
# ロープウェイ: OSM の線（名前・運営 operator）。駅は OSM の aerialway=station（data/raw/osm/s*.json）を線の両端から200m以内で探す
km=lambda a,b:math.hypot((a[0]-b[0])*math.cos(math.radians(a[1]))*111.32,(a[1]-b[1])*110.57)
stn=[]
for p in sorted(glob.glob('data/raw/osm/s*.json')):
  try: els=json.load(open(p,encoding='utf-8')).get('elements',[])
  except ValueError: continue
  for e in els:
    q=(e['lon'],e['lat']) if 'lon' in e else (e['center']['lon'],e['center']['lat']) if 'center' in e else None
    n=(e.get('tags') or {}).get('name:ja') or (e.get('tags') or {}).get('name')
    if q and n: stn.append((n,q))
# 国土地理院最適化ベクトルタイル（optimal_bvmap-v1）の注記から駅名（vt_code 422）を探す。タイルは data/raw/gsi/ に保存して使い回す
import urllib.request
def _tile(lon,lat,z):
  n=2**z;x=(lon+180)/360*n;y=(1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n;return int(x),int(y)
_gsi={}
def gsi_stations(lon,lat,z=15,code=422):
  """地理院の注記（code: 422 駅名、421 路線名）を [(文字, (経度,緯度))...] で返す"""
  return [(t,q) for c,t,q in gsi_anno(lon,lat,z) if c==code]
def gsi_anno(lon,lat,z=15):
  import mapbox_vector_tile as mvt
  x,y=_tile(lon,lat,z);key=(z,x,y)
  if key in _gsi: return _gsi[key]
  f=f'data/raw/gsi/{z}_{x}_{y}.pbf'
  if not os.path.exists(f):
    os.makedirs('data/raw/gsi',exist_ok=True)
    try:
      b=urllib.request.urlopen(urllib.request.Request(f'https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/{z}/{x}/{y}.pbf',headers={'User-Agent':'rosenzu-build/1.0 (static site build script)'}),timeout=30).read()
      open(f,'wb').write(b)
    except Exception as e: print('gsi tile failed',key,e);_gsi[key]=[];return []
  t=mvt.decode(open(f,'rb').read());out=[]
  for ft in t.get('Anno',{}).get('features',[]):
    pr=ft['properties']
    gt=ft['geometry']['type']
    if pr.get('vt_code') in (421,422) and pr.get('vt_text') and gt in ('Point','LineString'):
      # 路線名などの注記は文字の並びに沿った線のことがあるので、その中ほどの点を使う
      gc=ft['geometry']['coordinates'];gx,gy=gc if gt=='Point' else gc[len(gc)//2];ext=t['Anno'].get('extent',4096);n=2**z
      lo=(x+gx/ext)/n*360-180;la=math.degrees(math.atan(math.sinh(math.pi*(1-2*(y+1-gy/ext)/n))))
      out.append((pr['vt_code'],pr['vt_text'],(lo,la)))
  _gsi[key]=out;return out
RAILN={x['n'] for x in json.load(open('site/data.json',encoding='utf-8'))['G']}
def ends(c):
  """線の両端の駅名: 地理院地図の駅名（300m以内）を優先し、なければ OSM の aerialway=station（200m以内）"""
  r=[]
  for q in (c[0],c[-1]):
    g=min(gsi_stations(*q),key=lambda s:km(s[1],q),default=None)
    b=min(stn,key=lambda s:km(s[1],q),default=None)
    gn=g[0] if g and km(g[1],q)<0.3 else '';on=b[0] if b and km(b[1],q)<0.2 else ''
    # 地理院の駅名が近くの鉄道の駅（路線図の駅）のもので、OSM に別の駅名があれば OSM を使う
    if gn and on and re.sub('駅$','',gn) in RAILN and re.sub('駅$','',on)!=re.sub('駅$','',gn): gn=''
    nm=gn or on
    r.append([nm,round(q[0],5),round(q[1],5)])
  return r
aer=[]
for r in out['aerial']:
  if r.get('fun'): continue   # OSM のケーブルカーは使わない（国土数値情報のものを使う）
  r['st']=ends(r['c'])
  # OSM に名前がない線は、地理院地図の路線名の注記（vt_code 421。線から0.6km以内でロープウェイなどの名前）で補う
  if not r['n']:
    pts=r['c']+[[(r['c'][0][0]+r['c'][-1][0])/2,(r['c'][0][1]+r['c'][-1][1])/2]]
    cand=[(min(km(q,v) for v in pts),t) for v in pts for t,q in gsi_stations(*v,code=421) if re.search(r'ロープウ|ロープウエ|ゴンドラ|ケーブル|索道',t)]
    cand=[x for x in cand if x[0]<0.6]
    if cand: r['n']=min(cand)[1]
  aer.append(r)
# ケーブルカー: 国土数値情報（鉄道）の鋼索鉄道（N02_001=13）。線形と駅（並び順つき）
N=json.load(open('data/raw/N02-25_RailroadSection.geojson',encoding='utf-8'))['features']
S=json.load(open('data/raw/N02-25_Station.geojson',encoding='utf-8'))['features']
D=json.load(open('site/data.json',encoding='utf-8'))
have=[(s[2],s[1]) for l in D['L'] if 'ケーブル' in l['n'] or '鋼索' in l['n'] for s in l['s']]   # 路線図に入っているケーブルカーの駅
fun=collections.defaultdict(list)
for f in N:
  pr=f['properties']
  if pr['N02_001']=='13': fun[pr['N02_003'],pr['N02_004']].append(f['geometry']['coordinates'])
for (ln_,op),parts in sorted(fun.items()):
  pts=[tuple(x) for c in parts for x in c]
  if not any(BBOX[0]<x<BBOX[2] and BBOX[1]<y<BBOX[3] for x,y in pts): continue
  # 部分線をつないで1本にする（端点が近いものから順に）
  segs=[list(map(tuple,c)) for c in parts];line=segs.pop(0)
  while segs:
    best=min(range(len(segs)),key=lambda i:min(km(line[-1],segs[i][0]),km(line[-1],segs[i][-1]),km(line[0],segs[i][0]),km(line[0],segs[i][-1])))
    g=segs.pop(best);ds=[km(line[-1],g[0]),km(line[-1],g[-1]),km(line[0],g[-1]),km(line[0],g[0])];k=ds.index(min(ds))
    line=line+g if k==0 else line+g[::-1] if k==1 else g+line if k==2 else g[::-1]+line
  sts=[]
  for f in S:
    pr=f['properties']
    if pr['N02_003']==ln_ and pr['N02_004']==op:
      cs=f['geometry']['coordinates'];q=(sum(x for x,y in cs)/len(cs),sum(y for x,y in cs)/len(cs))
      i=min(range(len(line)),key=lambda i:km(line[i],q));sts.append((i,pr['N02_005'],q))
  if any(km(q,h)<0.3 for _,_,q in sts for h in have): continue   # 路線図にすでにある（箱根のケーブルカーなど）
  sts.sort()
  name=ln_ if ln_ not in ('鋼索線','ケーブルカー') else op+' '+ln_
  aer.append({'n':name,'k':'ケーブルカー','o':op,'src':'n02','c':[[round(x,5),round(y,5)] for x,y in dp(line,0.0001)],'st':[[n,round(q[0],5),round(q[1],5)] for _,n,q in sts]})
out['aerial']=aer
# 名前のない短い線と、同じ名前で上り下りなどが2本ある重複は除く
seen_n=set();keep=[]
for r in out['aerial']:
  l_=sum(km(r['c'][i],r['c'][i+1]) for i in range(len(r['c'])-1))
  key=(r['n'],tuple(sorted(x[0] for x in r['st'])))
  if not r['n'] or l_<0.05 or key in seen_n: continue
  seen_n.add(key);keep.append(r)
out['aerial']=keep
for r in out['aerial']: r['len']=round(sum(km(r['c'][i],r['c'][i+1]) for i in range(len(r['c'])-1)),2)
for k in out: out[k].sort(key=lambda r:(r['n'],r['c'][0]))
json.dump(out,open('site/osm.json','w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
print('ferry',len(out['ferry']),'freight',len(out['freight']),'aerial',len(out['aerial']),round(os.path.getsize('site/osm.json')/1024),'KB')
