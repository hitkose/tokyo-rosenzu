"""新幹線を国土数値情報（N02）から作り、駅データ.jp の形（駅・路線・接続）に足す
駅データ.jp の無料版には新幹線の駅がないため（ユーザー指示: 国土数値情報から作る）。

- 駅: N02 の駅（N02-25_Station.geojson、路線名に「新幹線」）。位置はホームの線の中点
- 駅の並び: その新幹線の線路（N02_003 が同じ路線名）をたどる順
- 同じ駅名の在来線の駅が 1.5km 以内にあれば、そのグループ（station_g_cd）に入れて同じ駅にまとめる
- 都道府県と住所（地域名の判定用）は、近くの在来線の駅から借りる
- 路線コードは 99991〜 の仮のもの（駅データ.jp で使われていない番号）（駅コードは路線コード＋3桁）。色は手で入れた仮の色（公式の色ではない）
"""
import json,math,re,collections

RAW='data/raw/'
LINES={  # 路線名 → (仮の路線コード, 事業者コード, 色)
  '東海道新幹線':('99991','3','1A6FB5'),
  '東北新幹線':('99992','2','2E9B55'),
  '上越新幹線':('99993','2','E0742B'),
  '北陸新幹線':('99994','2','8A5CB8'),
  '北海道新幹線':('99995','1','2AA198'),
}
OPNAME={'3':'東海旅客鉄道','2':'東日本旅客鉄道','1':'北海道旅客鉄道'}
ROUTE={v[0]:k for k,v in LINES.items()}   # geom.py が線路を探すときに使う: 仮の路線コード → N02 の路線名

def _km(a,b,c,d):
  K=math.cos(math.radians((a+c)/2));return math.hypot((d-b)*K*111.32,(c-a)*110.57)
def _norm(n): return re.sub(r'[〈（(].*?[〉）)]','',n).replace('ヶ','ケ').strip()

def extend(st,ln,jn):
  """st: 駅の行のリスト、ln: 路線コード→行、jn: 接続の行のリスト。新幹線の分を足す（足した駅の数を返す）"""
  S=json.load(open(RAW+'N02-25_Station.geojson',encoding='utf-8'))['features']
  N=json.load(open(RAW+'N02-25_RailroadSection.geojson',encoding='utf-8'))['features']
  act=[s for s in st if s['e_status']=='0' and s['lat'] and s['lon']]
  added=0
  for name,(lcd,ccd,col) in LINES.items():
    op=OPNAME[ccd]
    secs=[f['geometry']['coordinates'] for f in N if f['properties']['N02_003']==name and f['properties']['N02_004']==op]
    sts=[f for f in S if f['properties']['N02_003']==name and f['properties']['N02_004']==op]
    if not secs or not sts: continue
    # 線路をつないで一筆書きの点列にする（端から端へ。分岐はない前提）
    pts=[tuple(round(v,6) for v in p) for c in secs for p in c]
    adj=collections.defaultdict(set)
    for c in secs:
      for a,b in zip(c,c[1:]):
        a=tuple(round(v,6) for v in a);b=tuple(round(v,6) for v in b);adj[a].add(b);adj[b].add(a)
    ends=[p for p in adj if len(adj[p])==1] or [pts[0]]
    start=min(ends,key=lambda p:(-p[1],p[0]))  # 北（緯度の大きい）端から… 実際は並び順だけ使うので向きは問わない
    order={};q=collections.deque([start]);order[start]=0
    while q:
      p=q.popleft()
      for n in adj[p]:
        if n not in order: order[n]=order[p]+_km(p[1],p[0],n[1],n[0]);q.append(n)
    # 駅の位置（ホームの中点）と、線路上の距離
    rows=[]
    for f in sts:
      cs=f['geometry']['coordinates'];lo=sum(c[0] for c in cs)/len(cs);la=sum(c[1] for c in cs)/len(cs)
      near=min(order,key=lambda p:_km(la,lo,p[1],p[0]))
      rows.append((order[near],f['properties']['N02_005'],la,lo))
    rows.sort()
    seen=set();prev=None
    for i,(d,nm,la,lo) in enumerate(rows):
      if nm in seen: continue
      seen.add(nm)
      same=[s for s in act if _norm(s['station_name'])==_norm(nm) and _km(la,lo,float(s['lat']),float(s['lon']))<1.5]
      base=min(same or act,key=lambda s:_km(la,lo,float(s['lat']),float(s['lon'])))
      cd=f'{lcd}{i:03d}'
      st.append({'station_cd':cd,'station_g_cd':base['station_g_cd'] if same else cd,'station_name':nm,'line_cd':lcd,
        'pref_cd':base['pref_cd'],'address':base['address'],'lat':f'{la:.6f}','lon':f'{lo:.6f}','e_status':'0','e_sort':str(i)})
      if prev: jn.append({'line_cd':lcd,'station_cd1':prev,'station_cd2':cd})
      prev=cd;added+=1
    ln[lcd]={'line_cd':lcd,'company_cd':ccd,'line_name':name,'line_color_c':col,'e_sort':lcd}
  return added
