"""Subject assignment and cross-batch history viewer."""
import tkinter as tk
from tkinter import ttk, messagebox as mb, simpledialog

class People:
    def __init__(self,app):
        self.app=app
        self.pr=app.pr
        self.db=self.pr.db
        self.page=app.p
        self.card=self.page['card_id'] if self.page else None
        w=self.w=tk.Toplevel(app.r)
        w.title('人员与纸卡  /  PrintDesk 2.0')
        w.geometry('840x550')
        w.transient(app.r)
        w.grab_set()
        self.heading=ttk.Label(w,font=('Microsoft YaHei UI',12,'bold'))
        self.heading.pack(anchor='w',padx=18,pady=(16,5))
        ttk.Label(w,text='当前人员库   '+str(self.db.path),wraplength=790).pack(anchor='w',padx=18)
        bar=ttk.Frame(w)
        bar.pack(fill='x',padx=18,pady=12)
        ttk.Label(bar,text='搜索人员编号或 UUID  ').pack(side='left')
        self.query=tk.StringVar()
        entry=ttk.Entry(bar,textvariable=self.query)
        entry.pack(side='left',fill='x',expand=True)
        for title,cmd in [('新建人员',self.create),('导入人员 UUID',self.import_id),('恢复档案',self.restore),('变更历史',self.history)]:
            ttk.Button(bar,text=title,command=cmd).pack(side='left',padx=(6,0))
        self.table=self.tree(w,['人员编号','人员 UUID','纸卡数','本批次卡号'],[95,320,65,220])
        footer=ttk.Frame(w)
        footer.pack(fill='x',padx=18,pady=14)
        for title,fn in [('关联所选人员',self.assign),('解除本卡关联',self.unlink),('合并当前人员到所选人员',self.merge),('复制所选 UUID',self.copy),('关闭',w.destroy)]:
            ttk.Button(footer,text=title,command=fn).pack(side='left',padx=(0,6))
        ttk.Label(w,text='同一卡号的所有扫描页共用人员归属。合并将影响本库所有批次。仅在有依据时关联。').pack(anchor='w',padx=18,pady=(0,14))
        self.query.trace_add('write',lambda *_:self.render())
        self.refresh()
        entry.focus_set()

    def tree(self,parent,cols,widths):
        frame=ttk.Frame(parent)
        frame.pack(fill='both',expand=True,padx=18)
        t=ttk.Treeview(frame,columns=cols,show='headings',selectmode='browse')
        for k,n in zip(cols,widths):
            t.heading(k,text=k)
            t.column(k,width=n,minwidth=n)
        for orient,side,fill,view in [('horizontal','bottom','x',t.xview),('vertical','right','y',t.yview)]:
            sb=ttk.Scrollbar(frame,orient=orient,command=view)
            sb.pack(side=side,fill=fill)
            t.configure(**{fill+'scrollcommand':sb.set})
        t.pack(expand=True,fill='both')
        return t

    def refresh(self,focus=None):
        self.rows=self.db.people()
        self.owners=self.db.owners(self.pr.data['batch'])
        self.sid,code=self.owners.get(self.card,(None,None))
        self.heading.config(text=('本页纸卡  '+self.page['card']+'     /     '+(code or '人员待确认')) if self.card else '人员管理')
        self.cards={}
        for p in self.pr.pages:
            owner=self.owners[p['card_id']][0]
            self.cards.setdefault(owner,set()).add(p['card'])
        self.query.set('')
        sid=focus or self.sid
        if sid and self.table.exists(sid):
            self.table.selection_set(sid)
            self.table.see(sid)
        if self.page:self.app.refresh()

    def render(self):
        term=self.query.get().lower().strip()
        t=self.table
        t.delete(*t.get_children())
        for code,sid,num in self.rows:
            if term in (code+' '+sid).lower():
                t.insert('','end',iid=sid,values=(code,sid,num,'  '.join(sorted(self.cards.get(sid,())))))

    def chosen(self):
        selected=self.table.selection()
        if not selected:raise ValueError('请先选择人员')
        return selected[0]

    def create(self):
        sid=self.db.create()
        self.refresh(sid)
        if self.card:self.assign()

    def restore(self):
        value=simpledialog.askstring('恢复已合并的档案','填写变更历史中被合并的人员 UUID。恢复原编号后，请手动重新关联纸卡。',parent=self.w)
        if value:
            sid=value.strip().lower()
            self.db.reactivate(sid)
            self.refresh(sid)

    def import_id(self):
        value=simpledialog.askstring('复用跨库人员','粘贴已核实的 UUID v4，显示编号由本库分配。',parent=self.w)
        if value:self.refresh(self.db.create(value.strip().lower()))

    def set_owner(self,target):
        if not self.card:raise ValueError('请先打开扫描页')
        if self.sid==target:return
        code=self.table.item(target,'values')[0] if target else '人员待确认'
        n=sum(p['card_id']==self.card for p in self.pr.pages)
        if mb.askyesno('确认纸卡归属',f"将纸卡 {self.page['card']} 的全部 {n} 页关联改为「{code}」？",parent=self.w):
            self.db.assign(self.card,target)
            self.refresh()

    def assign(self):self.set_owner(self.chosen())
    def unlink(self):self.set_owner(None)
    def merge(self):
        if not self.sid:raise ValueError('当前纸卡尚未关联人员')
        target=self.chosen()
        if target==self.sid:raise ValueError('请选择另一名人员')
        code=self.table.item(target,'values')[0]
        old=self.owners[self.card][1]
        if mb.askyesno('跨批次合并',f'将 {old} 在本库所有批次的纸卡转给 {code}，并停用 {old}。\n无法一键撤销，确认合并吗？',parent=self.w):
            self.db.merge(self.sid,target)
            self.refresh()
    def copy(self):
        sid=self.chosen()
        self.w.clipboard_clear()
        self.w.clipboard_append(sid)
    def history(self):
        win=tk.Toplevel(self.w)
        win.title('本库变更历史  /  从新到旧')
        win.geometry('950x440')
        win.transient(self.w)
        t=self.tree(win,['UTC 时间','操作','对象 UUID','原 UUID','新 UUID'],[175,90,290,290,290])
        for row in self.db.history():
            t.insert('','end',values=[v or '—' for v in row])
        def copy_event():
            if t.selection():
                self.w.clipboard_clear()
                self.w.clipboard_append(t.item(t.selection()[0],'values')[2])
        ttk.Button(win,text='复制所选对象 UUID',command=copy_event).pack(pady=5)
        win.grab_set()
        win.protocol('WM_DELETE_WINDOW',lambda:(win.destroy(),self.w.grab_set()))
