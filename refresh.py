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
if __name__=='__main__':
 target=Path(sys.argv[1] if len(sys.argv)>1 else 'latest.json')
 result=build()
 if target.exists():
  old=json.loads(target.read_text())
  if len(result[1])<.85*len(old[1]) or result[2]['checked']<old[2]['checked']:raise ValueError('Refused regression')
 temp=target.with_suffix('.tmp')
 temp.write_text(json.dumps(result,separators=(',',':'),allow_nan=False))
 temp.replace(target)
 print('Validated',len(result[1]),target.stat().st_size)
