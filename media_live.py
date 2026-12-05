import time, urllib.error
import datetime as dt, json, os, re, urllib.request, urllib.parse as up, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
FEEDS={'導讀':'520fefe3-1e30-4024-bcb1-260d1594bdf7','逐節':'28cbcb5d-2a87-4bb8-8b89-a3c2ccae77f8','認識':'49f6e2a8-a4c8-463c-9c97-7d4e4a8a4188'}
def _fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'*/*'}),timeout=15) as r:
        b=r.read(16*1024*1024+1)
    if len(b)>16*1024*1024: raise ValueError('response too large')
    return b
def fetch(url):
    for attempt in range(3):
        try: return _fetch(url)
        except urllib.error.HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504) or attempt==2: raise
        except (OSError, TimeoutError):
            if attempt==2: raise
        time.sleep(2**(attempt+1))

def vid(u):
    p=up.urlsplit(u or ''); v=''
    if p.hostname=='youtu.be': v=p.path.strip('/')
    elif p.hostname in ('youtube.com','www.youtube.com','m.youtube.com'):
        v=up.parse_qs(p.query).get('v',[''])[0] if p.path=='/watch' else (p.path.split('/')[-1] if p.path.startswith(('/shorts/','/embed/','/live/')) else '')
    return v if p.scheme=='https' and re.fullmatch(r'[A-Za-z0-9_-]{11}',v) else ''
def episode(u):
    p=up.urlsplit(u or '')
    m=re.fullmatch(r'/p/([a-f0-9-]{36})/episodes/([a-f0-9-]{36})/?',p.path)
    return m.groups() if p.scheme=='https' and p.hostname=='player.soundon.fm' and m else None
def rss(kind):
    root=ET.fromstring(fetch('https://feeds.soundon.fm/podcasts/'+FEEDS[kind]+'.xml'))
    ch=root.find('channel')
    if ch is None: raise ValueError('not RSS')
    return [(episode(i.findtext('link')),i.findtext('title') or '',i.findtext('pubDate') or '') for i in ch.findall('item')]
def resources(w,data):
    r=w.get('resources',{}); m=w.get('scheduled_guide',{}); candidate=m.get('video_id',''); yield '導讀影片',r.get('導讀影片') or ('https://www.youtube.com/watch?v='+candidate if re.fullmatch(r'[A-Za-z0-9_-]{11}',candidate) else None),'yt'; yield '導讀 Podcast',r.get('導讀 Podcast'),'導讀'
    keys=[k for k in r if k.startswith('逐節註解 Podcast')]
    for k in keys or ['逐節註解 Podcast']: yield k,r.get(k),'逐節'
    for b in w.get('books',[]):
        x=data.get('books',{}).get(b,{})
        yield b+'｜認識經書影片',x.get('認識經書影片'),'yt'; yield b+'｜認識經書 Podcast',x.get('認識經書 Podcast'),'認識'
def enrich(report,data,root,now,fetch_rss=rss,fetch_bytes=fetch):
    ws={w['id']:w for w in data['weeks']}; ids=sorted({vid(u) for w in report['weeks'] for _,u,k in resources(ws[w['week']],data) if k=='yt' and vid(u)})
    key=os.getenv('YOUTUBE_API_KEY','').strip(); videos={}; failed=set()
    if key:
        for i in range(0,len(ids),50):
            batch=ids[i:i+50]
            try:
                obj=json.loads(fetch_bytes('https://www.googleapis.com/youtube/v3/videos?'+up.urlencode({'part':'status','id':','.join(batch),'key':key})))
                if not isinstance(obj.get('items'),list): raise ValueError('invalid API')
                videos.update({v['id']:v['status'] for v in obj['items']})
            except Exception: failed.update(batch)
    feeds={}; errors=set()
    for k in FEEDS:
        try: feeds[k]=fetch_rss(k)
        except Exception: errors.add(k)
    for w in report['weeks']:
        wid=w['week']; snap={}
        try:
            s=json.loads((root/'release-status'/f'{wid}.json').read_text(encoding='utf-8-sig'))
            if s.get('week')==wid: snap=s
        except (OSError,ValueError): pass
        for name,u,k in resources(ws[wid],data):
            status='待驗證'; detail=''; local=next((r for r in snap.get('rows',[]) if r.get('item')==name),{})
            scheduled=k=='yt' and '已排程' in local.get('action','') and local.get('status')=='本機備妥'
            if not u: status='缺網站連結'; detail='尚未建立連結，不代表未製作'
            elif k=='yt':
                v=vid(u); info=videos.get(v,{})
                if not v: detail='無法辨識 YouTube ID'
                elif v in failed: status='檢查失敗'; detail='YouTube API 請求失敗'
                elif info.get('privacyStatus')=='public': status='已公開'; detail='API 確認公開；未實際播放'
                elif not key: detail='尚未設定 YOUTUBE_API_KEY'
                else: detail='公開 API 無法確認；可能未公開或已移除'
            elif k in errors: status='檢查失敗'; detail='RSS 讀取失敗'
            else:
                ep=episode(u); hits=[(t,p) for e,t,p in feeds[k] if ep and e==ep and ep[0]==FEEDS[k]]
                if hits:
                    try:
                        t,p=hits[0]; pub=parsedate_to_datetime(p)
                        if pub.tzinfo is None: raise ValueError()
                        if pub<=now: status='RSS 已收錄'; detail=t+'；'+p+'；未實際播放'
                        else: detail='RSS 日期尚未到達'
                    except (ValueError,TypeError,OverflowError): detail='RSS 發布日期無法確認'
                else: detail='RSS 未找到相同節目連結；不代表未排程'
            if name=='導讀影片' and status=='已公開' and not ws[wid].get('resources',{}).get(name):
                ws[wid].setdefault('resources',{})[name]=u
            if name=='導讀影片' and not ws[wid].get('resources',{}).get(name) and u:
                m=ws[wid].get('scheduled_guide',{})
                try:
                    t=dt.datetime.fromisoformat(m['publish_at']); deadline=dt.datetime.fromisoformat(w['release_date']+'T04:30:00+08:00')
                    if t.tzinfo is None: raise ValueError()
                    if status!='檢查失敗' and key and t>now and t<=deadline:
                        status='已排程（本機紀錄）'; detail='已排程，等待自動公開：'+t.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')+' 台灣時間；影片 ID 已建立；公開 API 尚未確認私人排程'
                    elif t>deadline: status='待驗證'; detail='排程晚於發布日 04:30'
                    elif t<=now: status='待驗證'; detail='已到公開時間，尚未確認公開'
                except (ValueError,KeyError,TypeError): pass
            elif scheduled and status not in ('已公開','檢查失敗') and w['release_date'] > now.date().isoformat():
                status='已排程（本機紀錄）'; detail=local.get('action','')+'；快照 '+snap.get('checked_at','')+'；'+detail
            w['rows'].append(dict(item=name+'即時驗證',status=status,detail=detail, resource_url=u or ''))
    report['media_sources']={'youtube_api_configured':bool(key),'rss':{k:('檢查失敗' if k in errors else '成功') for k in FEEDS}}
    return report
