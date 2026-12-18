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
from urllib.parse import urlencode,urlsplit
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
def headlines(group):
 query='('+' OR '.join('"'+name+'"' for name in group)+') sourcelang:english'
 url='https://api.gdeltproject.org/api/v2/doc/doc?'+urlencode(dict(query=query,mode='artlist',format='json',maxrecords=250,timespan='7d',sort='datedesc'))
 with urlopen(Request(url,headers={'User-Agent':agent}),timeout=15) as res:
  articles=json.loads(res.read(4000000))['articles']
 result={n:[] for n in group}
 for entry in articles:
  url=entry.get('url','')
  parts=urlsplit(url)
  if len(url)>1600 or parts.scheme!='https' or not any(parts.hostname in (x,'www.'+x) for x in hosts):continue
  title=' '.join(entry.get('title','').split())
  if not 12<len(title)<230:continue
  date=dt.datetime.strptime(entry['seendate'][:8],'%Y%m%d').date()
  if not 0<=(today-date).days<=7:continue
  for name,rows in result.items():
   if len(rows)>=5 or not re.search(r'\b'+re.escape(name)+r'\b',title,re.I):continue
   if any(x[1]==title or x[2]==url for x in rows):continue
   rows.append([date.isoformat(),title,url])
 return result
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
 errors=0
 for start in range(0,len(names),6):
  if start:time.sleep(6)
  try:
   batch=headlines(list(dict.fromkeys(names[start:start+6])))
   for t,n in zip(symbols,names):
    if n in batch and t in companies:
     events.setdefault(str(companies[t][1]),{}).update(news=batch[n],newsDay=today.isoformat())
   errors=0
  except Exception as exc:
   print('GDELT batch unavailable',type(exc).__name__,getattr(exc,'code',''),flush=True)
   errors+=1
   if errors>=2 or getattr(exc,'code',0) in (403,429):break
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
