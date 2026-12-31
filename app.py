import os, sys, ctypes, copy, traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb, simpledialog
from PIL import ImageTk,Image
from core import *
from people import People

TEAL='#00796e'
DARK='#15293b'
BG='#eff3f6'
TEXT='#243847'
STATES={'todo':'待标','skip':'跳过','done':'完成'}
PRESETS=['十指卡  01','十指卡  02','十指卡  03','十指卡  04','十指卡  05','长卡  06']
OPTIONS=[k+'  '+v for k,v in zip(LABELS,NAMES)]+['U  未知指位']
def frame(parent,side='top',bg='white',**pack):
    obj=tk.Frame(parent,bg=bg)
    obj.pack(side=side,**pack)
    return obj
def label(parent,text,side='top',size=10,color=TEXT,bold=False,**pack):
    obj=tk.Label(parent,text=text,bg=parent['bg'],fg=color,font=('Microsoft YaHei UI',size,'bold' if bold else 'normal'),anchor='w')
    obj.pack(side=side,**pack)
    return obj
def btn(parent,text,cmd,side='left',bg=BG,fg=TEXT,**pack):
    obj=tk.Button(parent,text=text,command=cmd,bg=bg,fg=fg,activebackground='#c4ebe4',activeforeground=TEXT,relief='flat',bd=0,padx=9,pady=5,cursor='hand2',font=('Microsoft YaHei UI',10))
    obj.pack(side=side,**pack)
    return obj

class App:
    def __init__(self,r):
        self.r=r
        r.title('PrintDesk 2.0   /   指纹标注工作台')
        r.geometry('1280x820')
        r.minsize(1000,680)
        r.configure(bg=BG)
        r.report_callback_exception=self.error
        self.pr=self.p=self.im=self.ref=None
        self.sel=-1
        self.history=[]
        self.drag=None
        self.busy=False
        self.dirty=False
        top=frame(r,bg=DARK,fill='x')
        label(top,'PrintDesk', 'left',16,'white',True,padx=(18,8),pady=12)
        label(top,'指纹标注工作台', 'left',10,'#b2cbd7',padx=(0,20))
        for title,fn in [('新建项目',self.new),('打开项目',self.open),('＋ 导入 PDF',self.add)]:
            btn(top,title,fn,bg='#284155',fg='white',padx=3)
        btn(top,'导出数据集  →',self.export,'right',TEAL,'white',padx=15)
        self.title=label(top,'未打开项目','right',10,'#c1ddd9',padx=5)
        self.status=label(r,'新建项目或打开已有 .printdesk 文件',color=TEAL,fill='x',padx=14,pady=7,side='bottom')
        left=frame(r,'left',fill='y',padx=(10,1),pady=(10,0))
        label(left,'页面队列',size=12,bold=True,anchor='w',padx=12,pady=(12,4))
        self.count=label(left,'0 页',color=TEAL,anchor='w',padx=12)
        self.person=btn(left,'人员管理',self.people,'top',TEAL,'white',fill='x',padx=8,pady=6)
        self.queue=self.listbox(left,23,self.jump)
        nav=frame(left,fill='x',padx=7,pady=8)
        btn(nav,'上一页',lambda:self.move(-1),expand=True,fill='x')
        btn(nav,'下一页',lambda:self.move(1),expand=True,fill='x',padx=(4,0))
        btn(left,'定位下一张待标页',self.next,'top',fill='x',padx=7,pady=(0,10))
        panel=frame(r,'right',fill='y',padx=(1,10),pady=(10,0))
        label(panel,'本页标注',size=12,bold=True,padx=12,pady=(10,4),anchor='w')
        self.card=btn(panel,'设置卡号',self.rename,'top',fill='x',padx=9)
        self.rgb=tk.BooleanVar()
        tk.Checkbutton(panel,text='保留彩色（红卡）',bg='white',variable=self.rgb,command=self.color,font=('Microsoft YaHei UI',10)).pack(anchor='w',padx=8)
        line=frame(panel,fill='x',padx=8,pady=3)
        self.layout=ttk.Combobox(line,values=PRESETS,state='readonly',width=13)
        self.layout.current(0)
        self.layout.pack(side='left',expand=True,fill='x')
        btn(line,'套用',self.preset,padx=(4,0))
        btn(panel,'将本页另存为项目模板',self.store_layout,'top',fill='x',padx=8,pady=2)
        line=frame(panel,fill='x',padx=8,pady=4)
        btn(line,'设为参考',self.reference,expand=True,fill='x')
        btn(line,'配准到本页',self.match,expand=True,fill='x',padx=(4,0))
        self.refname=label(panel,'参考页未设置',color='#687c89',padx=10,anchor='w')
        self.boxlist=self.listbox(panel,25,self.pick)
        self.type=ttk.Combobox(panel,values=OPTIONS,state='readonly',width=21)
        self.type.current(0)
        self.type.pack(fill='x',padx=9,pady=3)
        self.type.bind('<<ComboboxSelected>>',self.change_label)
        self.quality=ttk.Combobox(panel,values=['待评估','清晰','偏浅','糊墨','残缺','干扰','需复核'],state='readonly')
        self.quality.pack(fill='x',padx=9,pady=3)
        self.quality.bind('<<ComboboxSelected>>',self.change_quality)
        line=frame(panel,fill='x',padx=8,pady=4)
        btn(line,'删除框',self.delete,expand=True,fill='x')
        btn(line,'撤销',self.undo,expand=True,fill='x',padx=3)
        btn(line,'清空',self.clear,expand=True,fill='x')
        btn(panel,'跳过本页',self.skip,'top',fill='x',padx=8,pady=4)
        btn(panel,'确认并继续   Enter',self.confirm,'top',TEAL,'white',fill='x',padx=8,pady=(0,10))
        mid=frame(r,fill='both',expand=True,padx=7,pady=(10,0))
        bar=frame(mid,fill='x',pady=6,padx=6)
        self.drawbtn=btn(bar,'＋ 画框  D',self.draw_mode)
        btn(bar,'适应',self.fit,'right')
        btn(bar,'＋',lambda:self.zoom(1.3),'right',padx=3)
        btn(bar,'－',lambda:self.zoom(.77),'right')
        self.info=label(bar,'','left',9,padx=8)
        label(mid,'滚轮缩放   ·   拖空白平移   ·   拖框移动   ·   拖角调整   ·   Delete 删除',size=9,color='#566b7a',side='bottom',pady=6)
        c=self.c=tk.Canvas(mid,bg='#dfe6eb',highlightthickness=0)
        c.pack(fill='both',expand=True)
        c.bind('<Configure>',lambda e:self.fit())
        c.bind('<Button-1>',self.down)
        c.bind('<B1-Motion>',self.motion)
        c.bind('<ButtonRelease-1>',self.up)
        c.bind('<MouseWheel>',lambda e:self.zoom(1.22 if e.delta>0 else 1/1.22,e.x,e.y))
        for seq,cmd in [('<Delete>',self.delete),('<Control-z>',self.undo),('<Return>',self.confirm),('<d>',self.draw_mode),('<Escape>',self.cancel),('<Next>',lambda:self.move(1)),('<Prior>',lambda:self.move(-1))]:
            r.bind(seq,lambda e,f=cmd:f() if not self.busy and not self.drag else None)
        r.protocol('WM_DELETE_WINDOW',self.close)
        self.drawing=False

    def error(self,typ,exc,tb):
        self.busy=False
        self.r.config(cursor='')
        self.note('操作失败，当前进度请检查后再继续')
        mb.showerror('操作失败',str(exc) or typ.__name__)
    def note(self,msg):
        self.status.config(text=msg)
        self.r.update_idletasks()
    def listbox(self,parent,width,fn):
        wrap=frame(parent,fill='both',expand=True,padx=6,pady=6)
        sb=ttk.Scrollbar(wrap)
        sb.pack(side='right',fill='y')
        obj=tk.Listbox(wrap,width=width,height=3,exportselection=False,relief='flat',highlightthickness=0,font=('Microsoft YaHei UI',10),selectbackground='#c9ede7',selectforeground='#00594f',fg=TEXT,activestyle='none',yscrollcommand=sb.set)
        obj.pack(fill='both',expand=True)
        sb.config(command=obj.yview)
        obj.bind('<<ListboxSelect>>',lambda e:fn(obj.curselection()[0]) if obj.curselection() else None)
        return obj
    def close(self):
        if self.pr:self.pr.save()
        self.r.destroy()
    def people(self):
        if not self.pr:return mb.showinfo('人员管理','请先新建或打开项目')
        return People(self)
    def new(self):
        path=fd.asksaveasfilename(title='新建项目，建议与 PDF 放在同一目录',defaultextension='.printdesk',filetypes=[('标注项目','*.printdesk')])
        if not path:return
        if Path(path).exists():return mb.showwarning('文件已存在','请使用新文件名或直接打开项目')
        use=mb.askyesnocancel('选择人员库','要选择已有的 SQLite 人员库吗？\n是：跨目录复用其他批次人员。\n否：使用或创建项目同目录的 PrintDesk.sqlite3。')
        if use is None:return
        db=None
        if use:
            db=fd.askopenfilename(filetypes=[('人员库','*.sqlite3')])
            if not db:return
        self.load(path,db)
        self.add()
    def open(self):
        path=fd.askopenfilename(filetypes=[('标注项目','*.printdesk')])
        if path:self.load(path)
    def load(self,path,library=None):
        if self.pr:self.pr.save()
        pr=Project(path,library)
        pr.save()
        self.pr=pr
        self.layouts()
        self.ref=self.p=self.im=None
        self.sel=-1
        self.history=[]
        self.refname.config(text='参考页未设置')
        self.title.config(text=pr.path.stem[:20])
        self.queue.delete(0,'end')
        self.boxlist.delete(0,'end')
        self.info.config(text='')
        self.person.config(text='人员管理')
        self.card.config(text='设置卡号')
        self.count.config(text='0 页')
        if pr.pages:self.jump(pr.data['current'])
        else:self.fit()
    def add(self):
        if not self.pr:return self.new()
        paths=fd.askopenfilenames(title='选择一个或多个 PDF',filetypes=[('PDF','*.pdf')])
        if not paths:return
        start=len(self.pr.pages)
        errors=[]
        for path in paths:
            self.note('正在读取 '+Path(path).name)
            try:self.pr.add(path)
            except Exception as e:errors.append(Path(path).name+'  '+str(e))
        total=len(self.pr.pages)-start
        if total:self.jump(start)
        if errors:mb.showwarning('部分导入失败','\n'.join(errors))
        if self.im or not total:self.note(f'新增 {total} 页，内容相同的 PDF 自动略过')
    def refresh(self):
        pr=self.pr
        i=pr.data['current']
        q=self.queue
        if q.size()!=len(pr.pages):q.delete(0,'end');indices=range(len(pr.pages))
        else:indices=[i]
        for j in indices:
            p=pr.pages[j]
            if j<q.size():q.delete(j)
            q.insert(j," %s   %02d / %03d   %s"%(STATES[p['status']],p['fid']+1,p['page'],p['card'][:9]))
            q.itemconfig(j,fg={'todo':TEXT,'skip':'#8996a1','done':TEAL}[p['status']])
        q.selection_clear(0,'end')
        q.selection_set(i)
        q.see(i)
        n=[p['status'] for p in pr.pages]
        self.count.config(text=f"完成 {n.count('done')}   待标 {n.count('todo')}   共 {len(n)}")
        self.card.config(text='卡号   '+self.p['card'][:15]+'   ✎')
        owner=pr.db.owners(pr.data['batch'])[self.p['card_id']][1]
        self.person.config(text=(owner or '人员待确认')+'  ·  管理')
        self.rgb.set(self.p['color'])
        self.boxlist.delete(0,'end')
        for b in self.p['boxes']:
            k=b['label']
            self.boxlist.insert('end',' '+k+'  '+(NAMES[LABELS.index(k)] if k in LABELS else '未知')+'   '+b['quality'][:9])
        self.pick(self.sel)
    def jump(self,i):
        if not self.pr or not 0<=i<len(self.pr.pages):return
        self.cancel()
        self.pr.data['current']=i
        self.p=self.pr.pages[i]
        self.c.delete('all')
        self.sel=-1
        self.history=[]
        self.im=None
        self.info.config(text='')
        self.refresh()
        self.pr.save()
        self.note('正在读取页面…')
        self.im,dpi,mode=self.pr.read(self.p)
        self.info.config(text=f'{self.im.width} × {self.im.height}   {dpi} dpi  '+('渲染' if mode=='render' else '原图'))
        self.fit()
        self.note(f"{self.pr.source(self.p).name}   /   第 {self.p['page']} 页    ·    {STATES[self.p['status']]}    ·    已自动保存")
    def move(self,d):
        if self.pr:self.jump(self.pr.data['current']+d)
    def next(self):
        if not self.pr:return
        n=len(self.pr.pages)
        for j in range(n):
            i=(self.pr.data['current']+j+1)%n
            if self.pr.pages[i]['status']=='todo':return self.jump(i)
        self.note('全部页面已处理，可以导出数据集')
    def remember(self):
        self.history=(self.history+[copy.deepcopy(self.p)])[-40:]
    def save(self,state='todo'):
        self.p['status']=state
        self.pr.save()
        self.refresh()
        self.note(f"已自动保存   ·   {STATES[state]}   ·   {len(self.p['boxes'])} 个区域")
    def undo(self):
        if self.history:
            prev=self.history.pop()
            self.p.update(prev)
            self.sel=-1
            self.save(prev['status'])
    def rename(self):
        if not self.p:return
        s=simpledialog.askstring('纸卡编号','重复扫描同一纸卡时填写相同卡号。\n请用字母、数字、下划线或短横线。',initialvalue=self.p['card'])
        if s is None:return
        if not re.fullmatch('[A-Za-z0-9_-]{1,48}',s):raise ValueError('卡号无效')
        if s==self.p['card']:return
        if not mb.askyesno('切换纸卡','本页将改用目标卡号的纸卡 UUID 和人员归属。新卡号默认未关联。确认切换？'):return
        self.remember()
        self.p['card']=s
        self.save()
    def color(self):
        if self.p:
            self.remember()
            self.p['color']=self.rgb.get()
            self.save()
    def replace(self,boxes):
        if self.p['boxes'] and not mb.askyesno('替换标注','要替换本页已有框吗？可以撤销。'):return False
        self.remember()
        self.p['boxes']=boxes
        self.sel=-1
        self.save()
        return True
    def clear(self):
        if self.p:self.replace([])
    def layouts(self):
        self.layout.config(values=PRESETS+list(self.pr.data.get('layouts',{})))
        self.layout.current(0)
    def store_layout(self):
        if not self.im:return
        check_boxes(self.p['boxes'],self.im.size)
        name=simpledialog.askstring('保存模板','输入新模板名称，同项目的其他页面可直接套用')
        if not name or not name.strip():return
        name=name.strip()
        layouts=self.pr.data.setdefault('layouts',{})
        if name in PRESETS or name in layouts:raise ValueError('模板名称已存在')
        layouts[name]=[dict(label=b['label'],rect=[v/self.im.size[i%2] for i,v in enumerate(b['rect'])]) for b in self.p['boxes']]
        self.pr.save()
        self.layouts()
        self.layout.set(name)
        self.note('已保存项目模板 '+name)
    def preset(self):
        if not self.im:return
        if self.layout.current()<len(PRESETS):
            boxes=template(self.layout.current(),self.im.size)
        else:
            boxes=[dict(label=b['label'],quality='待评估',rect=[round(v*self.im.size[i%2]) for i,v in enumerate(b['rect'])]) for b in self.pr.data['layouts'][self.layout.get()]]
        check_boxes(boxes,self.im.size)
        self.replace(boxes)
    def reference(self):
        if not self.im:return
        check_boxes(self.p['boxes'],self.im.size)
        self.ref=copy.deepcopy(self.p)
        self.refname.config(text="参考  %02d / %03d   %s"%(self.p['fid']+1,self.p['page'],self.p['card'][:8]))
    def match(self):
        if not self.ref or not self.im:return mb.showinfo('配准','先在已标注页面点击「设为参考」，再切换到重复扫描页。')
        self.note('正在匹配参考页…')
        boxes,n=align(self.pr.read(self.ref)[0],self.im,self.ref['boxes'])
        if self.replace(boxes):
            if mb.askyesno('核对卡号',f"配准内点 {n} 个。请核实是否为同一张纸卡的重复扫描。\n沿用参考卡号 {self.ref['card']} 吗？"):
                self.p['card']=self.ref['card']
                self.p['color']=self.ref['color']
                self.save()
            self.note('配准完成，请逐框检查后确认')
    def skip(self):
        if not self.p:return
        if self.p['boxes'] and not mb.askyesno('跳过','此页有标注。保留框并排除整页吗？'):return
        self.remember()
        self.save('skip')
        self.next()
    def confirm(self):
        if not self.im:return
        check_boxes(self.p['boxes'],self.im.size)
        self.remember()
        self.save('done')
        self.next()
    def export(self):
        if not self.pr:return
        done=[p for p in self.pr.pages if p['status']=='done']
        n=sum(p['status']=='todo' for p in self.pr.pages)
        if not done:return mb.showinfo('导出','请先确认至少一页')
        owners=self.pr.db.owners(self.pr.data['batch'])
        unknown=sum(owners[p['card_id']][0] is None for p in done)
        if not mb.askokcancel('导出确认',f'其中 {unknown} 页未关联人员，人员 ID 将留空。\n本次导出 {len(done)} 页，共 {sum(len(p["boxes"]) for p in done)} 张图。\n剩余 {n} 页待标，跳过页和待标页不导出图像。'):return
        path=fd.askdirectory(title='选择输出位置，将自动创建新文件夹')
        if path:
            self.pr.save()
            dest,num=self.pr.export(path,self.note)
            self.note('已导出 '+str(dest))
            mb.showinfo('导出完成',f'已保存 {num} 张图像及索引到\n{dest}')
    def pick(self,i):
        if i>=0 and self.drawing:self.cancel()
        self.sel=i
        self.boxlist.selection_clear(0,'end')
        if i>=0:
            self.boxlist.selection_set(i)
            self.boxlist.see(i)
            b=self.p['boxes'][i]
            self.type.current(LABELS.index(b['label']) if b['label'] in LABELS else 14)
            self.quality.set(b['quality'])
        else:
            used={b['label'] for b in self.p['boxes']} if self.p else set()
            self.type.current(next((i for i,k in enumerate(LABELS) if k not in used),14))
            self.quality.set('待评估')
        self.overlay()
    def newlabel(self):
        i=self.type.current()
        used={b['label'] for b in self.p['boxes']}
        if i==14:return next('U'+str(j) for j in range(1,len(used)+2) if 'U'+str(j) not in used)
        if LABELS[i] in used:
            self.pick(self.sel)
            raise ValueError('本页已有该指位')
        return LABELS[i]
    def change_label(self,e):
        if self.sel>=0:
            if self.type.current()==14 and self.p['boxes'][self.sel]['label'].startswith('U'):return
            if self.type.get().split()[0]==self.p['boxes'][self.sel]['label']:return
            name=self.newlabel()
            self.remember()
            self.p['boxes'][self.sel]['label']=name
            self.save()
    def change_quality(self,e):
        if self.sel>=0:
            self.remember()
            self.p['boxes'][self.sel]['quality']=self.quality.get()
            self.save()
    def delete(self):
        if self.sel>=0:
            self.remember()
            self.p['boxes'].pop(self.sel)
            self.sel=-1
            self.save()
    def fit(self):
        w,h=self.c.winfo_width(),self.c.winfo_height()
        if self.im:
            self.z=max(.001,min((w-22)/self.im.width,(h-22)/self.im.height))
            self.x=(w-self.im.width*self.z)/2
            self.y=(h-self.im.height*self.z)/2
        self.render()
    def zoom(self,f,x=None,y=None):
        if not self.im or self.drag:return
        if x is None:x,y=self.c.winfo_width()/2,self.c.winfo_height()/2
        z=max(.015,min(5,self.z*f))
        self.x=x-(x-self.x)*z/self.z
        self.y=y-(y-self.y)*z/self.z
        self.z=z
        self.render()
    def render(self):
        c=self.c
        w,h=c.winfo_width(),c.winfo_height()
        c.delete('all')
        if not self.im:
            c.create_text(w/2,h/2-32,text='开始标注',font=('Microsoft YaHei UI',19,'bold'),fill=DARK)
            c.create_text(w/2,h/2+10,text='新建项目并导入 PDF，或打开已有项目',font=('Microsoft YaHei UI',11),fill='#507080')
            return
        self.x=max(30-self.im.width*self.z,min(w-30,self.x))
        self.y=max(30-self.im.height*self.z,min(h-30,self.y))
        x,y=max(0,round(self.x)),max(0,round(self.y))
        a,b=max(0,(x-self.x)/self.z),max(0,(y-self.y)/self.z)
        u,v=min(self.im.width,(w-self.x)/self.z),min(self.im.height,(h-self.y)/self.z)
        if u<=a or v<=b:return
        image=self.im.resize((max(1,round((u-a)*self.z)),max(1,round((v-b)*self.z))),Image.Resampling.BILINEAR,box=(a,b,u,v),reducing_gap=2)
        self.photo=ImageTk.PhotoImage(image)
        c.create_image(x,y,anchor='nw',image=self.photo)
        self.overlay()
    def coords(self,r):
        return [t*self.z+(self.x if i%2==0 else self.y) for i,t in enumerate(r)]
    def overlay(self):
        c=self.c
        c.delete('marks')
        if not self.im:return
        for i,box in enumerate(self.p['boxes']):
            x,y,r,b=self.coords(box['rect'])
            color='#e15b16' if i==self.sel else TEAL
            c.create_rectangle(x,y,r,b,outline=color,width=2,tags='marks')
            c.create_rectangle(x,y,x+26,y+16,fill=color,outline=color,tags='marks')
            c.create_text(x+13,y+8,text=box['label'],fill='white',font=('Arial',9,'bold'),tags='marks')
            if i==self.sel:
                for xx in [x,r]:
                    for yy in [y,b]:c.create_rectangle(xx-4,yy-4,xx+4,yy+4,fill='white',outline=color,tags='marks')
    def cancel(self):
        self.drawing=False
        self.drawbtn.config(bg=BG,fg=TEXT)
        self.c.config(cursor='')
        self.drag=None
        self.c.delete('ghost')
    def draw_mode(self):
        if not self.im:return
        if self.drawing:return self.cancel()
        self.pick(-1)
        self.drawing=True
        self.drawbtn.config(bg=TEAL,fg='white')
        self.c.config(cursor='crosshair')
        self.note('选择右侧指位，在页面上拖出矩形。连续画框自动切换指位，Esc 退出。')
    def point(self,e):
        return (min(self.im.width,max(0,round((e.x-self.x)/self.z))),min(self.im.height,max(0,round((e.y-self.y)/self.z))))
    def down(self,e):
        if not self.im:return
        pt=self.point(e)
        if self.drawing:
            self.drag=('new',pt,None)
            return
        if self.sel>=0:
            rect=self.p['boxes'][self.sel]['rect']
            x,y,r,b=self.coords(rect)
            for ix,xx in enumerate((x,r)):
                for iy,yy in enumerate((y,b)):
                    if max(abs(e.x-xx),abs(e.y-yy))<=9:
                        self.drag=('resize',pt,(rect[2-2*ix],rect[3-2*iy]))
                        return
        for i in reversed(range(len(self.p['boxes']))):
            rect=self.p['boxes'][i]['rect']
            x,y,r,b=rect
            if x<=pt[0]<=r and y<=pt[1]<=b:
                self.pick(i)
                self.drag=('move',(e.x,e.y),rect)
                return
        self.pick(-1)
        self.drag=('pan',(e.x,e.y),(self.x,self.y))
    def motion(self,e):
        if not self.drag:return
        action,(x,y),old=self.drag
        if action=='pan':
            self.x,self.y=old[0]+e.x-x,old[1]+e.y-y
            self.render()
            return
        u,v=self.point(e)
        if action=='move':
            l,t,r,b=old
            dx=max(-l,min(self.im.width-r,round((e.x-x)/self.z)))
            dy=max(-t,min(self.im.height-b,round((e.y-y)/self.z)))
            rect=[l+dx,t+dy,r+dx,b+dy]
        else:
            if action=='resize':x,y=old
            rect=[min(x,u),min(y,v),max(x,u),max(y,v)]
        self.c.delete('ghost')
        self.c.create_rectangle(*self.coords(rect),outline='#e15b16',width=2,dash=(5,3),tags='ghost')
        return rect
    def up(self,e):
        if not self.drag:return
        action=self.drag[0]
        rect=self.motion(e)
        self.drag=None
        self.c.delete('ghost')
        if not rect or min(rect[2]-rect[0],rect[3]-rect[1])<10:return
        if action=='new':
            k=self.newlabel()
            self.remember()
            self.p['boxes'].append(dict(label=k,rect=rect,quality=self.quality.get()))
            self.sel=-1
        else:
            if self.p['boxes'][self.sel]['rect']==rect:return
            self.remember()
            self.p['boxes'][self.sel]['rect']=rect
        self.save()
        if action=='new' and k.startswith('U'):self.type.current(14)

if __name__=='__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    root=tk.Tk()
    root.tk.call('tk','scaling',min(1.5,root.winfo_screenheight()/550,root.winfo_screenwidth()/860))
    app=App(root)
    root.state('zoomed')
    if len(sys.argv)>1:root.after(150,lambda:app.load(sys.argv[1]))
    root.mainloop()
