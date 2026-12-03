"""手順7（試験的機能）: OpenStreetMap の航路・貨物線・ケーブルカー/ロープウェイを site/osm.json に書き出す
元データ: data/raw/osm/*.json（Overpass API の結果。航路 route=ferry、貨物線 railway=rail かつ usage=freight/industrial、
  ケーブルカー railway=funicular、ロープウェイ aerialway=cable_car/gondola/mixed_lift）
出力: site/osm.json = {"ferry":[{"n":名前,"c":[[経度,緯度],...]}...], "freight":[{"n":名前,"c":[...]}...]}
ライセンス: OpenStreetMap のデータは ODbL 1.0。site/osm.json も ODbL で提供する（アプリに「© OpenStreetMap contributors」を表示する）
範囲: 路線図の全駅を囲む範囲＋余白約20km（航路は一部でもかかっていれば全体を出す）。線は約10mの許容誤差で間引く
除外: 駅構内・操車場の線路（service=yard/siding/spur/crossover、名前に「番線」など）、遊園地の乗り物、撤去・廃止されたもの
"""
import json,glob,math,os,re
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
for p in sorted(glob.glob('data/raw/osm/*.json')):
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
    if re.search(r'撤去|廃止|サイクリング|ジャングルクルーズ|マークトウェイン|スプラッシュ|ゴンドラ$|トランジット|カヌー|トムズ|セトラーズ|ヴェネツィアン',n): continue
    if any(t.get(k)=='yes' for k in ('disused','abandoned','amusement')) or t.get('leisure') or t.get('attraction'): continue
    c=[(g['lon'],g['lat']) for g in e['geometry']]
    if not any(BBOX[0]<x<BBOX[2] and BBOX[1]<y<BBOX[3] for x,y in c): continue
    seen.add(e['id'])
    c=dp(c,0.0001)
    out[kind].append({'n':n,'c':[[round(x,5),round(y,5)] for x,y in c]})
for k in out: out[k].sort(key=lambda r:(r['n'],r['c'][0]))
json.dump(out,open('site/osm.json','w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
print('ferry',len(out['ferry']),'freight',len(out['freight']),'aerial',len(out['aerial']),round(os.path.getsize('site/osm.json')/1024),'KB')
