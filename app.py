"""雙北租屋整合 MVP — zero-dependency local website."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone, timedelta
import json, csv, re, uuid, argparse, os, io, html
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'; DATA.mkdir(exist_ok=True)
DB=DATA/'listings.json'; LOG=DATA/'updates.json'; INDEX=ROOT/'index.html'
TW=timezone(timedelta(hours=8))
def now():return datetime.now(TW).isoformat(timespec='seconds')
def load(path,default):
 try:return json.loads(path.read_text(encoding='utf-8'))
 except (OSError,ValueError):return default
def save(path,data):
 temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(path)
def parse_post(text):
 patterns={'rent':r'(?:月租|租金|房租|每月|＄|\$|NT\$?)\s*[:：]?\s*([\d,]{4,7})','area_ping':r'(\d+(?:\.\d+)?)\s*坪'}
 out={'title':text.strip().splitlines()[0][:65] if text.strip() else '未命名物件','city':'','district':'','rent':None,'area_ping':None,'room_type':'未提供','pets_allowed':None,'raw_text':text,'extraction_method':'規則擷取（非生成式 AI）'}
 for city in ('臺北市','台北市','新北市'):
  if city in text:out['city']='臺北市' if city=='台北市' else city;break
 for dist in ('中正','大同','中山','松山','大安','萬華','信義','士林','北投','內湖','南港','文山','板橋','三重','中和','永和','新莊','新店','土城','蘆洲','汐止','淡水','林口','五股','泰山','樹林','鶯歌','三峽','瑞芳','八里','深坑'):
  if dist+'區' in text:out['district']=dist+'區';break
 for k,p in patterns.items():
  m=re.search(p,text,re.I)
  if m:out[k]=float(m.group(1).replace(',','')) if k=='area_ping' else int(m.group(1).replace(',',''))
 for kind in ('整層住家','獨立套房','分租套房','套房','雅房'):
  if kind in text:out['room_type']=kind;break
 if re.search(r'可養(?:貓|狗|寵物)|可寵|寵物友善',text):out['pets_allowed']=True
 if re.search(r'禁(?:養)?寵|不可養寵|謝絕寵物',text):out['pets_allowed']=False
 return out
def normalize(row):
 v={k:row.get(k) for k in ('title','city','district','rent','area_ping','room_type','pets_allowed','source_name','source_url','raw_text','status')}
 v['city']={'台北市':'臺北市'}.get(str(v.get('city') or '').strip(),str(v.get('city') or '').strip())
 if v['city'] not in ['臺北市','新北市']:raise ValueError('只接受台北市或新北市物件')
 if not str(v.get('district') or '').strip(): raise ValueError('行政區必填')
 if not str(v.get('title') or '').strip():raise ValueError('標題必填')
 v['district']=str(v['district']).strip()
 try:v['rent']=int(str(v['rent']).replace(',',''))
 except:raise ValueError('租金必須是數字')
 if not 0<v['rent']<1000000:raise ValueError('租金超出合理範圍')
 try:v['area_ping']=float(v['area_ping']) if v['area_ping'] not in ('',None) else None
 except:raise ValueError('坪數必須是數字')
 raw=v.get('pets_allowed')
 v['pets_allowed']=True if str(raw).lower() in ('true','1','yes','可','是') else False if str(raw).lower() in ('false','0','no','不可','否') else None
 v['source_url']=str(v.get('source_url') or '').strip()
 if v['source_url'] and not v['source_url'].startswith(('https://','http://')):raise ValueError('來源連結必須是 HTTP(S) 網址')
 v['source_name']=str(v.get('source_name') or '手動匯入').strip()
 v['room_type']=str(v.get('room_type') or '未提供').strip()
 v['status']=str(v.get('status') or '待確認').strip()
 v['is_demo']=False
 return v
def import_rows(rows,method='CSV匯入'):
 old=load(DB,[]);keys={(i.get('source_url') or (i['source_name']+'|'+i['title']+'|'+i['district'])):n for n,i in enumerate(old)}
 added=updated=errors=0; messages=[]
 for n,row in enumerate(rows,1):
  try:
   item=normalize(row);key=item['source_url'] or item['source_name']+'|'+item['title']+'|'+item['district'];item['last_seen_at']=now()
   if key in keys:
    idx=keys[key];item['id']=old[idx]['id'];item['created_at']=old[idx].get('created_at',now());old[idx]=item;updated+=1
   else:
    item['id']=str(uuid.uuid4());item['created_at']=now();keys[key]=len(old);old.append(item);added+=1
  except (ValueError,KeyError) as e:
   errors+=1;messages.append('第 '+str(n)+' 筆：'+str(e))
 save(DB,old);logs=load(LOG,[]);logs.insert(0,{'time':now(),'method':method,'added':added,'updated':updated,'errors':errors,'messages':messages[:10]});save(LOG,logs[:100]);return {'added':added,'updated':updated,'errors':errors,'messages':messages[:10]}
# Natural-language rental matching: rule-based MVP, no external AI API.
TAIPEI_DIST = ['中正','大同','中山','松山','大安','萬華','信義','士林','北投','內湖','南港','文山']
NEW_TAIPEI_DIST = ['板橋','三重','中和','永和','新莊','新店','土城','蘆洲','汐止','淡水','林口','五股','泰山','樹林','鶯歌','三峽','瑞芳','八里','深坑','石碇','坪林','平溪','雙溪','貢寮','金山','萬里','三芝','石門','烏來']
def smart_match(text):
 text=str(text or '').strip()[:2000]
 if not text: raise ValueError('請先輸入租屋需求')
 s=text.replace(',','').replace('，','').replace('臺','台')
 places=[]
 for district in TAIPEI_DIST+NEW_TAIPEI_DIST:
  if district+'區' in s or (district in s and len(district)>=2):
   city='臺北市' if district in TAIPEI_DIST and district not in NEW_TAIPEI_DIST else '新北市'
   # Names such as 中山 occur only in Taipei; if overlapping rely on explicit city.
   if district in TAIPEI_DIST and district in NEW_TAIPEI_DIST and '台北' in s:city='臺北市'
   place=(city,district+'區')
   if place not in places:places.append(place)
 cities=[]
 if '台北市' in s or '台北' in s: cities.append('臺北市')
 if '新北市' in s or '新北' in s: cities.append('新北市')
 nums=re.search(r'(?:租金|房租|月租|預算|每月|一個月|不要超過|不超過|以內|以下|上限|低於|最多)[^\d]{0,14}(\d+(?:\.\d+)?)\s*(萬|千|k|K|元)?',s)
 if not nums: nums=re.search(r'(\d+(?:\.\d+)?)\s*(萬|千|k|K|元)\s*(?:以內|以下|內|以下的|左右)',s)
 budget=None
 if nums:
  n=float(nums.group(1));unit=nums.group(2) or ''
  budget=int(n*(10000 if unit=='萬' else 1000 if unit in ('千','k','K') else 1))
  if budget<1000 and not unit:budget=None
 pets=bool(re.search(r'可養(?:貓|狗|寵物)|能養(?:貓|狗|寵物)|可以養(?:貓|狗|寵物)|寵物友善|帶貓|帶狗',text))
 kinds=[k for k in ['獨立套房','分租套房','整層住家','雅房'] if k in text]
 if '套房' in text and not kinds:kinds=['獨立套房','分租套房','套房']
 metro=bool(re.search(r'捷運|MRT|車站附近|近車站',text,re.I))
 data=load(DB,[])
 # Hard filters for explicitly requested location, rent, type. Pets unknown shown separately.
 results=[]
 for item in data:
  city=item.get('city','');district=item.get('district','');rent=item.get('rent')
  if places and (city,district) not in places: continue
  if not places and cities and city not in cities:continue
  if budget is not None and (not isinstance(rent,(int,float)) or rent>budget):continue
  kind=item.get('room_type') or ''
  if kinds and not any(k in kind or kind in k for k in kinds):continue
  if pets and item.get('pets_allowed') is False:continue
  reasons=[];warnings=[]
  if places:reasons.append('符合指定行政區')
  elif cities:reasons.append('符合指定縣市')
  if budget is not None:reasons.append('租金在預算內')
  if kinds:reasons.append('房型符合')
  if pets:
   if item.get('pets_allowed') is True:reasons.append('資料標示可養寵物（需向房東確認是否可養貓／狗）')
   else:warnings.append('寵物規定未提供，需向房東確認')
  if metro:warnings.append('尚無捷運距離資料，無法確認是否鄰近捷運')
  if item.get('is_demo'):warnings.append('虛構示範物件，不可實際承租')
  else:warnings.append('歷史刊登，尚未確認是否仍可租')
  results.append({'listing':item,'reasons':reasons,'warnings':warnings,'score':(10 if pets and item.get('pets_allowed') is True else 0)+(0 if item.get('is_demo') else 5)})
 results.sort(key=lambda x:(-x['score'],x['listing'].get('rent') or 999999))
 return {'method':'關鍵字規則解析＋本機資料庫比對（未串接生成式 AI）','criteria':{'locations':[c+d for c,d in places],'cities':cities,'max_rent':budget,'room_types':kinds,'pets_required':pets,'near_metro_preferred':metro},'total':len(results),'results':results[:60], 'note':'只查詢本機已匯入資料；對缺失的寵物、交通資訊不會自行推測。'}

class Handler(BaseHTTPRequestHandler):
 def out(self,obj,status=200):
  b=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_GET(self):
  p=urlparse(self.path)
  if p.path=='/':
   b=INDEX.read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
  elif p.path=='/api/listings':self.out(load(DB,[]))
  elif p.path=='/api/logs':self.out(load(LOG,[]))
  elif p.path=='/api/health':self.out({'ok':True,'time':now()})
  else:self.out({'error':'not found'},404)
 def do_POST(self):
  if self.path not in ('/api/extract','/api/import','/api/smart-search'):return self.out({'error':'not found'},404)
  if self.path=='/api/import' and os.getenv('PUBLIC_DEMO','0')=='1':return self.out({'error':'公開展示版禁止資料匯入'},403)
  try:
   size=int(self.headers.get('Content-Length',0))
   if size>1500000:raise ValueError('資料超過大小限制')
   b=self.rfile.read(size)
   if self.path=='/api/smart-search':
    payload=json.loads(b);self.out(smart_match(payload.get('text','')))
   elif self.path=='/api/extract':
    payload=json.loads(b);self.out(parse_post(str(payload.get('text',''))[:10000]))
   else:
    payload=json.loads(b);rows=payload.get('rows',[])
    if not isinstance(rows,list) or len(rows)>1000:raise ValueError('單次最多匯入 1000 筆')
    self.out(import_rows(rows))
  except Exception as e:self.out({'error':str(e)},400)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=int(os.getenv('PORT','8501')));args=parser.parse_args();host='0.0.0.0' if os.getenv('PUBLIC_DEMO','0')=='1' or os.getenv('PORT') else '127.0.0.1';print(f'RentLens server listening on {host}:{args.port}',flush=True);ThreadingHTTPServer((host,args.port),Handler).serve_forever()
