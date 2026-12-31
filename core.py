"""PrintDesk local project and dataset operations."""
from registry import Registry, uid
import csv, hashlib, io, json, os, re, uuid
from datetime import datetime
from pathlib import Path
import cv2 as cv
import numpy as np
import pypdfium2 as pdf
from PIL import Image, ImageDraw

LABELS = [s+str(i) for s in 'RL' for i in range(1,6)] + ['PL','PR','GL','GR']
NAMES = [s+f for s in ['右','左'] for f in ['拇指','食指','中指','无名指','小指']] + ['左拇平按','右拇平按','左手合印','右手合印']
LAYOUTS = json.loads(Path(__file__).with_name('layouts.json').read_text())
def digest(path):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def page_image(path, number):
    doc=pdf.PdfDocument(path)
    try:
        page=doc[number-1]
        w,h=page.get_size()
        images=list(page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]))
        if len(images)==1 and not page.get_rotation():
            obj=images[0]
            m=obj.get_matrix()
            if obj.get_filters()==['DCTDecode'] and max(abs(a-b) for a,b in zip((m.a,m.b,m.c,m.d,m.e,m.f),(w,0,0,h,0,0)))<0.1:
                with Image.open(io.BytesIO(bytes(obj.get_data()))) as raw:
                    dpi=round(raw.width*72/w)
                    if abs(raw.height*72/h-dpi)<2 and raw.mode in ('RGB','L'):
                        return raw.convert('RGB'),dpi,'JPEG'
        # A rasterization setting, not a claim about optical resolution.
        dpi=min(600,int(72*(46000000/(w*h))**.5))
        if dpi<36: raise ValueError('页面过大')
        return page.render(scale=dpi/72).to_pil().convert('RGB'),dpi,'render'
    finally:
        doc.close()

def template(index,size):
    w,h=size
    return [dict(label=k,rect=[min(size[j%2],round(v*w/1000)) for j,v in enumerate(r)],quality='待评估') for k,r in zip(LABELS,LAYOUTS[index])]

def align(a,b,boxes):
    def features(im):
        small=im.convert('L').resize((1400,round(1400*im.height/im.width)))
        return cv.SIFT_create(nfeatures=12000).detectAndCompute(np.asarray(small),None)
    k,d=features(a)
    l,e=features(b)
    fail='未能可靠配准，请改用模板或手工画框'
    if min(len(k),len(l))<61: raise ValueError(fail)
    pairs=[m for m,n in cv.BFMatcher().knnMatch(d,e,k=2) if m.distance<.8*n.distance]
    if len(pairs)<61: raise ValueError(fail)
    src=np.float32([k[m.queryIdx].pt for m in pairs])
    dst=np.float32([l[m.trainIdx].pt for m in pairs])
    M,mask=cv.estimateAffine2D(src,dst,ransacReprojThreshold=3)
    if M is None or mask.sum()<61 or not .87<np.linalg.det(M[:,:2])<1.15 or abs(M[0,1])>.2 or M[0,0]<.8:
        raise ValueError(fail)
    result=[]
    for box in boxes:
        r=box['rect']
        pts=np.array([[x*1400/a.width,y*1400/a.width,1] for x in r[::2] for y in r[1::2]])@M.T*b.width/1400
        rect=[*np.maximum(0,np.floor(pts.min(0))).astype(int),*np.minimum(b.size,np.ceil(pts.max(0))).astype(int)]
        result.append(dict(label=box['label'],rect=list(map(int,rect)),quality='待评估'))
    check_boxes(result,b.size)
    return result,int(mask.sum())

def check_boxes(boxes,size):
    if not boxes: raise ValueError('请先画框，空白或背面请跳过')
    seen=set()
    for box in boxes:
        name=box['label']
        if name in seen or not (name in LABELS or re.fullmatch('U[1-9][0-9]*',name)): raise ValueError('指位重复或无效 '+name)
        seen.add(name)
        x,y,r,b=box['rect']
        if not (0<=x<r<=size[0] and 0<=y<b<=size[1] and min(r-x,b-y)>=10): raise ValueError('框过小或越界 '+name)

class Project:
    def __init__(self,path,library=None):
        self.path=Path(path).resolve()
        self.migrated=False
        if self.path.exists():
            self.data=json.loads(self.path.read_text('utf-8'))
            if self.data.get('format')=='PrintDesk1':
                self.path=self.path.with_suffix('.v2.printdesk')
                self.migrated=True
                if self.path.exists():
                    self.data=json.loads(self.path.read_text('utf8'))
                else:
                    self.data.update(format='PrintDesk2',legacy_batch=self.data['batch'],batch=uid())
            if self.data.get('format')!='PrintDesk2': raise ValueError('请选择 PrintDesk 项目')
        else:
            self.data=dict(format='PrintDesk2',batch=uid(),files=[],pages=[],current=0)
        if 'registry' in self.data:
            self.db=Registry(self.path.parent/self.data['registry'],self.data['registry_id'])
        else:
            self.db=Registry(library or self.path.parent/'PrintDesk.sqlite3')
            try: rel=os.path.relpath(self.db.path,self.path.parent)
            except ValueError: rel=str(self.db.path)
            self.data.update(registry=rel,registry_id=self.db.id)
        self.pages=self.data['pages']
        self.verified={}
        if self.migrated:self.save()
    def save(self):
        self.db.sync(self.data['batch'],self.pages)
        temp=self.path.with_suffix('.tmp-'+uuid.uuid4().hex)
        temp.write_text(json.dumps(self.data,ensure_ascii=False,indent=1),'utf8')
        temp.replace(self.path)
    def add(self,path):
        path=Path(path).resolve()
        sha=digest(path)
        if any(f['sha']==sha for f in self.data['files']): return 0
        doc=pdf.PdfDocument(path)
        try: count=len(doc)
        finally: doc.close()
        try: rel=os.path.relpath(path,self.path.parent)
        except ValueError: rel=str(path)
        fid=len(self.data['files'])
        self.data['files'].append(dict(path=rel,sha=sha))
        codes={p['card'] for p in self.pages}
        number=len(self.pages)+1
        for j in range(1,count+1):
            while f'C{number:04}' in codes:number+=1
            code=f'C{number:04}'
            number+=1
            self.pages.append(dict(fid=fid,page=j,card=code,status='todo',boxes=[],color=False))
        self.save()
        return count
    def source(self,p):
        f=self.data['files'][p['fid']]
        path=self.path.parent/f['path']
        stat=path.stat()
        stamp=(stat.st_size,stat.st_mtime_ns)
        if self.verified.get(path)!=stamp:
            if digest(path)!=f['sha']: raise ValueError('源文件已变化 '+str(path))
            self.verified[path]=stamp
        return path
    def read(self,p):
        return page_image(self.source(p),p['page'])
    def export(self,parent,progress=lambda x:None):
        done=[p for p in self.pages if p['status']=='done']
        if not done: raise ValueError('没有已确认页面')
        self.save()
        tag=self.data['batch']
        owners=self.db.owners(tag)
        dest=Path(parent)/('dataset_'+tag+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        # UUID filenames can exceed MAX_PATH in deep Windows project folders.
        if os.name=='nt' and len(str(dest.absolute()))+64>=260:
            full=str(dest.resolve())
            if not full.startswith('\\\\?\\'):
                dest=Path('\\\\?\\UNC\\'+full[2:] if full.startswith('\\\\') else '\\\\?\\'+full)
        tmp=dest.with_suffix('.partial')
        tmp.mkdir()
        self.verified.clear()
        rows=[]
        for i,p in enumerate(done):
            progress(f'导出中  {i+1} / {len(done)}')
            im,dpi,method=self.read(p)
            check_boxes(p['boxes'],im.size)
            card=p['card']
            subject,display=owners[p['card_id']]
            if not re.fullmatch('[A-Za-z0-9_-]{1,48}',card): raise ValueError('卡号无效')
            scan="S%03d_P%04d"%(p['fid']+1,p['page'])
            sheet=Image.new('RGB',(900,166*((len(p['boxes'])+5)//6)),'#edf1f4')
            draw=ImageDraw.Draw(sheet)
            for t,box in enumerate(p['boxes']):
                label=box['label']
                kind,pos={'P':('plain_thumb',label[-1]+'1'),'G':('group',label[-1]),'U':('unknown',label)}.get(label[0],('individual',label))
                key=f"{p['card_id']}_{kind}_{pos}"
                path=Path('images')/(box['sample_id']+'.png')
                crop=im.crop(box['rect'])
                if not p['color']: crop=crop.convert('L')
                (tmp/path).parent.mkdir(parents=True,exist_ok=True)
                crop.save(tmp/path,dpi=(dpi,dpi),compress_level=2)
                x,y,r,b=box['rect']
                rows.append(dict(file=path.as_posix(),subject_id=subject,subject_code=display,card_id=p['card_id'],scan_id=p['scan_id'],sample_id=box['sample_id'],batch_id=tag,batch=tag,scan=scan,card=card,impression_id=key,kind=kind,position=pos,pdf=self.source(p).name,page=p['page'],dpi=dpi,source=method,x=x,y=y,right=r,bottom=b,width=r-x,height=b-y,mode=crop.mode,review=box['quality'],sha256=digest(tmp/path),pdf_sha256=self.data['files'][p['fid']]['sha']))
                crop.thumbnail((146,140))
                xx,yy=t%6*150,t//6*166
                sheet.paste(crop,(xx,yy))
                draw.text((xx+3,yy+142),label,fill='#16344a')
            (tmp/'preview').mkdir(exist_ok=True)
            sheet.save(tmp/'preview'/(scan+'.jpg'),quality=90)
        with (tmp/'manifest.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            for row in rows:
                if re.match(r'^[=+@\-\s]',row['pdf']): row['pdf']="'"+row['pdf']
                writer.writerow(row)
        snapshot={**self.data,'files':[{**f,'path':Path(f['path']).name} for f in self.data['files']]}
        snapshot.pop('registry')
        snapshot.update(format='PrintDeskExport2',batch_id=tag,pages=[dict(p,subject_id=owners[p['card_id']][0],subject_code=owners[p['card_id']][1]) for p in self.pages])
        (tmp/'annotations.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=1),'utf8')
        tmp.rename(dest)
        return dest,len(rows)
