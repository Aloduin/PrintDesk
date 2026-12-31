"""Local, shared PrintDesk subject registry. No raw scans or names."""
import sqlite3, uuid, re
from pathlib import Path
from contextlib import contextmanager, closing

def uid():
    return str(uuid.uuid4())

def valid(value):
    if not isinstance(value,str) or str(uuid.UUID(value))!=value or uuid.UUID(value).version!=4:
        raise ValueError('需要标准 UUID v4')
    return value

SCHEMA="""
CREATE TABLE IF NOT EXISTS registry(id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS subjects(
 number INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
 merged_into TEXT REFERENCES subjects(id));
CREATE TABLE IF NOT EXISTS cards(
 id TEXT PRIMARY KEY, batch TEXT NOT NULL, code TEXT NOT NULL,
 subject TEXT REFERENCES subjects(id), UNIQUE(batch,code));
CREATE TABLE IF NOT EXISTS scans(
 id TEXT PRIMARY KEY, card TEXT NOT NULL REFERENCES cards(id));
CREATE TABLE IF NOT EXISTS history(
 seq INTEGER PRIMARY KEY, time TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 action TEXT NOT NULL, entity TEXT NOT NULL, previous TEXT, current TEXT);
CREATE INDEX IF NOT EXISTS card_owner ON cards(subject);
CREATE INDEX IF NOT EXISTS scan_card ON scans(card);
"""

class Registry:
    def __init__(self,path,expected=None):
        self.path=Path(path).resolve()
        if expected and not self.path.is_file():
            raise ValueError('找不到配套人员库，请恢复原库及相对路径：'+str(self.path))
        with closing(sqlite3.connect(self.path)) as db, db:
            if not expected:
                if db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0] and not db.execute("SELECT 1 FROM sqlite_master WHERE name='registry'").fetchone():
                    raise ValueError('所选数据库不是 PrintDesk 人员库')
                db.executescript(SCHEMA)
                db.execute('INSERT INTO registry SELECT ? WHERE NOT EXISTS(SELECT 1 FROM registry)',(uid(),))
            self.id=valid(db.execute('SELECT id FROM registry').fetchone()[0])
            if expected and self.id!=expected:raise ValueError('人员库不匹配，请恢复原库')

    @contextmanager
    def connect(self,write=False):
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True)) as db, db:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            if db.execute('SELECT id FROM registry').fetchone()!=(self.id,):
                raise ValueError('人员库已被替换')
            yield db

    @staticmethod
    def log(db,action,key,old,new):
        db.execute('INSERT INTO history(action,entity,previous,current) VALUES(?,?,?,?)',(action,key,old,new))

    def sync(self,batch,pages):
        valid(batch)
        with self.connect(True) as db:
            codes=dict(db.execute('SELECT code,id FROM cards WHERE batch=?',(batch,)))
            scans=dict(db.execute('SELECT s.id,s.card FROM scans s JOIN cards c ON s.card=c.id WHERE c.batch=?',(batch,)))
            seen=set()
            for p in pages:
                name=p['card']
                if not re.fullmatch('[A-Za-z0-9_-]{1,48}',name):raise ValueError('卡号无效')
                if 'card_id' in p and p.get('scan_id') not in scans:
                    raise ValueError('人员库缺少该扫描记录，可能使用了过期备份，请恢复配套人员库')
                if name not in codes:
                    codes[name]=uid()
                    db.execute('INSERT INTO cards(id,batch,code) VALUES(?,?,?)',(codes[name],batch,name))
                card=codes[name]
                if 'scan_id' not in p:p['scan_id']=uid()
                scan=valid(p['scan_id'])
                if scan in seen:raise ValueError('扫描 ID 重复')
                seen.add(scan)
                old=scans.get(scan)
                if not old:
                    db.execute('INSERT INTO scans VALUES(?,?)',(scan,card))
                elif old!=card:
                    db.execute('UPDATE scans SET card=? WHERE id=?',(card,scan))
                    self.log(db,'切换纸卡',scan,old,card)
                p['card_id']=card
                for b in p['boxes']:
                    if 'sample_id' not in b:b['sample_id']=uid()
                    sample=valid(b['sample_id'])
                    if sample in seen:raise ValueError('样本 ID 重复')
                    seen.add(sample)

    @staticmethod
    def active(db,sid):
        if not db.execute('SELECT 1 FROM subjects WHERE id=? AND merged_into IS NULL',(valid(sid),)).fetchone():
            raise ValueError('人员不存在或已合并')

    def create(self,sid=None):
        sid=valid(sid) if sid else uid()
        with self.connect(True) as db:
            if db.execute('SELECT 1 FROM subjects WHERE id=?',(sid,)).fetchone():
                raise ValueError('该 UUID 已建档，请搜索已有人员')
            db.execute('INSERT INTO subjects(id) VALUES(?)',(sid,))
            self.log(db,'建档',sid,None,sid)
        return sid

    def people(self):
        with self.connect() as db:
            return db.execute("""SELECT printf('P%06d',s.number),s.id,count(DISTINCT c.id)
                FROM subjects s LEFT JOIN cards c ON s.id=c.subject AND EXISTS(SELECT 1 FROM scans WHERE card=c.id)
                WHERE s.merged_into IS NULL GROUP BY s.number ORDER BY s.number""").fetchall()

    def owners(self,batch):
        with self.connect() as db:
            return {cid:(sid,code) for cid,sid,code in db.execute("""
              SELECT c.id,c.subject,CASE WHEN s.number IS NOT NULL THEN printf('P%06d',s.number) END
              FROM cards c LEFT JOIN subjects s ON c.subject=s.id WHERE c.batch=?""",(batch,))}

    def assign(self,card,sid):
        with self.connect(True) as db:
            if sid is not None:self.active(db,sid)
            old=db.execute('SELECT subject FROM cards WHERE id=?',(card,)).fetchone()[0]
            if old==sid:return
            db.execute('UPDATE cards SET subject=? WHERE id=?',(sid,card))
            self.log(db,'纸卡归属',card,old,sid)

    def merge(self,source,target):
        if source==target:raise ValueError('请选择另一人')
        with self.connect(True) as db:
            self.active(db,source)
            self.active(db,target)
            for (card,) in db.execute('SELECT id FROM cards WHERE subject=?',(source,)).fetchall():
                self.log(db,'合并转移',card,source,target)
            db.execute('UPDATE cards SET subject=? WHERE subject=?',(target,source))
            db.execute('UPDATE subjects SET merged_into=? WHERE id=?',(target,source))
            self.log(db,'合并人员',source,source,target)

    def reactivate(self,sid):
        with self.connect(True) as db:
            row=db.execute('SELECT merged_into FROM subjects WHERE id=?',(valid(sid),)).fetchone()
            if not row or not row[0]:raise ValueError('此编号不是已合并档案')
            db.execute('UPDATE subjects SET merged_into=NULL WHERE id=?',(sid,))
            self.log(db,'恢复档案',sid,row[0],sid)

    def history(self):
        with self.connect() as db:
            return db.execute('SELECT time,action,entity,previous,current FROM history ORDER BY seq DESC').fetchall()
