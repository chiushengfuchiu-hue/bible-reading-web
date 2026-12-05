import datetime as dt, json, re, sys, os
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
TZ=dt.timezone(dt.timedelta(hours=8))
def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))
def valid(u):
    return isinstance(u,str) and urlsplit(u).scheme=="https" and bool(urlsplit(u).hostname)
def check(root, now):
    data=read(root/'data.json'); today=now.date().isoformat()
    weeks=sorted((w for w in data['weeks'] if w['plan']=='四' and w['release_date']>today),key=lambda w:w['release_date'])[:10]
    current=sorted((w for w in data['weeks'] if w['plan']=='四' and w['release_date']<=today),key=lambda w:w['release_date'])[-1:]
    result=[]
    for w in current+weeks:
        wid=w['id']; assert re.fullmatch(r'四-20\d{2}-\d{2}',wid)
        rows=[]
        def add(item,ok,detail): rows.append(dict(item=item,status='已存在' if ok else '需核對',detail=detail))
        days=w['days']; add('每日讀經進度',bool(days) and all(d.get('reading') for d in days),'網站資料檔檢查')
        g=root/'guides'/f'{wid}.json'; guide=read(g) if g.is_file() else {}
        add('每日導讀文章',bool(days) and all(str(guide.get('days',{}).get(str(i),'')).strip() for i in range(1,len(days)+1)) and not guide.get('issues'),'檢查導讀檔及解析警告')
        base=root/'progress'/wid; m=read(base/'manifest.json') if (base/'manifest.json').is_file() else {}; rev=m.get('rev','')
        add('LINE 進度圖片',m.get('id')==wid and m.get('days')==days and bool(re.fullmatch('[a-f0-9]{16}',rev)) and all((base/n).is_file() and (base/n).stat().st_size>0 for n in [rev+'.jpg',rev+'-preview.jpg']),'檢查索引及兩個圖片檔；非 Pages 線上驗證')
        for k in ['導讀影片','導讀 Podcast']:
            add(k+'網站連結',valid(w.get('resources',{}).get(k)),'僅檢查 HTTPS 連結，未驗證公開狀態')
        add('本機發布快照',(root/'release-status'/f'{wid}.json').is_file(),'不覆蓋本機快照')
        result.append(dict(week=wid,release_date=w['release_date'],rows=rows))
    if not result: raise ValueError('找不到適用周次')
    return dict(schema=1,scope='cloud_repository_check',checked_at=now.isoformat(),weeks=result)
def retain_evidence(report, previous):
    old={(w['week'],r['item'],r.get('resource_url')):r for w in previous.get('weeks',[]) for r in w.get('rows',[]) if r.get('resource_url')}
    for w in report['weeks']:
        for r in w['rows']:
            if r['status'] in ('已公開','RSS 已收錄'):
                r['last_verified_at']=report['checked_at']
            elif r['status']=='檢查失敗' and r.get('resource_url'):
                prior=old.get((w['week'],r['item'],r['resource_url']),{})
                if prior.get('last_verified_at'):
                    r['last_verified_at']=prior['last_verified_at']
                    r['detail']+='；上次成功確認：'+prior['last_verified_at']+'（僅供參考，非目前狀態）'
    return report

if __name__=='__main__':
    if os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('GITHUB_REPOSITORY')!='chiushengfuchiu-hue/bible-reading-web': raise SystemExit('Production repository only')
    now=dt.datetime.now(TZ); report=check(ROOT,now); from media_live import enrich; data=read(ROOT/'data.json'); enrich(report,data,ROOT,now); old=read(ROOT/'data.json');
    if data!=old:
        target=ROOT/'data.json'; temp=target.with_suffix('.tmp'); temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); temp.replace(target)
    out=ROOT/'cloud-status/latest.json'; out.parent.mkdir(exist_ok=True);
    try: previous=read(out)
    except (OSError,ValueError): previous={}
    retain_evidence(report,previous); tmp=out.with_suffix('.tmp'); tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(out)
    print('Checked',len(report['weeks']),'weeks')
