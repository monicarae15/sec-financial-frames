"""Build a public SEC snapshot. No private app inputs."""
import datetime as dt, json, math, os, re, sys, time
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
today=dt.datetime.now(dt.timezone.utc).date()
agent=os.environ.get('SEC_AGENT','Wheelhouse Financial Research https://wheelhouse-c6196.web.app')
def get(url,optional=False):
 for attempt in range(3):
  time.sleep(.5+2*attempt)
  try:
   with urlopen(Request(url,headers={'User-Agent':agent,'Accept':'application/json'}),timeout=45) as response:
    return json.load(response)
  except HTTPError as err:
   if optional and err.code==404:return {'data':[]}
   if err.code in (403,429) or attempt==2:raise
  except Exception:
   if attempt==2:raise

tags={'r':['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax'],'n':['NetIncomeLoss','ProfitLoss'],'o':['OperatingIncomeLoss'],'a':['Assets'],'l':['Liabilities'],'d':['LongTermDebtNoncurrent'],'f':['NetCashProvidedByUsedInOperatingActivities']}
def frame(key,period,optional):
 out={}
 for tag in tags[key]:
  path=period+('I' if key in 'ald' else '')
  rows=get('https://data.sec.gov/api/xbrl/frames/us-gaap/'+tag+'/USD/'+path+'.json',optional)['data']
  for r in rows:
   if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',r.get('accn','')) or not isinstance(r.get('val'),(int,float)) or not math.isfinite(r['val']):continue
   end=dt.date.fromisoformat(r['end'])
   if end>today:continue
   if key not in 'ald':
    days=(end-dt.date.fromisoformat(r['start'])).days
    if not (335<=days<=395 if key=='f' else 75<=days<=105):continue
   out.setdefault(str(int(r['cik'])),[r['val'],r['end'],r['accn'],tag])
 return out

def pairs(current,prior,key,output):
 for cik,v in current.items():
  record=output.setdefault(cik,{})
  record[key+'6']=v
  old=prior.get(cik)
  if old and v[3]==old[3] and 350<=(dt.date.fromisoformat(v[1])-dt.date.fromisoformat(old[1])).days<=380:record[key+'5']=old

def build():
 tickers=get('https://www.sec.gov/files/company_tickers.json')
 companies={r['ticker']:[r['title'],int(r['cik_str'])] for r in tickers.values() if re.fullmatch('[A-Z0-9.-]{1,20}',r['ticker'])}
 if len(companies)<5000:raise ValueError('Incomplete directory')
 latest=today.year*4+(today.month-1)//3-1
 output={}
 for annual in [False,True]:
  for offset in [1,0]:
   year,q=divmod(latest-offset,4)
   if annual:year=today.year-1-offset
   suffix='' if annual else 'Q'+str(q+1)
   period='CY'+str(year)+suffix
   bucket={}
   for k in ('f' if annual else 'rnoald'):
    now=frame(k,period,True)
    if not now:continue
    past=frame(k,'CY'+str(year-1)+suffix,True)
    pairs(now,past,k,bucket)
   print(period,len(bucket),flush=True)
   for cik,m in bucket.items():
    if annual:output.setdefault(cik,{}).update(m)
    elif 'n6' in m or 'r6' in m or 'o6' in m:
     prev=output.get(cik,{})
     if not prev or any(k in m for k in ('n6','r6')):output[cik]=m
 for k in ('n6','n5','r6','a6','d6','f6'):
  if sum(k in m for m in output.values())<500:raise ValueError('Insufficient coverage '+k)
 return [companies,output,{'checked':today.isoformat()}]
from urllib.parse import urlsplit
# Fixed public quote universe. No user or account data.
symbols='HOOD HIMS SOFI NVDA AMD AAPL AMZN GOOG GOOGL META MSFT NFLX TSLA PLTR QCOM AAL ACHR CIFR DAR DELL IREN SG SNEX AVGO MU INTC ORCL CRWD SHOP UBER COIN JPM BAC V MA WMT COST KO PEP LLY UNH XOM CVX DIS IBM CSCO CRM ADBE PYPL ABBV JNJ MCD ABNB PANW RDDT CAT HD BA NKE SBUX NOW TXN'.split()
names='Robinhood|Hims|SoFi|Nvidia|AMD|Apple|Amazon|Google|Google|Meta Platforms|Microsoft|Netflix|Tesla|Palantir|Qualcomm|American Airlines|Archer Aviation|Cipher Mining|Darling Ingredients|Dell Technologies|IREN|Sweetgreen|StoneX|Broadcom|Micron|Intel|Oracle|CrowdStrike|Shopify|Uber|Coinbase|JPMorgan|Bank of America|Visa Inc|Mastercard|Walmart|Costco|Coca-Cola|PepsiCo|Eli Lilly|UnitedHealth|Exxon|Chevron|Disney|IBM|Cisco|Salesforce|Adobe|PayPal|AbbVie|Johnson & Johnson|McDonald|Airbnb|Palo Alto Networks|Reddit|Caterpillar Inc|Home Depot|Boeing|Nike|Starbucks|ServiceNow|Texas Instruments'.split('|')
assert len(names)==len(symbols)
hosts='reuters.com apnews.com cnbc.com bloomberg.com ft.com wsj.com finance.yahoo.com marketwatch.com barrons.com investors.com techcrunch.com theverge.com abcnews.go.com cnn.com forbes.com seekingalpha.com morningstar.com businesswire.com prnewswire.com globenewswire.com'.split()
def fetch_events(cik):
 recent=get(f'https://data.sec.gov/submissions/CIK{cik:010d}.json')['filings']['recent']
 out=[]
 for form,date,acc,items in zip(*(recent[x] for x in ['form','filingDate','accessionNumber','items'])):
  if form.split('/')[0] not in ['8-K','6-K','10-Q','10-K','20-F','40-F']:continue
  if not 0<=(today-dt.date.fromisoformat(date)).days<=45:continue
  if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',acc):continue
  out.append([date,form,acc,re.findall(r'\d\.\d\d',items or '')])
 return out[:8]
import io,zipfile,html
def sample_news(events,companies):
 root='https://data.gdeltproject.org/gdeltv2/'
 with urlopen(root+'lastupdate.txt',timeout=10) as response:
  stamp=re.search(rb'/(\d{14})\.gkg\.csv\.zip',response.read(4096))[1].decode()
 start=dt.datetime.strptime(stamp,'%Y%m%d%H%M%S')
 if not 0<=(today-start.date()).days<=1:raise ValueError('Outdated GDELT index')
 patterns={n:re.compile(r'\b'+re.escape(n)+r'\b',re.I) for n in names}
 samples={n:[] for n in patterns}
 count=0
 for offset in range(0,24,2):
  batch=start-dt.timedelta(hours=offset)
  date=batch.date().isoformat()
  try:
   with urlopen(root+batch.strftime('%Y%m%d%H%M%S')+'.gkg.csv.zip',timeout=15) as response:
    z=zipfile.ZipFile(io.BytesIO(response.read(20000000)))
   if len(z.infolist())!=1 or z.infolist()[0].file_size>100000000:continue
   with z.open(z.infolist()[0]) as rows:
    for row in rows:
     fields=row.decode('utf8','replace').split('\t')
     if len(fields)<27 or fields[3].removeprefix('www.') not in hosts:continue
     url=fields[4]
     if len(url)>1600 or not url.startswith('https://') or urlsplit(url).hostname not in (fields[3],'www.'+fields[3]):continue
     match=re.search(r'<PAGE_TITLE>(.*?)</PAGE_TITLE>',fields[26])
     if not match:continue
     title=' '.join(html.unescape(match[1]).split())
     if not 12<len(title)<230:continue
     for n,rx in patterns.items():
      if len(samples[n])<5 and rx.search(title):samples[n].append([date,title,url])
   count+=1
  except HTTPError as err:
   if err.code in (403,429):break
  except (OSError,zipfile.BadZipFile,ValueError):pass
  time.sleep(.75)
 if not count:return
 for symbol,n in zip(symbols,names):
  if symbol not in companies:continue
  entry=events.setdefault(str(companies[symbol][1]),{})
  saved=[]
  for story in samples[n]+entry.get('news',[]):
   if len(saved)>=5:break
   if (today-dt.date.fromisoformat(story[0])).days>7 or any(s[1]==story[1] or s[2]==story[2] for s in saved):continue
   saved.append(story)
  entry.update(news=saved,newsDay=start.date().isoformat(),samples=count)
 print('GDELT Project archive samples',count,flush=True)
def supplement(result,old):
 companies,_,meta=result
 prior=old[2].get('events',{}) if old else {}
 events=meta['events']={}
 failures=0
 for cik in sorted({companies[t][1] for t in symbols if t in companies}):
  key=str(cik)
  entry=events[key]=dict(prior.get(key,{}))
  if failures>=4:continue
  try:
   entry.update(rows=fetch_events(cik),checked=today.isoformat())
   failures=0
  except HTTPError as exc:
   if exc.code in (403,429):break
   failures+=1
  except Exception:failures+=1
 print('SEC companies checked',sum(e.get('checked')==today.isoformat() for e in events.values()),flush=True)
 try:sample_news(events,companies)
 except Exception as exc:print('Archive unavailable',type(exc).__name__,flush=True)
 print('GDELT Project • matched articles',sum(len(e.get('news',[])) for e in events.values()),flush=True)
if __name__=='__main__':
 target=Path(sys.argv[1] if len(sys.argv)>1 else 'latest.json')
 result=build()
 if target.exists():
  old=json.loads(target.read_text())
  if len(result[1])<.85*len(old[1]) or result[2]['checked']<old[2]['checked']:raise ValueError('Refused regression')
 supplement(result,old if target.exists() else None)
 temp=target.with_suffix('.tmp')
 temp.write_text(json.dumps(result,separators=(',',':'),allow_nan=False))
 temp.replace(target)
 print('Validated',len(result[1]),target.stat().st_size)
