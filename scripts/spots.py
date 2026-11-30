"""手順4: Wikidata の検索結果から駅ごとの名所(1km以内・最大3件)を付けて site/data.json に出力する"""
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
d=json.load(open('build/data_off.json',encoding='utf-8'))
def dist(a,b):
  p=(b['la']-a['la'])*math.pi/180;q=(b['lo']-a['lo'])*math.pi/180
  h=math.sin(p/2)**2+math.cos(a['la']*math.pi/180)*math.cos(b['la']*math.pi/180)*math.sin(q/2)**2
  return 12742*math.asin(math.sqrt(h))
cnt=0
for g in d['G']:
  c=sorted([(p['k']*(0.4 if set(p['t'].split('|'))<={'超高層建築物','高層建築物','オフィスビル','建築物','高層キャンパス'} else 1),p['n']) for p in P if dist(g,p)<=1.0],reverse=True)[:3]
  g['sp']=[n for k,n in c]
  if c and not g['o']: cnt+=1
print('stations with spots (Wikidata)',cnt,'/',sum(1 for g in d['G'] if not g['o']))

# 手動の上書き・追加（data/manual_spots.csv）
#   駅名,名所1,名所2,名所3   … その駅の名所を書いたものに置き換える（名所が空なら名所なしにする）
#   +駅名,名所1,…            … 書いた名所を先頭に置き、残りの枠を Wikidata の名所で埋める
#   # で始まる行はコメント。同じ名前の駅（浅草・早稲田など）はすべてに当てる
# 手動で決めた駅には sm を付ける（1: 上書き、2: 追加）。アプリの注記の出し分けに使う
MAN='data/manual_spots.csv'
try: lines=open(MAN,encoding='utf-8-sig').read().splitlines()
except FileNotFoundError: lines=[]
byname=collections.defaultdict(list)
for g in d['G']: byname[g['n']].append(g)
seen,unknown=set(),[]
for row in csv.reader(lines):
  if not row or not row[0].strip() or row[0].lstrip().startswith('#'): continue
  name=row[0].strip();add=name.startswith('+');name=name.lstrip('+').strip()
  sp=[x.strip() for x in row[1:] if x.strip()]
  if len(sp)>3: raise SystemExit(f'{MAN}: {name} の名所が4件以上あります（最大3件）')
  if name=='駅名' and not add: continue  # 見出し行
  if name in seen: raise SystemExit(f'{MAN}: {name} が2回書かれています')
  seen.add(name)
  if name not in byname: unknown.append(name);continue
  for g in byname[name]:
    if add: g['sp']=(sp+[x for x in g['sp'] if x not in sp])[:3];g['sm']=2
    else: g['sp']=sp;g['sm']=1
if unknown: raise SystemExit(f'{MAN}: 次の駅名が見つかりません: '+'、'.join(unknown))
print('manual',len(seen),'stations; stations with spots',sum(1 for g in d['G'] if g['sp'] and not g['o']))
json.dump(d,open('site/data.json','w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
