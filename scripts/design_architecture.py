"""Generate the one-page architecture as a compact vector diagram, stdlib only."""
from pathlib import Path
import json


def build_pdf(root):
    root = Path(root)
    commands=[]
    ink=(.086,.216,.184)
    green=(.09,.376,.263)
    muted=(.28,.39,.33)
    pale=(.86,.92,.86)
    lime=(.85,.94,.47)
    white=(1,1,1)
    def color(rgb):
        return " ".join(f"{v:.3f}" for v in rgb)
    def rect(x,y,w,h,fill):
        commands.append(f"{color(fill)} rg {x} {y} {w} {h} re f")
    def line(x,y,x2,y2,fill=muted,width=1):
        commands.append(f"{color(fill)} RG {width} w {x} {y} m {x2} {y2} l S")
    def label(x,y,value,size=10,bold=False,fill=ink):
        escaped=value.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
        commands.append(f"BT /{'F2' if bold else 'F1'} {size} Tf {color(fill)} rg {x} {y} Td ({escaped}) Tj ET")
    def arrow(x,y,x2,y2):
        line(x,y,x2,y2,green,1.7)
        commands.append(f"{color(green)} rg {x2} {y2} m {x2-4} {y2+7} l {x2+4} {y2+7} l h f")
    rect(0,0,595,842,(.95,.965,.95))
    rect(40,779,8,28,green)
    label(60,780,"LEDGER",32,True)
    label(40,746,"Negotiation with a hard economic boundary",17,True)
    label(40,724,"AgentX Challenge 2  /  official JSON interface  /  INR rupees",10,fill=muted)
    team_file=root/'submission/team_details.json'
    if team_file.exists():
        team=json.loads(team_file.read_text(encoding='utf-8'))
        label(40,701,f"{team['team_name']}  |  {team['team_id']}  |  {' & '.join(team['members'])}",9,fill=muted)
    line(40,692,555,692,muted,.8)

    rect(40,610,246,76,white)
    label(55,665,"BUYER MESSAGE",12,True)
    label(55,644,"request / counter: SKU, qty, unit price",10)
    label(55,626,"Untrusted prose; structured INR prices",9.5,fill=muted)
    rect(309,610,246,76,ink)
    label(324,665,"STORE AUTHORITY",12,True,white)
    label(324,644,"Catalogue + category policy",11,fill=white)
    label(324,626,"Cost, list, stock and economic limits",9.5,fill=(.76,.86,.79))
    arrow(163,610,163,586)
    arrow(432,610,432,586)
    rect(40,510,246,76,white)
    label(55,565,"VALIDATE BASKET / BID",12,True)
    label(55,544,"Known SKUs, quantities, complete bid",10)
    label(55,526,"_wanted / _bid  [agentx/official.py]",9.5,fill=muted)
    rect(309,510,246,76,pale)
    label(324,565,"COMPUTE UNIT FLOORS",12,True)
    label(324,544,"max(ceil(cost/(1-margin)),",10)
    label(324,527,"ceil(list*(1-discount)))",10)
    arrow(163,510,163,486)
    line(309,548,286,548,green,1.5)
    commands.append(f"{color(green)} rg 286 548 m 293 544 l 293 552 l h f")
    arrow(432,510,432,350)
    rect(40,376,246,110,white)
    label(55,465,"ADAPTIVE NEGOTIATION",11.5,True)
    label(55,444,"Bid progress; supported ceiling close",9.5)
    label(55,423,"Stalled quote close; legal quantities",10,True,green)
    label(55,405,"Normal: accept / walk by turn 10",10)
    label(55,389,"Competitive: reply to turn10 offer",9.5,True,(.64,.20,.17))
    arrow(163,376,163,350)
    rect(40,242,515,108,pale)
    rect(40,343,515,7,green)
    label(56,319,"CHECK THE PROPOSED ACTION",15,True)
    label(56,297,"_legal / _quote: each line stays between its floor and list; qty <= stock.",10)
    label(56,277,"Numeric finite prices. Whole positive quantities. No bundle cross-subsidy.",10)
    label(56,257,"_accept: the complete current bid, unchanged. Unsafe actions never settle.",10)
    arrow(298,242,298,218)
    rect(40,162,515,56,ink)
    label(55,196,"ORIGINAL HARNESS SETTLES THE EXACT QUOTE OR BID",11,True,white)
    label(55,178,"start(id) resets seller state; each official scenario has independent stock.",9.5,fill=white)
    label(40,137,"SOURCE AND REPRODUCTION",9.5,True,green)
    label(40,120,"Entry: official_seller.py  |  agentx/practical.py + agentx/official.py",9.5)
    label(40,104,"Settlement/checker: vendor/official/ps2-selling-to-machines/harness.py",9.5)
    label(40,88,"python scripts/check_submission.py  |  stdlib seller; no model API calls",9.5)
    line(40,74,555,74,muted,.7)
    label(40,57,"Competitive final-offer rejection can deadlock; hidden performance is unknown.",9,fill=muted)
    label(40,42,"Separate paise/SQLite shop: atomic settlement; not the official rupee protocol.",9,fill=muted)

    content=('\n'.join(commands)+'\n').encode('ascii')
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',
             b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
             b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>',
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',
             f'<< /Length {len(content)} >>\nstream\n'.encode()+content+b'endstream']
    data=bytearray(b'%PDF-1.4\n')
    offsets=[0]
    for n,obj in enumerate(objects,1):
        offsets.append(len(data))
        data.extend(f'{n} 0 obj\n'.encode()+obj+b'\nendobj\n')
    xref=len(data)
    data.extend(f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode())
    data.extend(''.join(f'{n:010d} 00000 n \n' for n in offsets[1:]).encode())
    data.extend(f'trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    (root/'submission/architecture.pdf').write_bytes(data)


if __name__=='__main__':
    build_pdf(Path(__file__).resolve().parents[1])
