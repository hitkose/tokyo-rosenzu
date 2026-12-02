"""手順2: 駅データ.jp の CSV から23区の駅・路線・接続を抽出し、geo.json の線形を付けて build/data.json に出力する"""
import csv,re,json,collections
RAW='data/raw/'
st=list(csv.DictReader(open(RAW+'station.csv',encoding='utf-8-sig')))
ln={r['line_cd']:r for r in csv.DictReader(open(RAW+'line.csv',encoding='utf-8-sig'))}
co={r['company_cd']:r for r in csv.DictReader(open(RAW+'company.csv',encoding='utf-8-sig'))}
jn=list(csv.DictReader(open(RAW+'join.csv',encoding='utf-8-sig')))
WARD=re.compile(r'^(?:東京都)?(千代田区|中央区|港区|新宿区|文京区|台東区|墨田区|江東区|品川区|目黒区|大田区|世田谷区|渋谷区|中野区|杉並区|豊島区|北区|荒川区|板橋区|練馬区|足立区|葛飾区|江戸川区)')
# 新幹線は駅データ.jp の無料版にないので、国土数値情報から作って足す（scripts/shinkansen.py）
from shinkansen import extend as _sk
_sk(st,ln,jn)
act={s['station_cd']:s for s in st if s['e_status']=='0'}
def ward(s):
  m=WARD.match(s['address'] or '') if s['pref_cd']=='13' else None
  return m.group(1) if m else None
inw={k for k,s in act.items() if ward(s)}
EXCL={'11328','11311'}
edges=collections.defaultdict(list)
for j in jn:
  a,b,l=j['station_cd1'],j['station_cd2'],j['line_cd']
  if l in EXCL or a not in act or b not in act: continue
  if a in inw or b in inw: edges[l].append((a,b))
lines=sorted(edges)
# 2026-12-03: 一部の色を日本語版 Wikipedia「日本の鉄道ラインカラー一覧」の記載値に直した（路線自身の色と判断できたものだけ）
COL={'11301':'#F68B1E','11302':'#9ACD32','11308':'#1069B4','11311':'#0074BE','11312':'#F15A22','11313':'#FFD400','11314':'#1069B4','11319':'#F68B1E','11320':'#00B261','11321':'#00AC9A','11323':'#F68B1E','11326':'#C9252F','11332':'#00B2E5','11333':'#E21F26','11343':'#91278F',
'21001':'#004098','21002':'#0067C0','21005':'#0067C0','21006':'#0067C0','22001':'#FF6600','22003':'#FF6600','22004':'#FF6600','22007':'#0099CC',
'23001':'#0060B0','23002':'#0067C0','23003':'#0067C0','23006':'#FF8800','24001':'#DD0077','24006':'#000088','24007':'#DD0077','25001':'#0085CE',
'26001':'#DA0442','26002':'#009CD2','26003':'#20A288','26004':'#F18C43','26005':'#EE86A7','26006':'#AE0378','26007':'#FCC70D','27001':'#E5171F','27002':'#E5171F','29003':'#041452',
'99301':'#B6007A','99302':'#E85298','99303':'#0079C2','99304':'#6CBB5A','99305':'#EE86A7','99307':'#00A6BF','99309':'#D80C18','99311':'#1E9AD6','99336':'#2F9AC9','99337':'#00418E','99340':'#00BDF2','99342':'#E5609B'}
def lname(l):
  n=ln[l]['line_name']
  return re.sub(r'\([^)]*～[^)]*\)','',n)
used=set()
for l in lines:
  for a,b in edges[l]: used.add(a);used.add(b)
# groups
gm=collections.defaultdict(list)
# 乗換駅のまとめ方: 駅データ.jp のグループコードが同じでも、駅名が違えば別の駅として扱う
# （例: 御茶ノ水と新御茶ノ水、京成関屋と牛田）。〈〉内の副名と「ヶ/ケ」の表記ゆれは同じ名前とみなす
def norm(n): return re.sub(r'[〈（(].*?[〉）)]','',n).replace('ヶ','ケ').strip()
def gkey(c): return act[c]['station_g_cd']+'|'+norm(act[c]['station_name'])
for c in used: gm[gkey(c)].append(c)
gkeys=sorted(gm,key=lambda k:(int(k.split('|')[0]),min(int(c) for c in gm[k])))
gidx={g:i for i,g in enumerate(gkeys)}
# 駅の位置は、線路上の位置（geom.py の build/anchor.json）があればそれを使う。なければ駅データ.jp の座標
ANC=json.load(open('build/anchor.json',encoding='utf-8'))
pos=lambda c:ANC.get(c) or [float(act[c]['lat']),float(act[c]['lon'])]
G=[]
for g in gkeys:
  mem=sorted(gm[g]);nm=collections.Counter(act[c]['station_name'] for c in mem)
  s0=act[min(mem,key=lambda c:(-nm[act[c]['station_name']],len(act[c]['station_name']),int(c)))]  # 最も多い表記、同数なら短い表記
  ws=[ward(act[c]) for c in mem];w=next((x for x in ws if x),'')
  G.append({'n':s0['station_name'],'w':w,'la':round(sum(pos(c)[0] for c in mem)/len(mem),5),'lo':round(sum(pos(c)[1] for c in mem)/len(mem),5),'l':[],'o':0 if w else 1})
L=[]
GEO=json.load(open('build/geo.json',encoding='utf-8'))
for li,l in enumerate(lines):
  cs=sorted({c for e in edges[l] for c in e},key=lambda c:(int(act[c]['e_sort'] or c),int(c)))
  ix={c:i for i,c in enumerate(cs)}
  L.append({'n':lname(l),'c':('#'+ln[l]['line_color_c']) if ln[l]['line_color_c'] else COL.get(l,'#888888'),'co':co[ln[l]['company_cd']]['company_name'],
    's':[[gidx[gkey(c)],round(pos(c)[0],5),round(pos(c)[1],5)] for c in cs],'e':[[ix[a],ix[b]] for a,b in edges[l]],'g':[[v for p in GEO[f'{l}|{a}|{b}'] for v in p] if f'{l}|{a}|{b}' in GEO else 0 for a,b in edges[l]]})
  for c in cs:
    gl=G[gidx[gkey(c)]]['l']
    if li not in gl: gl.append(li)
d={'L':L,'G':G}
s=json.dumps(d,ensure_ascii=False,separators=(',',':'))
open('build/data.json','w',encoding='utf-8').write(s)
print(len(G),sum(1-g['o'] for g in G),len(s))
