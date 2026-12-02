"""手順5: フォント（Zen Kaku Gothic New、SIL OFL 1.1）を、サイトで使う文字だけに絞って site/fonts/ に書き出す
Google Fonts や地理院のグリフに接続しないため（外部に閲覧者の情報を送らない）。
使う文字 = site/index.html の文言 + site/data.json の駅名・路線名・名所など + 英数字と記号
data.json や index.html の文言を変えたら実行し直す。元のフォントは assets/fonts/ に置く。
"""
import json,os,re
from fontTools import subset

SRC='assets/fonts'
OUT='site/fonts'
WEIGHTS={'400':'ZenKakuGothicNew-Regular.ttf','500':'ZenKakuGothicNew-Medium.ttf','700':'ZenKakuGothicNew-Bold.ttf'}

text=open('site/index.html',encoding='utf-8').read()
def walk(v):
  global text
  if isinstance(v,str): text+=v
  elif isinstance(v,list):
    for x in v: walk(x)
  elif isinstance(v,dict):
    for x in v.values(): walk(x)
walk(json.load(open('site/data.json',encoding='utf-8')))
chars=set(text)|{chr(c) for c in range(0x20,0x7f)}|set('　、。・ー〜～（）「」『』〈〉【】！？：％＋－×★☆…–—々ヶヵ０１２３４５６７８９')
chars={c for c in chars if c.isprintable() or c==' '}
unicodes=sorted(ord(c) for c in chars)
os.makedirs(OUT,exist_ok=True)
for w,f in WEIGHTS.items():
  opt=subset.Options();opt.flavor='woff2';opt.layout_features=['*'];opt.name_IDs=['*'];opt.notdef_outline=True
  font=subset.load_font(os.path.join(SRC,f),opt)
  s=subset.Subsetter(opt);s.populate(unicodes=unicodes);s.subset(font)
  path=os.path.join(OUT,f'zkgn-{w}.woff2');subset.save_font(font,path,opt)
  print(path,round(os.path.getsize(path)/1024),'KB')
print('characters',len(unicodes))
