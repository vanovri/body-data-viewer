"""Create the single-page synthetic parser fixture. No real subject data."""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor

root=Path(__file__).resolve().parents[1]
text=(root/'examples'/'synthetic_report.txt').read_text(encoding='utf-8')
output=root/'output'/'pdf'/'synthetic_report.pdf';output.parent.mkdir(parents=True,exist_ok=True)
c=canvas.Canvas(str(output),pagesize=A4,invariant=1,pageCompression=1)
c.setTitle('Synthetic body composition teaching example');c.setAuthor('Synthetic example');c.setCreator('body-data-viewer fixture generator')
w,h=A4;c.setFillColor(HexColor('#F4F3ED'));c.rect(0,0,w,h,fill=1,stroke=0)
c.setFillColor(HexColor('#27554F'));c.setFont('Helvetica-Bold',9);c.drawString(44,h-44,'SYNTHETIC TEACHING DATA. NO PATIENT OR SCAN.')
c.setFillColor(HexColor('#26343C'));c.setFont('Helvetica',23);c.drawString(44,h-81,'Body composition example')
c.setFont('Helvetica',10);c.drawString(44,h-104,'A documented text template for local data extraction and validation.')
c.setStrokeColor(HexColor('#B6C5C0'));c.line(44,h-121,w-44,h-121)
y=h-146;c.setFont('Courier',9)
for line in text.splitlines():
    if line.startswith(('REPORT_SCHEMA:','PROVENANCE:','MASS_UNIT:','TOTAL_MASS_UNIT:','BMD_UNIT:','REGION_PARTITION:','FAT_PERCENT_BASIS:','TOTAL_REPORTED_MASS:')):
        c.drawString(44,y,line);y-=14
y-=17;c.setFont('Helvetica-Bold',11);c.drawString(44,y,'Seven disjoint regions. Trunk excludes pelvis.');y-=22
c.setFont('Courier-Bold',8.2);c.drawString(44,y,'Region       Fat%     Fat     Lean    BMC    BMD      Z');y-=17
c.setFont('Courier',9);c.drawString(44,y,'REGIONS_BEGIN');y-=20
section=text.split('REGIONS_BEGIN',1)[1].split('REGIONS_END',1)[0]
for line in section.splitlines():
    if line.strip():c.drawString(44,y,line);y-=20
c.drawString(44,y,'REGIONS_END');y-=28
c.setFont('Helvetica',9)
notes=['Mass columns are grams. Reported total mass is kilograms. BMD is g/cm2.',
       'Fat% uses fat / (fat + lean soft tissue). NA means not reported.',
       'Mass reconciliation tolerance is 0.5%. This checks table consistency only.',
       'Lean soft tissue is not a direct skeletal muscle measurement.',
       'BMC is a mass. BMD is an areal density. They are not interchangeable.',
       'The seven-region partition is invented for this template, not a vendor ROI map.']
for line in notes:c.drawString(44,y,line);y-=15
c.setFont('Helvetica-Bold',9);c.drawString(44,72,'No diagnosis, population classification or treatment advice.')
c.setFont('Helvetica',8);c.drawString(44,45,'BODY_DATA_V1 | Invented example | 1 / 1')
c.showPage();c.save();print(output)
