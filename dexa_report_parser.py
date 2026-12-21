"""Strict local parser for the documented BODY_DATA_V1 educational template.

This is not an OCR service, vendor-report adapter or clinical interpretation tool.
"""
import argparse,json,re,zlib
from decimal import Decimal,InvalidOperation
from pathlib import Path

REGIONS=('head','left_arm','right_arm','trunk','pelvis','left_leg','right_leg')
FIELDS={'id','fat_pct','fat_kg','lean_soft_kg','bmc_kg','bmd_g_cm2','z_score','total_kg'}

def number(value,name,minimum=0,maximum=400,optional=False):
    if value is None and optional:return None
    if isinstance(value,bool) or not isinstance(value,(int,float,Decimal,str)):raise ValueError(f'{name}: numeric value required')
    try:n=Decimal(str(value))
    except InvalidOperation as exc:raise ValueError(f'{name}: invalid number') from exc
    if not n.is_finite() or not minimum<=n<=maximum:raise ValueError(f'{name}: outside supported numeric range')
    return n

def comparison(left,right):
    scale=max(left,right)
    return dict(left_lean_kg=float(left),right_lean_kg=float(right),difference_kg=float(right-left),
                difference_percent_of_larger=float((right-left)/scale*100) if scale else None,
                min_max_percent=float(min(left,right)/scale*100) if scale else None)

def validate_payload(data):
    if not isinstance(data,dict):raise ValueError('Object required')
    allowed={'schema_version','provenance','units','region_partition','fat_percent_basis','reported_total_mass_kg','regions','summary','validation'}
    if set(data)-allowed:raise ValueError('Unknown top-level field')
    if type(data.get('schema_version')) is not int or data['schema_version']!=1:raise ValueError('Unsupported schema version')
    if data.get('units')!={'mass':'kg','bmd':'g/cm2'}:raise ValueError('Canonical units must be kg and g/cm2')
    if data.get('region_partition')!='disjoint_7':raise ValueError('Seven disjoint regions required; trunk must exclude pelvis')
    if data.get('fat_percent_basis') not in ('soft_tissue','region_total'):raise ValueError('Explicit fat-percent basis required')
    if not isinstance(data.get('provenance'),dict) or data['provenance'].get('kind') not in ('synthetic','local_import'):raise ValueError('Explicit provenance required')
    def numeric(value,name,lo=0,hi=400,optional=False):
        if value is not None and (isinstance(value,bool) or not isinstance(value,(int,float,Decimal))):raise ValueError(name+': JSON number required')
        return number(value,name,lo,hi,optional)
    reported=numeric(data.get('reported_total_mass_kg'),'reported total',Decimal('.001'))
    if not isinstance(data.get('regions'),list) or len(data['regions'])!=7:raise ValueError('Exactly seven region rows required')
    rows={};totals=[Decimal(0)]*3;lean={}
    for row in data['regions']:
        if not isinstance(row,dict) or set(row)-FIELDS:raise ValueError('Unknown region field')
        key=row.get('id')
        if key not in REGIONS or key in rows:raise ValueError('Unknown or duplicate region')
        masses=[numeric(row.get(k),key+' '+k) for k in ('fat_kg','lean_soft_kg','bmc_kg')]
        total=sum(masses)
        if total<=0 or total>400:raise ValueError('Region total must be positive and bounded')
        fat=numeric(row.get('fat_pct'),key+' fat percent',0,100,True)
        bmd=numeric(row.get('bmd_g_cm2'),key+' BMD',Decimal('.001'),5,True)
        z=numeric(row.get('z_score'),key+' Z score',-10,10,True)
        denominator=sum(masses[:2]) if data['fat_percent_basis']=='soft_tissue' else total
        if fat is not None:
            if not denominator:raise ValueError('Fat-percent basis has zero mass')
            if abs(fat-masses[0]/denominator*100)>Decimal('.2'):raise ValueError('Reported fat percent conflicts with declared basis')
        rows[key]=dict(id=key,fat_pct=float(fat) if fat is not None else None,fat_kg=float(masses[0]),
                       lean_soft_kg=float(masses[1]),bmc_kg=float(masses[2]),total_kg=float(total),
                       bmd_g_cm2=float(bmd) if bmd is not None else None,z_score=float(z) if z is not None else None)
        totals=[a+b for a,b in zip(totals,masses)];lean[key]=masses[1]
    computed=sum(totals);error=abs(computed-reported)/reported*100
    if error>Decimal('.5'):raise ValueError(f'Mass reconciliation failed: {error:.6f}% exceeds 0.5% tolerance')
    summary=dict(total_mass_kg=float(computed),reported_total_mass_kg=float(reported),mass_discrepancy_percent=float(error),
                 fat_kg=float(totals[0]),lean_soft_kg=float(totals[1]),bmc_kg=float(totals[2]),fat_mass_fraction_percent=float(totals[0]/computed*100),
                 arms=comparison(lean['left_arm'],lean['right_arm']),legs=comparison(lean['left_leg'],lean['right_leg']))
    return dict(schema_version=1,provenance={'kind':data['provenance']['kind']},units={'mass':'kg','bmd':'g/cm2'},region_partition='disjoint_7',
                fat_percent_basis=data['fat_percent_basis'],reported_total_mass_kg=float(reported),regions=[rows[k] for k in REGIONS],summary=summary,
                validation={'mass_tolerance_percent':.5,'fat_percent_tolerance_points':.2,'status':'pass','meaning':'Data consistency only; no clinical interpretation'})

def parse_text(text):
    if len(text)>2_000_000:raise ValueError('Text exceeds supported size')
    required=('REPORT_SCHEMA','PROVENANCE','MASS_UNIT','TOTAL_MASS_UNIT','BMD_UNIT','REGION_PARTITION','FAT_PERCENT_BASIS','TOTAL_REPORTED_MASS')
    meta={}
    for key in required:
        matches=re.findall(r'^\s*'+key+r'\s*:\s*([^\r\n]+?)\s*$',text,re.M)
        if len(matches)!=1:raise ValueError('Missing or duplicate metadata: '+key)
        meta[key]=matches[0]
    if meta['REPORT_SCHEMA']!='BODY_DATA_V1':raise ValueError('Unsupported report template; no vendor or OCR inference')
    if meta['MASS_UNIT'] not in ('g','kg') or meta['TOTAL_MASS_UNIT'] not in ('g','kg') or meta['BMD_UNIT']!='g/cm2':raise ValueError('Unsupported report units')
    if meta['REGION_PARTITION']!='DISJOINT_7':raise ValueError('Overlapping or unknown region partition')
    if meta['PROVENANCE'] not in ('SYNTHETIC','LOCAL_IMPORT'):raise ValueError('Unsupported provenance label')
    if meta['FAT_PERCENT_BASIS'] not in ('SOFT_TISSUE','REGION_TOTAL'):raise ValueError('Unknown fat-percent basis')
    if text.count('REGIONS_BEGIN')!=1 or text.count('REGIONS_END')!=1:raise ValueError('Exactly one bounded region table required')
    section=text.split('REGIONS_BEGIN',1)[1].split('REGIONS_END',1)[0]
    if 'REGIONS_END' not in text.split('REGIONS_BEGIN',1)[1]:raise ValueError('Region boundaries out of order')
    factor=Decimal('.001') if meta['MASS_UNIT']=='g' else Decimal(1);rows=[]
    row_pattern=re.compile(r'^(Head|Left Arm|Right Arm|Trunk|Pelvis|Left Leg|Right Leg)\s+(.+)$')
    def optional(value,name,lo,hi):return None if value=='NA' else number(value,name,lo,hi)
    for line in section.splitlines():
        if not line.strip():continue
        match=row_pattern.match(line.strip())
        if not match:raise ValueError('Unknown region row: '+line.strip()[:40])
        key=match.group(1).lower().replace(' ','_')
        values=match.group(2).split()
        if len(values)!=6:raise ValueError(f'{key}: each region needs six numeric/NA fields, got {len(values)}')
        masses=[number(v,key+' mass',0,400000)*factor for v in values[1:4]]
        rows.append(dict(id=key,fat_pct=optional(values[0],key+' fat',0,100),fat_kg=masses[0],lean_soft_kg=masses[1],bmc_kg=masses[2],
                         bmd_g_cm2=optional(values[4],key+' BMD',Decimal('.001'),5),z_score=optional(values[5],key+' Z',-10,10)))
    total=number(meta['TOTAL_REPORTED_MASS'],'total mass',Decimal('.001'),400000)*(Decimal('.001') if meta['TOTAL_MASS_UNIT']=='g' else 1)
    return validate_payload(dict(schema_version=1,provenance={'kind':meta['PROVENANCE'].lower()},units={'mass':'kg','bmd':'g/cm2'},region_partition='disjoint_7',
                                 fat_percent_basis=meta['FAT_PERCENT_BASIS'].lower(),reported_total_mass_kg=total,regions=rows))

def read_pdf(path):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    if path.stat().st_size>5_000_000:raise ValueError('PDF exceeds 5 MB')
    with path.open('rb') as fh:
        if fh.read(5)!=b'%PDF-':raise ValueError('Expected a PDF file')
    try:
        reader=PdfReader(path)
        supported=not reader.is_encrypted and 1<=len(reader.pages)<=3
        text='\n'.join(page.extract_text(extraction_mode='layout') for page in reader.pages) if supported else ''
    except (PyPdfError,zlib.error,EOFError,RecursionError,AttributeError,NotImplementedError,TypeError) as exc:
        raise ValueError('Invalid or corrupted PDF') from exc
    if not supported:raise ValueError('Only unencrypted 1-3-page template PDFs supported')
    if not text.strip():raise ValueError('No extractable text; OCR is not provided')
    return text

def main(argv=None):
    import sys
    p=argparse.ArgumentParser(description=__doc__);source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--text',type=Path);source.add_argument('--pdf',type=Path);source.add_argument('--json',type=Path)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args(argv)
    source_path=a.json or a.pdf or a.text
    if source_path.resolve()==a.out.resolve() or (a.out.exists() and a.out.samefile(source_path)):p.error('Output must differ from the source')
    try:
        if a.json:result=validate_payload(json.loads(a.json.read_text(encoding='utf-8'),parse_float=Decimal))
        else:result=parse_text(read_pdf(a.pdf) if a.pdf else a.text.read_text(encoding='utf-8'))
    except (ValueError,OSError,UnicodeError,InvalidOperation) as exc:
        print(f'error: {exc}',file=sys.stderr);return 1
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result['summary'],indent=2));return 0

if __name__=='__main__':
    raise SystemExit(main())
