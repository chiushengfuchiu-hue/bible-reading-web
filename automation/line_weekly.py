import datetime as dt
import json, os, re, urllib.request, urllib.error, urllib.parse, uuid
from check import ROOT, TZ, read, check
from media_live import enrich, vid
BASE='https://chiushengfuchiu-hue.github.io/bible-reading-web/'
REPO='chiushengfuchiu-hue/bible-reading-web'
GOOD={'已存在','已公開','RSS 已收錄'}

def get(url, method='GET'):
    return urllib.request.urlopen(urllib.request.Request(url,method=method,headers={'User-Agent':'Bible-weekly-check'}),timeout=25)

def target(data, now, scheduled):
    if scheduled and not (now.weekday()==3 and now.hour>=12 or now.weekday()==4):
        return None
    day=now.date()
    if now.weekday()==3: day+=dt.timedelta(days=1)
    elif now.weekday()!=4:
        return max((w for w in data['weeks'] if w['plan']=='四' and w['release_date']<=day.isoformat()),key=lambda w:w['release_date'],default=None)
    return next((w for w in data['weeks'] if w['plan']=='四' and w['release_date']==day.isoformat()),None)

def scheduled_ready(w, now):
    m=w.get('scheduled_guide',{})
    try:
        t=dt.datetime.fromisoformat(m['publish_at'])
        deadline=dt.datetime.fromisoformat(w['release_date']+'T00:00:00+08:00')
        u=w.get('resources',{}).get('導讀影片')
        return bool(re.fullmatch(r'[A-Za-z0-9_-]{11}',m['video_id'])) and (not u or vid(u)==m['video_id']) and t.tzinfo is not None and t==deadline and now<t
    except (KeyError,ValueError,TypeError): return False

def share_entry(w):
    url='https://liff.line.me/2012903874-PMoGSofC/?'+urllib.parse.urlencode({'week':w['id'],'env':'production','route':'bible-e2'})
    return {'type':'text','text':f"【{w['year']} 年第 {w['week']} 週｜LINE 分享入口】\n點選下方網址，開啟原版分享預覽頁面。\n請確認影片公開及網站切換後，再分享至教會讀經群組。\n"+url}

def recorded(day):
    name='line-release-'+day
    url='https://api.github.com/repos/'+REPO+'/actions/artifacts?'+urllib.parse.urlencode({'name':name,'per_page':100})
    req=urllib.request.Request(url,headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
    with urllib.request.urlopen(req,timeout=25) as r: artifacts=json.load(r)['artifacts']
    return any(a['name']==name and not a['expired'] for a in artifacts)

def push(group,token,wid,kind,messages):
    key=str(uuid.uuid5(uuid.NAMESPACE_URL,REPO+'|'+wid+'|'+kind))
    req=urllib.request.Request('https://api.line.me/v2/bot/message/push',data=json.dumps({'to':group,'messages':messages},ensure_ascii=False).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','X-Line-Retry-Key':key},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=30) as r: print('LINE HTTP',r.status,'messages',len(messages))
    except urllib.error.HTTPError as e:
        if e.code==409 and e.headers.get('x-line-accepted-request-id'): print('LINE already accepted; duplicate skipped')
        else: raise SystemExit('LINE HTTP '+str(e.code))

def main():
    if os.getenv('GITHUB_REPOSITORY')!=REPO or os.getenv('GITHUB_REF')!='refs/heads/main': raise SystemExit('Production main only')
    if os.getenv('LINE_RELEASE_MODE')!='production': return
    now=dt.datetime.now(TZ); scheduled=os.getenv('GITHUB_EVENT_NAME')=='schedule'
    data=read(ROOT/'data.json'); w=target(data,now,scheduled)
    if not w: print('Outside delivery window or no release'); return
    wid=w['id']; assert re.fullmatch(r'四-20\d{2}-\d{2}',wid)
    if recorded(w['release_date']): print(wid,'already delivered'); return
    token=os.environ['LINE_CHANNEL_ACCESS_TOKEN'].strip(); group=os.environ['LINE_GROUP_ID'].strip()
    if not token or not re.fullmatch(r'C[0-9a-fA-F]{32}',group): raise SystemExit('Invalid LINE secrets')
    from line_preflight import deployed_issues
    issues=deployed_issues(w,data)
    report=check(ROOT,now); report['weeks']=[r for r in report['weeks'] if r['week']==wid]
    if len(report['weeks'])!=1: raise SystemExit('Target not in check report')
    enrich(report,data,ROOT,now)
    rows=report['weeks'][0]['rows']; ready=scheduled_ready(w,now)
    live=next((r for r in rows if r['item']=='導讀影片即時驗證'),{})
    if live.get('status')=='已公開':
        ready=True
    for r in rows:
        if r['item']=='本機發布快照': continue
        if ready and r['item'] in ('導讀影片網站連結','導讀影片即時驗證'): continue
        if r['status'] not in GOOD: issues.append(r['item']+'：'+r['status'])
    if issues:
        print(wid,'WAIT:', '；'.join(issues))
        if not scheduled or now.weekday()==4 and now.hour*60+now.minute>=450:
            push(group,token,wid,'diagnostic',[{'type':'text','text':('【發布資源尚未備妥】\n'+wid+'\n'+'\n'.join(issues))[:4900]}])
        return
    manifest=read(ROOT/'progress'/wid/'manifest.json')
    summary='【私人預覽｜發布資源備妥】\n'+wid+'\n'+now.strftime('%Y-%m-%d %H:%M 台灣時間')+'\n'
    for r in rows:
        if r['item']=='本機發布快照': continue
        status=r['status']
        if ready and r['item'] in ('導讀影片網站連結','導讀影片即時驗證'):
            status='已公開' if live.get('status')=='已公開' else '已排程：'+w['release_date']+' 00:00（同步紀錄）'
        summary+='✓ '+r['item']+'：'+status+'\n'
    summary+='請於影片公開及網站切換後自行分享。'
    pic=BASE+'progress/'+urllib.parse.quote(wid,safe='')+'/'+manifest['rev']
    push(group,token,wid,'ready',[{'type':'text','text':summary[:4900]},{'type':'image','originalContentUrl':pic+'.jpg','previewImageUrl':pic+'-preview.jpg'},share_entry(w)])
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f: f.write('release_date='+w['release_date']+'\n')
        (ROOT/'line-release-success.txt').write_text(wid+'\n',encoding='utf-8')
if __name__=='__main__': main()
