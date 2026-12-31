"""Read-only outline review. Treat alerts as review prompts. No repository imports or model needed."""
from pathlib import Path
import argparse,re,json,csv
HERE=Path(__file__).resolve().parent
def normalized(t):return re.sub(r'\s+','',t)
def quantities(t):return set(re.findall(r'\d+(?:\.\d+)?(?:秒|分钟|%|分|项|人|组|步)?',t))
def examine(source,deck):
    result=[]
    def issue(pg,kind,why):result.append(dict(page=pg,kind=kind,reason=why))
    if not (8<=len(deck['slides'])<=15):issue(0,'页数','正文应为8到15页，实际为'+str(len(deck['slides'])))
    for n,x in enumerate(deck['slides'],2):
        heading=x['heading']
        note=normalized(x.get('note',''))
        bullets=x.get('bullets',[])
        text=' '.join([heading]+bullets)
        if not note or note not in normalized(source):issue(n,'备注','未在原稿中连续逐字找到整条备注，需核对')
        if len(heading)>20:issue(n,'标题','标题长于20字')
        if len(bullets)<2 or len(bullets)>4:issue(n,'密度','要点数超出2至4条，需按版式复核')
        values=quantities(text)-quantities(source)
        if values:issue(n,'数字','稿中没有相同写法的数字或单位：'+'、'.join(sorted(values)))
        visible=normalized(''.join(bullets))
        if '不提供公开下载' in normalized(source) and ('公开下载索引' in visible or '索引提供公开下载' in visible) and '不提供公开下载' not in visible:
            issue(n,'否定词','样例规则命中，原稿限制公开下载，须核对权限表述')
        if '没有随机分配' in normalized(source) and '按随机分配' in visible:
            issue(n,'否定词','样例规则命中，原稿为非随机分配，须核对')
    return result
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--source',type=Path);a.add_argument('--outline',type=Path)
    args=a.parse_args()
    if args.source and args.outline:
        print(json.dumps(examine(args.source.read_text(encoding='utf-8-sig'),json.loads(args.outline.read_text(encoding='utf-8-sig'))),ensure_ascii=False,indent=2))
    else:
        rows=[];ghost=[]
        for phase in ('W2','W2-repeat'):
            for fn in sorted((HERE/phase).glob('S?-?/outline.json')):
                key=fn.parent.name
                deck=json.loads(fn.read_text(encoding='utf-8'))
                doc=(HERE/'W2'/(key[:2]+'.txt')).read_text(encoding='utf8')
                for item in examine(doc,deck):
                    rows.append(dict(phase=phase,sample=key,**item))
                ghost.append(f"## {phase} · {key}\n\n"+'\n'.join(f"{n}. {x['heading']}" for n,x in enumerate(deck['slides'],1)))
        with (HERE/'alerts.csv').open('w',encoding='utf-8-sig',newline='') as f:
            c=csv.DictWriter(f,fieldnames=list(rows[0]))
            c.writeheader();c.writerows(rows)
        (HERE/'ghost-deck.md').write_text('# 只读标题对照\n\nA 为原提示，B 为追加规则，D 为编辑示范。每组只读正文标题，依次找出问题、方法、结果和边界。\n\n'+'\n\n'.join(ghost)+'\n',encoding='utf8')
        from collections import Counter
        print(Counter(x['kind'] for x in rows))
