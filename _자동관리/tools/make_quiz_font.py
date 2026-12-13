# 기출 풀이 앱 웹 글꼴 만들기 — 산돌고딕 Neo Medium·SemiBold 에서 KS X 1001 한글 2350자 + 문제에 나온 글자만 남긴 woff2
# usage: python3 -I make_quiz_font.py _자동관리/quiz _자동관리/fonts _자동관리/quiz/fonts  (fonttools·brotli 필요). 다시 만들면 app.html 의 FONT_V 를 올린다
import json,glob,os,sys
from fontTools import subset
from fontTools.ttLib import TTFont
Q=sys.argv[1]; F=sys.argv[2]; out=sys.argv[3]
chars=set()
for p in glob.glob(Q+'/**/*.json',recursive=True)+[Q+'/app.html']:
    chars|=set(open(p,encoding='utf-8').read())
# KS X 1001 한글 2350자
for b1 in range(0xB0,0xC9):
    for b2 in range(0xA1,0xFF):
        try: chars.add(bytes([b1,b2]).decode('euc-kr'))
        except: pass
rng=list(range(0x20,0x7F))+list(range(0xA0,0x180))+list(range(0x2000,0x2070))+list(range(0x2100,0x2200))+list(range(0x2190,0x2300))+list(range(0x2460,0x2500))+list(range(0x25A0,0x2700))+list(range(0x3000,0x3040))+list(range(0x3131,0x3190))+list(range(0x3200,0x3300))+list(range(0xFF01,0xFF5F))
cps=sorted({ord(c) for c in chars if ord(c)>=0x20}|set(rng))
for w,fn in [('500','AppleSDGothicNeo-Medium.ttf'),('600','AppleSDGothicNeo-SemiBold.ttf')]:
    f=TTFont(os.path.join(F,fn))
    have=set(f.getBestCmap()); use=[c for c in cps if c in have]
    o=subset.Options(); o.flavor='woff2'; o.layout_features=['*']; o.name_IDs=['*']; o.notdef_outline=True; o.hinting=False; o.desubroutinize=True
    s=subset.Subsetter(o); s.populate(unicodes=use); s.subset(f)
    p=os.path.join(out,f'sdneo-{w}.woff2'); f.save(p); print(p,len(use),os.path.getsize(p))
