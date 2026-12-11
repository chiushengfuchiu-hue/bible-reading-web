import datetime as dt
import json, os, urllib.request, urllib.parse, urllib.error, uuid
from check import TZ

def main():
    now = dt.datetime.now(TZ)
    if now.weekday() != 4 or now.hour*60+now.minute < 450:
        print('Outside Friday notification window'); return
    repo = os.environ['GITHUB_REPOSITORY']
    if repo != 'chiushengfuchiu-hue/bible-reading-web' or os.environ['GITHUB_REF'] != 'refs/heads/main':
        raise SystemExit('Production main only')
    day = now.date().isoformat()
    name = 'line-release-'+day
    url = 'https://api.github.com/repos/'+repo+'/actions/artifacts?'+urllib.parse.urlencode({'name':name,'per_page':100})
    req = urllib.request.Request(url, headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            artifacts=json.load(r)['artifacts']
        if any(a['name']==name and not a['expired'] for a in artifacts):
            print('Successful publication recorded; no alert'); return
        reason='尚未找到本週完整發布成功紀錄。'
    except Exception:
        reason='無法確認本週發布紀錄。'
    msg='【四年精讀聖經運動｜發布提醒】\\n'+day+' '+now.strftime('%H:%M')+'\\n'+reason+'\\n若私人群組已收到完整三則訊息，請忽略。否則請開啟下方連結，點選 Run workflow 手動補發。\\nhttps://github.com/'+repo+'/actions/workflows/line-weekly-preview.yml'
    payload={'to':os.environ['LINE_GROUP_ID'].strip(),'messages':[{'type':'text','text':msg}]}
    key=str(uuid.uuid5(uuid.NAMESPACE_URL,repo+'|alert|'+day))
    req=urllib.request.Request('https://api.line.me/v2/bot/message/push',data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Authorization':'Bearer '+os.environ['LINE_CHANNEL_ACCESS_TOKEN'].strip(),'Content-Type':'application/json','X-Line-Retry-Key':key},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=30) as r: print('Alert HTTP',r.status)
    except urllib.error.HTTPError as e:
        if e.code==409 and e.headers.get('x-line-accepted-request-id'): print('Alert already accepted')
        else: raise

if __name__=='__main__': main()
