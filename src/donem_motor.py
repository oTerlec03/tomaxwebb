from pathlib import Path
from datetime import datetime
import json,math,threading,time,uuid
from . import donem_motor_ty as ty, donem_motor_veri as veri

def stamp():
    return time.strftime('%d.%m.%Y %H:%M')

def read(path,default):
    if not path.exists():return default
    return json.loads(path.read_text(encoding="utf-8-sig"))

def write(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,default=str),encoding="utf8")
    tmp.replace(path)

def signals(k,force=False):
    file=Path(k.ROOT)/"data/donem_motor_trafik.json"
    cache=read(file,{})
    note=''
    if not cache or force or time.time()-cache.get('time',0)>10800:
        try:
            raw=veri.traffic_read(k)
            cards={}
            for x in raw["items"]:
                cid=x["url"].split("-p-")[-1].split("?")[0]
                a=[int(x["values"][i].replace(".","")) for i in (0,3,4,5)]
                cards[cid]=dict(content=int(cid),title=x['name'],traffic=a)
            if not cards or len(cards)!=raw["count"]:raise ValueError("Eksik trafik")
            cache=dict(time=time.time(),checked=stamp(),period=raw['period'],cards=cards)
            write(file,cache)
        except Exception as exc:
            note='Son trafik taraması eksik ('+type(exc).__name__+'). '
    if time.time()-cache.get('time',0)>86400:cache={}
    return cache,note

def sales(k):
    cache,note=signals(k)
    cards=cache.get("cards",{})
    additions=[x['content'] for x in cards.values() if x['traffic'][2]>=2 and x['traffic'][3]==0]
    report=veri.collect(k,EXTRAS=additions)
    for row in report["rows"]:
        row["traffic"]=cards.get(str(row.get("content")),{}).get('traffic')
    report['traffic']=dict(checked=cache.get('checked'),period=cache.get('period'),total=len(cards),
        sums=[sum(x['traffic'][j] for x in cards.values()) for j in range(4)],
        visibility=[x for x in cards.values() if x["traffic"][0]>=100 and x["traffic"][1]*10<=x["traffic"][0]])
    return report,note

def allowed(item,threshold):
    if item.get('canApply') is not True:return False
    if item.get("kind")=="control":
        return (item.get('pz'), item.get('_op'),item.get('_adapter')) in (('TY','reduce','metrik'),('PZ','pz_open','np'))
    def ok(v):
        return type(v) in (int,float) and math.isfinite(v) and v>=threshold
    if not ok(item.get('profit')):return False
    return 'products' not in item or bool(item['products']) and all(ok(p.get('profit')) for p in item['products'])

def adapter(label):
    from importlib import import_module
    return import_module('.donem_motor_'+label,__package__)

class Motor:
    def __init__(self,k):
        self.k=k
        self.path=Path(k.ROOT)/'data/donem_motor_v1.json'
        self.lock=threading.RLock()
        self.busy=False
        self.state=read(self.path,dict(ok=True,items=[],sources=[],history=[],revision='',stamp='',error='',locks={}))
        self.state.setdefault('locks',{})
        self.state.setdefault('history',[])
        self.state.setdefault('items',[])
        self.state.setdefault('sources',[])
        self.state.setdefault('ok',True)
        self.phase=''
        self._protect()

    def _protect(self):
        for x in self.state['items']:
            if x['id'] in self.state['locks']:
                x.update(canApply=False,status=self.state['locks'][x['id']],reason='Bu kayıt için işlem geçmişine bakın. Yeniden gönderim kilitli.')

    def view(self):
        with self.lock:
            d={k:v for k,v in self.state.items() if k not in ('locks','items') and not k.startswith('_')}
            d['items']=[{key:v for key,v in x.items() if not key.startswith('_')} for x in self.state['items']]
            d['busy']=self.busy
            if self.phase:d['summary']=self.phase
            return d

    def _save(self):
        write(self.path,self.state)

    def _background(self,fn):
        self.busy=True
        def run():
            try:fn()
            except Exception as exc:
                with self.lock:
                    self.state['error']='İşlem tamamlanamadı. Tekrar göndermeden önce paneli kontrol et. '+type(exc).__name__
                self.k._sessiz(exc)
            finally:
                with self.lock:
                    self.busy=False
                    self.phase=''
                    self._save()
        threading.Thread(target=run,name="donem-oneri",daemon=True).start()

    def start(self,manual=True):
        with self.lock:
            if not self.busy:
                self.phase='Kampanyalar, siparişler ve stoklar kontrol ediliyor. Önceki sonuçlar aşağıda.'
                self._background(lambda:self.scan(manual))
            return 200,self.view()

    def scan(self,manual):
        k=self.k
        state=dict(items=[],sources=[],stamp=stamp(),error='',ok=True,report=None,revision=uuid.uuid4().hex)
        seen=set()
        def record(pz,msg):
            state["sources"].append(dict(pz=pz,detail=msg))
        def block(label,fn,provider):
            try:
                items,msg=fn()
                for raw in items:
                    i=dict(raw)
                    if not i.get('id') or i['id'] in seen:continue
                    seen.add(i['id'])
                    i['_adapter']=provider
                    i.setdefault('view','masa')
                    if i.get('canApply') and not allowed(i,threshold):
                        i.update(canApply=False,reason='Kâr veya ürün kontrolü tamamlanamadı.')
                    json.dumps(i,allow_nan=False)
                    state['items'].append(i)
                record(label,msg)
            except Exception as e:
                record(label,'Veri eksik · '+type(e).__name__+'. Bu kaynaktan işlem yapılmadı.')
                k._sessiz(e)
        threshold=max(100.0,float(k.donem_ayar()['min_kar_tl']))
        if manual:
            try:k._donem_takip_turu(zaman_asimi=1)
            except Exception as exc:record('Kokpit','Gelecek dönem kontrolü eksik · '+type(exc).__name__)
        self.phase='Trendyol satışları, yurt içi kampanyalar ve fiyat geçmişi okunuyor.'
        try:
            d,warning=sales(k)
            state['report']=d
            block("TY",lambda:(ty.proposals(d),f"{len(d['registered'])} kayıtlı, {len(d['access'])} açık kampanya. Eksik tarama {len(d['gaps'])}."),'ty')
            record("TY",warning+f"Görüntülenme · {d['traffic']['total']} ürün · {d['traffic']['checked'] or 'okunamadı'}")
        except Exception as e:
            record('TY','Panel verisi eksik · '+type(e).__name__+'. Trendyol katılımı kilitli.')
            k._sessiz(e)
            d={'rows':[],'traffic':{},'limits':{'min_kar_tl':threshold,'min_kar_yuzde':0}}
        block('TY',lambda:adapter('firsat').scan(k,d),'firsat')
        self.phase='Katalog, stok, görünürlük ve satışa dönüş kontrolleri yapılıyor.'
        metrics=adapter('metrik')
        for pz,fn in metrics.sources(k,d):
            block(pz,fn,'metrik')
        for name,pz in [('np','N11 / PZ'),('idf','IDF'),('hb','HB')]:
            self.phase=pz+' teklifleri ve ürün uygunluğu kontrol ediliyor.'
            block(pz,lambda:adapter(name).scan(k),name)
        rows=[x for x in d['rows'] if not x.get('extra')]
        state['stamp']=stamp()
        state['_time']=time.time()
        state['items'].sort(key=lambda x:(not x.get('canApply'), x.get('pz',''),x.get('action','')))
        state['summary']=f"Son 30 gün · Trendyol {len(rows)} stoklu ürün · {sum(r.get('qty',0) for r in rows)} paket · {sum(bool(r.get('outside')) for r in rows)} genel indirim dışında. Kâr alt sınırı {threshold:g} TL. Tarama hiçbir teklifi kendiliğinden göndermez."
        if state['report'] is None:state['summary']='Trendyol satışı okunamadı. Diğer kanalların sonuçları aşağıda.'
        with self.lock:
            state['history']=self.state['history']
            state['locks']=self.state['locks']
            self.state=state
            self._protect()
            self._save()

    def submit(self,body):
        def reject(msg):return 409,dict(ok=False,status='err',error=msg,hata=msg)
        with self.lock:
            if self.busy:return reject('İşlem sürüyor.')
            if not isinstance(body,dict) or not body.get('revision') or body['revision']!=self.state.get('revision') or self.state.get('error'):
                return reject('Rapor yenilenmiş veya eksik. Yeniden kontrol edin.')
            if not 0<=time.time()-self.state.get('_time',0)<5400:return reject('Raporun süresi doldu. Yeniden tarayın.')
            id_=body.get('id')
            i=next((i for i in self.state['items'] if i['id']==id_),None)
            if not i or id_ in self.state['locks'] or not allowed(i,max(100,float(self.k.donem_ayar()['min_kar_tl']))):
                return reject('İşlem geçersiz, kâr yetersiz veya daha önce gönderilmiş.')
            if i['_adapter'] not in ('hb','ty','np','idf','metrik'):return reject('İnceleme kaydı.')
            row=i.copy()
            if i.get('budgetRequired'):
                budget=body.get('budget')
                if i['_adapter']!='hb' or type(budget)!=int or not 1<=budget<=1000000:return reject('HB bütçesi için geçerli tam tutar gerekli.')
                row['_approvedBudget']=budget
            self.state['locks'][id_]='Kontrol gerekli'
            rec=dict(id=id_,stamp=stamp(),pz=i['pz'],code=i.get('code',''),action=i['action'],status='Kontrol gerekli',
                     detail='İşlem başlatıldı. Panel sonucu bekleniyor.',price=i.get('price'),profit=i.get('profit'))
            self.state['history']=[rec]+self.state['history'][:499]
            self._protect()
            self._save()
            self.phase='Seçilen işlem fiyat, stok ve kampanya koşullarıyla tekrar doğrulanıyor.'
            self._background(lambda:self.apply(row,rec))
            return 200,self.view()

    def apply(self,row,rec):
        try:
            result,msg=adapter(row['_adapter']).apply(self.k,row)
        except Exception as exc:
            self.k._sessiz(exc)
            result,msg='Kontrol gerekli','Sonuç bilinmiyor. Tekrar gönderilmedi · '+type(exc).__name__
        with self.lock:
            if result=='Engellendi':
                self.state['locks'].pop(row['id'],None)
            else:self.state['locks'][row['id']]=result
            rec.update(stamp=stamp(),status=result,detail=msg)
            self.state['revision']=uuid.uuid4().hex
            for i in self.state['items']:
                if i['id']==row['id']:
                    i.update(status=result,reason=msg,canApply=False)
                elif i.get('canApply') and i['pz']==row['pz'] and (i.get('code')==row.get('code') or row['pz']=='HB'):
                    i.update(status='Yeniden tara',canApply=False,reason='Önceki işlem koşulları değiştirmiş olabilir.')
            self._save()
