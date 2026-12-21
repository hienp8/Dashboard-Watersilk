#!/usr/bin/env python3
"""Đọc các file báo cáo trong thư mục inbox/ và cập nhật data/data.json.
Dùng: python scripts/ingest.py [thư_mục_inbox] [data.json]   (file .xls cần: pip install xlrd)"""
import json,re,sys,os,glob,shutil
import openpyxl
import inbox_dedup
GR={'GVS':'Giấy vệ sinh','GVS15':'Giấy vệ sinh','KLM':'Khăn lau mặt','KA':'Khăn ăn','KĐN':'Khăn đa năng','KU':'Khăn ướt','CKTP':'Chiết khấu','ĐC':'Điều chỉnh','KM':'Khuyến mại'}
RG={'MIỀN NÚI':'Miền Núi','HÀ NỘI':'Hà Nội','ĐBSH':'ĐBSH','MIỀN TRUNG':'Miền Trung','MIỀN NAM':'Miền Nam'}
KEY={'sales':lambda r:(r[0],r[1]),'xnt':lambda r:(r[0],r[1]),'tt':lambda r:(r[0],r[1]),'dt':lambda r:(r[0],r[1]),'comp':lambda r:(r[0],r[1],r[2]),'plan':lambda r:(r[0],r[1],r[2]),'sx':lambda r:(r[0],r[1],r[2])}
def txt(v): return '' if v is None else str(v).strip()
def isn(v): return isinstance(v,(int,float)) and not isinstance(v,bool)
def num(v):
    if isn(v): return float(v)
    n=[float(x) for x in re.findall(r'\d+(?:\.\d+)?',str(v or '').replace(',','.'))]
    return (n[0]+(n[1] if len(n)>1 else n[0]))/2 if n else None
def read(path):
    with open(path,'rb') as fh: head=fh.read(8)
    if head[:4]==b'\xd0\xcf\x11\xe0':
        import xlrd
        wb=xlrd.open_workbook(path); S={s.name:[[(c if c!='' else None) for c in s.row_values(i)] for i in range(s.nrows)] for s in wb.sheets()}
    elif head[:2]==b'PK':
        wb=openpyxl.load_workbook(path,data_only=True); S={ws.title:[list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    else:
        raise ValueError('không phải file Excel (.xls/.xlsx)')
    return {k:[r+[None]*(max(0,30-len(r))) for r in v] for k,v in S.items()}
def period(name,y0=0,m0=0):
    m=re.search(r'T0?(\d{1,2})(?!\d)',name,re.I); y=re.search(r'(20\d\d)',name)
    return (int(y[1]) if y else y0, int(m[1]) if m else m0)
def p_sx(S,name):
    a=list(S.values())[0]; hd=a[:12]
    ti=next((txt(c) for r in hd for c in r if 'TIÊU THỤ THÁNG' in txt(c).upper()),''); mm=re.search(r'THÁNG\s*(\d+)\s*/\s*(\d{4})',ti,re.I)
    if not mm: raise ValueError('không đọc được tháng/năm')
    y,m=int(mm[2]),int(mm[1]); hi=next(i for i,r in enumerate(a) if any(re.fullmatch(r'\s*SẢN PHẨM\s*',txt(c),re.I) for c in r))
    sx=[];CODES=[('cl',r'cuộn lớn'),('tp',r'thành phẩm'),('go',r'^gỗ dán'),('ku',r'khăn ướt ws'),('pm',r'papamama')]
    for r in a[hi+2:]:
        n=txt(r[1])
        if n.lower().startswith('ghi chú'): break
        if not n or 'trả lại' in n or n.lower().startswith('tổng'): continue
        cd=next((c for c,rx in CODES if re.search(rx,n,re.I)),None)
        if cd and any(isn(x) for x in r[3:13]) and not any(x[2]==cd for x in sx): sx.append([y,m,cd]+[round(x,2) if isn(x) else None for x in r[3:13]])
    th=kh=None
    for r in hd[:9]:
        for j,c in enumerate(r):
            if isinstance(c,str) and re.search(r'doanh thu',c,re.I):
                nx=next((x for x in r[j+1:] if isn(x)),None)
                if re.search(r'kế hoạch',c,re.I): kh=nx
                elif re.search(r'thực hiện',c,re.I): th=nx
    tt=[y,m,None,None,None]
    for r in sx:
        if r[2]=='cl': tt[2]=r[8]
        elif r[2]=='tp': tt[3]=r[8]
        elif r[2]=='go': tt[4]=r[8]
    dt=[[y,m,round(th/1e3)/1e3,round(kh/1e3)/1e3 if kh is not None else None]] if th is not None else []
    return {'sx':sx,'dt':dt,'tt':[tt]}
def period_rows(rows,name,y0=0,m0=0):
    y,m=period(name,y0,m0)
    if y and m: return y,m
    blob=' '.join(txt(c) for r in rows for c in r if c is not None)
    mm=re.search(r'[Tt]háng\s*0?(\d{1,2})\s*(?:năm|[.\-/ ])\s*(20\d{2})',blob)
    if mm: return int(mm[2]),int(mm[1])
    yy=re.search(r'(20\d{2})',blob)
    return (int(yy[1]) if yy else y, m)
def p_bh(S,name,y0,m0):
    a=next((rows for rows in S.values() if any(r[0]=='Mã số' for r in rows[:25])),list(S.values())[0])
    h=next(i for i,r in enumerate(a) if r[0]=='Mã số'); H={txt(c):j for j,c in enumerate(a[h]) if c}
    y,m=period_rows(a[:h+1],name,y0,m0)
    if not y or not m: raise ValueError('không xác định được kỳ')
    out=[];c=''
    g=lambda r,k:r[H[k]] if k in H and isn(r[H[k]]) else 0
    for r in a[h+1:]:
        if r[1] and txt(r[1]).startswith('Đối tượng'): c=txt(r[1]).replace('Đối tượng:','').strip(); continue
        code=txt(r[0])
        if not code or not c or re.match(r'(Tổng cộng|Người lập)',code): continue
        out.append([y,m,c[:60],code,GR.get(code.split('_')[0],'Khác'),round(g(r,'Số lượng'),1),round(g(r,'Doanh số (chưa thuế)')),round(g(r,'Doanh số (chưa CK)'))])
    return {'sales':out}
def p_xnt_multi(S):
    best={}
    for n in S:
        mm=re.match(r'\s*T0?(\d{1,2})-(\d{4})',n)
        if not mm: continue
        sc=0 if 'chuẩn' in n else 1 if re.fullmatch(r'\s*T0?\d+-\d{4}\s*',n) else 2; k=(int(mm[2]),int(mm[1]))
        if k not in best or sc<best[k][0]: best[k]=(sc,n)
    out=[]
    for (y,m),(_,n) in best.items():
        reg=''
        for r in S[n][3:]:
            a,b=txt(r[0]),txt(r[1])
            if re.match(r'KV\s',a,re.I): reg=RG.get(re.sub(r'^KV\s+','',a,flags=re.I).upper().strip(),a); continue
            if not b or not reg or re.match(r'(TỔNG|Tổng|CỘNG|Cộng)',a) or re.search(r'^\(|\)\s*\+|\+\s*\(|^(TỔNG|Tổng|CỘNG|Cộng)',b): continue
            pv=isinstance(r[2],str) and r[2].strip(); v=[x for x in (r[3:8] if pv else r[2:]) if isn(x)]
            if len(v)>=4: out.append([y,m,reg,b,round(v[0]),round(v[1]),round(v[2]),round(v[3])])
    return {'xnt':out}
def p_tt(S,old):
    o={}
    for s,i in (('CUỘN LỚN',2),('thành phẩm',3),('Gỗ',4)):
        a=S[s]
        for r in range(2,14):
            for c in range(1,11):
                v=a[r][c] if r<len(a) else None
                if isn(v) and v>0:
                    y,m=2016+c,r-1; e=next((t for t in old if t[0]==y and t[1]==m),[y,m,None,None,None]); o.setdefault((y,m),list(e))[i]=v
    return {'tt':list(o.values())}
def _comp_scale(v):
    if v is None: return None
    return round(v/1000.0,3) if v>=1000 else v
def _comp_raw(v):
    if isn(v): return round(v/1000.0,3) if v>=1000 else v
    return v
def p_comp(S,name,y0,m0):
    a=next((rows for rows in S.values() if any(re.search('SO SÁNH ĐỐI THỦ',txt(c),re.I) for r in rows[:4] for c in r)),list(S.values())[0])
    area=re.sub(r'.*Khu vực:\s*','',txt(next((c for c in a[2] if c),''))).strip()
    dt=txt(next((c for c in a[1] if c),'')); mm=re.search(r'háng\s*(\d+)\D+(20\d{2})',dt,re.I); y,m=(int(mm[2]),int(mm[1])) if mm else period_rows(a[:4],name,y0,m0)
    if not y or not m: raise ValueError('không xác định được kỳ')
    sub_blob=' '.join(txt(c).lower() for c in a[4] if c)
    out=[]
    if 'chia giá' in sub_blob or any(re.search(r'posy|lan dũng|hàng không',txt(c),re.I) for c in a[3]):
        # Bố cục Miền Trung (Đơn giá / Đính kèm / Chương trình / Chia giá)
        hdr=a[3]; sub=a[4]; starts=[]
        for j,c in enumerate(hdr):
            tc=txt(c)
            if not tc or tc in ('STT','Tên sản phẩm'): continue
            if re.match(r'^Đơn\s*giá$',tc,re.I): continue
            label=re.sub(r'\(.*?\)','',tc).replace('Giấy','').strip()
            if 'sông đuống' in label.lower(): label='Sông Đuống'
            s=j-1 if (j>2 and re.match(r'^Đơn\s*giá$',txt(hdr[j-1]),re.I)) else j
            starts.append((s,label))
        for idx,(s,comp_name) in enumerate(starts):
            e=starts[idx+1][0] if idx+1<len(starts) else len(sub)
            c_unit=next((k for k in range(s,e) if re.match(r'^Đơn\s*giá$',txt(hdr[k])+' '+txt(sub[k]),re.I) or re.search(r'đơn giá',txt(hdr[k])+' '+txt(sub[k]),re.I)),s)
            c_chia=next((k for k in range(s,e) if 'chia giá' in txt(sub[k]).lower()),None)
            c_att=next((k for k in range(s,e) if 'đính kèm' in txt(sub[k]).lower()),None)
            c_prg=next((k for k in range(s,e) if 'chương trình' in txt(sub[k]).lower()),None)
            for r in a[5:40]:
                if not isn(r[0]) or not isinstance(r[1],str): continue
                p=r[c_unit] if c_unit is not None else None
                q=r[c_chia] if c_chia is not None else None
                if p is None and q is None: continue
                notes=[txt(r[x]) for x in (c_att,c_prg) if x is not None and txt(r[x])]
                out.append([y,m,area,re.sub(r'\s+',' ',r[1].strip()),comp_name,_comp_raw(p),_comp_raw(q),_comp_scale(num(p)),_comp_scale(num(q)),' · '.join(notes)])
    else:
        for r in a[5:40]:
            if not isinstance(r[1],str): continue
            for k,n in enumerate(['Tiến Hiếu','Thuận Phát','Xương Giang','Sông Đuống']):
                s=2+4*k; p,q=r[s+1],r[s+2]
                if p is None and q is None: continue
                out.append([y,m,area,r[1].strip().replace('\n',' '),n,_comp_raw(p),_comp_raw(q),_comp_scale(num(p)),_comp_scale(num(q)),txt(r[s])])
    return {'comp':out}
def p_w(S,name,y0,m0):
    tn=next(n for n in S if re.search('Thành Phẩm Toàn Quốc',n,re.I)); xn=next(n for n in S if re.search('XUẤT NHẬP TỒN',n,re.I)); t=S[tn]
    ti=txt(next((c for r in t[:4] for c in r if re.search(r'THÁNG\s*\d+',txt(c),re.I)),'')); mm=re.search(r'THÁNG\s*(\d+)\s*(?:NĂM\s*)?(\d{4})?',ti,re.I)
    py,pm=period(name,y0,m0); m=int(mm[1]) if mm else pm; y=int(mm[2]) if mm and mm[2] else py
    if not y or not m: raise ValueError('không xác định được kỳ')
    sc=lambda v:(v/1e9 if v>1e6 else v/1e3) if isn(v) else 0
    plan=[[y,m,txt(r[2]),round(sc(r[3]),4),round(sc(r[12]),4),'BC tiêu thụ & XNT (đến tuần báo cáo)'] for r in t[5:] if isn(r[0]) and r[2] and isn(r[3]) and re.search(r'Hà Nội|ĐBSH|Miền|Siêu thị',txt(r[2]),re.I)]
    xnt=[];reg=''
    for r in S[xn]:
        a=txt(r[0])
        if re.match(r'KHU VỰC',a,re.I):
            u=a.upper(); reg='ĐBSH' if ('SÔNG HỒNG' in u or 'ĐBSH' in u) else 'Hà Nội' if 'HÀ NỘI' in u else 'Miền Trung' if 'TRUNG' in u else 'Miền Núi' if 'NÚI' in u else 'Miền Nam' if 'NAM' in u else a; continue
        if isn(r[0]) and txt(r[1]) and reg: xnt.append([y,m,reg,re.sub(r'[^\w\s\(\)/\-\.]+$','',txt(r[1])).strip(),*[round(r[i]) if isn(r[i]) else 0 for i in (4,5,6,7)]])
    return {'plan':plan,'xnt':xnt}
def is_aux_regional(S,name):
    if all(len(v)==0 or all(not txt(c) for r in v[:20] for c in r) for v in S.values()): return 'File trống (không có dữ liệu)'
    for rows in S.values():
        blob=' '.join(txt(c) for r in rows[:6] for c in r if c)
        if re.search(r'BẢNG KÊ HÀNG GỬI|KẾ HOẠCH TIÊU THỤ THÁNG',blob,re.I):
            return 'Báo cáo phụ khu vực (lưu trữ)'
    if re.search(r'^Báo cáo tình hình|^BÁO CÁO TÌNH HÌNH|XNT\s*TH[ÁA]NG.*KV\s*HN',name,re.I):
        return 'Báo cáo phụ khu vực (lưu trữ)'
    return None
def detect(S,name,y0=0,m0=0,D=None):
    sn=list(S)
    if any(re.search('SẢN XUẤT VÀ TIÊU THỤ',txt(c),re.I) for rows in S.values() for r in rows[:12] for c in r): return p_sx(S,name)
    if any(re.search('Thành Phẩm Toàn Quốc',n,re.I) for n in sn) and any(re.search('XUẤT NHẬP TỒN',n,re.I) for n in sn): return p_w(S,name,y0,m0)
    if 'CUỘN LỚN' in sn and 'thành phẩm' in sn: return p_tt(S,D['tt'] if D else [])
    if any(re.match(r'\s*T0?\d+-\d{4}',n) for n in sn): return p_xnt_multi(S)
    if any(r[0]=='Mã số' for rows in S.values() for r in rows[:25]): return p_bh(S,name,y0,m0)
    if any(re.search('SO SÁNH ĐỐI THỦ',txt(c),re.I) for rows in S.values() for r in rows[:4] for c in r): return p_comp(S,name,y0,m0)
    aux=is_aux_regional(S,name)
    if aux: return {'__archive__':aux}
    raise ValueError('chưa nhận dạng được loại file')
def put(D,k,rows):
    ks={KEY[k](r) for r in rows}; D[k]=[r for r in D.get(k,[]) if KEY[k](r) not in ks]+rows
KN={'sales':'Bán hàng','xnt':'Xuất nhập tồn NPP','tt':'Sản lượng tháng','sx':'Sản xuất & tiêu thụ','dt':'Doanh thu','plan':'Khoán khu vực','comp':'Giá đối thủ','kh':'Kế hoạch'}
def main():
    import datetime
    inbox=sys.argv[1] if len(sys.argv)>1 else 'inbox'; dj=sys.argv[2] if len(sys.argv)>2 else 'data/data.json'
    D=json.load(open(dj,encoding='utf-8')); n=0; D.setdefault('log',[])
    seen_hashes=inbox_dedup.known_processed_hashes(inbox)
    for f in sorted(glob.glob(os.path.join(inbox,'*.xls*'))):
        if f.endswith('.meta.json'): continue
        name=os.path.basename(f); meta={}
        mp=f+'.meta.json'
        try:
            digest=inbox_dedup.file_sha256(f)
        except OSError:
            digest=''
        if digest and digest in seen_hashes:
            print('BỎ QUA',name,'trùng nội dung file đã xử lý')
            inbox_dedup.drop_duplicate(f)
            continue
        if os.path.exists(mp):
            try: meta=json.load(open(mp,encoding='utf-8'))
            except Exception: meta={}
        now=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        src=meta.get('source') or ('GitHub' if os.environ.get('GITHUB_ACTIONS') else 'Cục bộ')
        by=meta.get('from') or os.environ.get('GITHUB_ACTOR','') or os.environ.get('USERNAME','') or 'Hệ thống'
        try:
            res=detect(read(f),name,0,0,D)
            if '__archive__' in res:
                reason=res['__archive__']
                print('ARCH',name,reason)
                D['log'].append([now,name,src,by,'Lưu trữ',reason]); n+=1
                if digest: seen_hashes.add(digest)
                os.makedirs(os.path.join(inbox,'archive'),exist_ok=True)
                shutil.move(f,os.path.join(inbox,'archive',name))
                if os.path.exists(mp): shutil.move(mp,os.path.join(inbox,'archive',name+'.meta.json'))
                continue
            for k,rows in res.items(): put(D,k,rows)
            kind=', '.join(dict.fromkeys(KN.get(k,k) for k in res)); summ='; '.join(f'{len(v)} dòng {KN.get(k,k)}' for k,v in res.items())
            D['log'].append([now,name,src,by,kind,summ]); n+=1
            if digest: seen_hashes.add(digest)
            print('OK ',name,{k:len(v) for k,v in res.items()})
            os.makedirs(os.path.join(inbox,'processed'),exist_ok=True)
            shutil.move(f,os.path.join(inbox,'processed',name))
            if os.path.exists(mp): shutil.move(mp,os.path.join(inbox,'processed',name+'.meta.json'))
        except Exception as e:
            print('LỖI',name,e); D['log'].append([now,name,src,by,'Lỗi','Không đọc được: '+str(e)]); n+=1
            if digest: seen_hashes.add(digest)
            os.makedirs(os.path.join(inbox,'failed'),exist_ok=True); shutil.move(f,os.path.join(inbox,'failed',name))
            if os.path.exists(mp): shutil.move(mp,os.path.join(inbox,'failed',name+'.meta.json'))
    D['log']=D['log'][-500:]
    if n: json.dump(D,open(dj,'w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
    print('Đã xử lý',n,'file')
if __name__=='__main__': main()
