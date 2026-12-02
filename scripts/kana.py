"""手順4.5: 駅名のふりがなを Wikidata（CC0）から付ける → site/data.json の G[].k
駅データ.jp の無料版にはカナがないため。data/raw/wikidata_kana.csv（鉄道駅の名前・読み P1814・位置）を使う。
同じ駅名（「駅」「停留場」などと〈〉内の副名を除いて比べる）で、1.5km 以内にあるものの読みを採る。
複数あるときは最も多い読み、同数なら近いもの。見つからない駅は k を付けない（アプリはふりがなを出さない）。
"""
import csv,json,math,re,collections
def norm(n): return re.sub(r'(駅|停留場|停留所|電停|信号場)$','',re.sub(r'[〈（(].*?[〉）)]','',n)).replace('ヶ','ケ').replace('ヵ','カ').strip()
def strip_kana(k): return re.sub(r'(えき|ていりゅうじょう|ていりゅうしょ|でんてい)$','',re.sub(r'[（(].*?[）)]','',k)).strip()
def km(a,b,c,d):
  K=math.cos(math.radians((a+c)/2));return math.hypot((d-b)*K*111.32,(c-a)*110.57)
by=collections.defaultdict(list)
for r in csv.DictReader(open('data/raw/wikidata_kana.csv',encoding='utf-8-sig')):
  k=strip_kana(r['kana'])
  if k and re.fullmatch(r'[ぁ-ゖー・ 　ゔ]+',k): by[norm(r['label'])].append((float(r['lat']),float(r['lon']),k))
d=json.load(open('site/data.json',encoding='utf-8'))
hit=0
for g in d['G']:
  c=[(km(g['la'],g['lo'],a,b),k) for a,b,k in by.get(norm(g['n']),[]) if km(g['la'],g['lo'],a,b)<1.5]
  if not c: g.pop('k',None);continue
  n=collections.Counter(k for _,k in c)
  g['k']=min(n,key=lambda k:(-n[k],min(x for x,kk in c if kk==k)))
  hit+=1
print('kana',hit,'/',len(d['G']))
json.dump(d,open('site/data.json','w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
