"""手順3: Wikidata の検索結果から駅ごとの名所(1km以内・最大3件)を付けて site/data.json に出力する"""
import csv,json,math,re,collections
rows=list(csv.DictReader(open('data/raw/wikidata.csv',encoding='utf-8-sig')))
INC=re.compile('美術館|博物館|科学館|記念館|資料館|神社|寺院|八幡宮|天満宮|東照宮|神宮|水天宮|教会|大聖堂|モスク|公園|庭園|御苑|植物園|動物園|水族館|展望塔|電波塔|ランドマーク|テーマ・パーク|遊園地|劇場|コンサート|ホール|アリーナ|スタジアム|野球場|競技場|屋内競技施設|商店街|電気街|問屋街|参道|交差点|史跡|日本の城|平城|総門|日本建築の門|吊橋|^橋$|塑像|観覧車|ショッピングセンター|複合商業施設|商業施設|建築複合体|離宮|迎賓館|王宮|議事堂|魚市場|国立図書館|ファッションビル|レトロテーマパーク|孔子廟|超高層建築物')
EXC=re.compile('廃止|破壊・解体|現存しない|かつて|廃駅|アミューズメント・ライド|ダーク・ライド|ホテル|事件|オリンピック|駅舎|鉄道駅|墓地')
best={}
for r in rows:
  t=r['types']
  if not t or EXC.search(t) or not any(INC.search(x) for x in t.split('|')): continue
  q=r['item']
  if q not in best: best[q]={'n':r['label'],'la':float(r['lat']),'lo':float(r['lon']),'k':int(r['links']),'t':t}
P=list(best.values())
# 超高層建築物は単独なら記事数12以上のみ
P=[p for p in P if not (set(p['t'].split('|'))<= {'超高層建築物','高層建築物','オフィスビル'} and p['k']<12)]
print(len(P))
d=json.load(open('build/data.json',encoding='utf-8'))
def dist(a,b):
  p=(b['la']-a['la'])*math.pi/180;q=(b['lo']-a['lo'])*math.pi/180
  h=math.sin(p/2)**2+math.cos(a['la']*math.pi/180)*math.cos(b['la']*math.pi/180)*math.sin(q/2)**2
  return 12742*math.asin(math.sqrt(h))
cnt=0
for g in d['G']:
  c=sorted([(p['k']*(0.4 if set(p['t'].split('|'))<={'超高層建築物','高層建築物','オフィスビル','建築物','高層キャンパス'} else 1),p['n']) for p in P if dist(g,p)<=1.0],reverse=True)[:3]
  g['sp']=[n for k,n in c]
  if c and not g['o']: cnt+=1
print('stations with spots',cnt,'/',sum(1 for g in d['G'] if not g['o']))
json.dump(d,open('site/data.json','w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
