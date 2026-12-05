import datetime as dt
import json, os, re, urllib.parse, urllib.request, uuid
from check import ROOT, TZ, read, check
from media_live import enrich, vid
from line_weekly import BASE, REPO, get

def next_week(data, now):
    friday=now.date()+dt.timedelta(days=(4-now.weekday())%7 or 7)
    return next(w for w in data['weeks'] if w['plan']=='四' and w['release_date']==friday.isoformat())

def issues_for(w, rows, now):
    by={r['item']:r for r in rows}; live=by.get('導讀影片即時驗證',{})
    m=w.get('scheduled_guide',{}); scheduled=False
    try:
        t=dt.datetime.fromisoformat(m['publish_at']); deadline=dt.datetime.fromisoformat(w['release_date']+'T04:00:00+08:00')
        scheduled=bool(re.fullmatch(r'[A-Za-z0-9_-]{11}',m['video_id'])) and now<t<=deadline and live.get('status')=='已排程（本機紀錄）' and vid(live.get('resource_url'))==m['video_id']
    except (KeyError,ValueError,TypeError): pass
    issues=[]
    for r in rows:
        name=r['item']; status=r['status']
        if name=='本機發布快照': continue
        if status in ('已存在','已公開','RSS 已收錄'): continue
        if scheduled and name in ('導讀影片網站連結','導讀影片即時驗證'): continue
        issues.append(name+'：'+status+'；'+('請在影音平台核對排程並同步發布狀態' if '影片' in name else '請補齊資源並同步正式站'))
    return issues

def deployed_issues(w, data):
    wid=w['id']; q=urllib.parse.quote(wid,safe=''); issues=[]
    def remote(path):
        with get(BASE+path+'?t='+str(int(dt.datetime.now(TZ).timestamp()))) as r: return json.load(r)
    try:
        d=remote('data.json'); rw=next(x for x in d['weeks'] if x['id']==wid)
        if any(rw.get(k)!=w.get(k) for k in ('days','resources','books','release_date','scheduled_guide')) or any(d.get('books',{}).get(b)!=data.get('books',{}).get(b) for b in w['books']): raise ValueError()
        if remote('guides/'+q+'.json')!=read(ROOT/'guides'/f'{wid}.json'): raise ValueError()
    except Exception: issues.append('正式站資料或導讀未確認同步；請檢查 Pages 部署')
    try:
        p='progress/'+q+'/'; m=remote(p+'manifest.json'); assert m==read(ROOT/'progress'/wid/'manifest.json') and m['days']==w['days'] and m['id']==wid and re.fullmatch('[a-f0-9]{16}',m['rev'])
        for suffix in ('.jpg','-preview.jpg'):
            with get(BASE+p+m['rev']+suffix,'HEAD') as r: assert r.headers.get_content_type()=='image/jpeg'
    except Exception: issues.append('雲端進度圖片未確認；請重新部署圖片')
    return issues

def main():
    if os.getenv('GITHUB_REPOSITORY')!=REPO or os.getenv('GITHUB_REF')!='refs/heads/main': raise SystemExit('Production main only')
    now=dt.datetime.now(TZ); scheduled=os.getenv('GITHUB_EVENT_NAME')=='schedule'
    if scheduled and now.weekday()!=3: raise SystemExit('Outside Thursday; manual check required')
    if os.getenv('LINE_RELEASE_MODE') != 'production':
        print('Production LINE disabled; no LINE message'); return
    token=os.getenv('LINE_CHANNEL_ACCESS_TOKEN','').strip(); group=os.getenv('LINE_GROUP_ID','').strip()
    if not token or not re.fullmatch(r'C[0-9a-fA-F]{32}',group): raise SystemExit('Invalid LINE secrets')
    wid='未確認週次'
    try:
        data=read(ROOT/'data.json'); w=next_week(data,now); wid=w['id']; report=check(ROOT,now); report['weeks']=[r for r in report['weeks'] if r['week']==wid]; assert len(report['weeks'])==1
        issues=deployed_issues(w,data); enrich(report,data,ROOT,now); issues+=issues_for(w,report['weeks'][0]['rows'],now)
    except Exception as e: issues=['預檢無法完成（'+type(e).__name__+'）；請查看 Actions 並重新執行']
    if not issues: print(wid,'READY; no LINE message'); return
    msg='【週四發布前預檢｜正式站】\n'+wid+'\n'+'\n'.join('・'+i for i in issues)+'\n請於週五發布前處理。私人影片排程僅依同步紀錄，非 YouTube 即時確認。'
    payload={'to':group,'messages':[{'type':'text','text':msg[:4900]}]}; key=str(uuid.uuid5(uuid.NAMESPACE_URL,REPO+'|preflight|'+wid+'|'+now.date().isoformat())) if scheduled else str(uuid.uuid4())
    req=urllib.request.Request('https://api.line.me/v2/bot/message/push',data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','X-Line-Retry-Key':key},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=30) as r: print('LINE HTTP',r.status)
    except urllib.error.HTTPError as e:
        if e.code!=409 or not e.headers.get('x-line-accepted-request-id'): raise SystemExit('LINE HTTP '+str(e.code))
    print('Attention required:',len(issues))
if __name__=='__main__': main()
