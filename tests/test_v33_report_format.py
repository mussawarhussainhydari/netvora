"""v1.5.12.50: proper styled Excel table + PDF table grid reports."""
import io, json, pathlib, subprocess, zipfile
import openpyxl
R = pathlib.Path(__file__).resolve().parent.parent

entries = []
for nvr, total, live in [("NVR 1", 64, 51), ("NVR 2", 64, 41), ("NVR 3", 57, 39),
                         ("NVR 4", 48, 31), ("NVR 5", 64, 57)]:
    chans = list(range(1, total + 1))
    if nvr == "NVR 4":  # gaps: D27,D28,D30,D35... missing = empty channels
        chans = [i for i in range(1, 62) if i not in (27, 28, 30, 35, 49, 51, 54, 55, 56, 57, 58, 59, 60)]
    for pos, i in enumerate(chans, 1):
        st = "Live" if pos <= live else "Offline"
        entries.append(dict(nvr=nvr, channel=f"D{i}", status=st,
                            ip=f"192.168.1.{i}", name=f"Camera {i:02d}",
                            model="DS-2CD1123G0E-I" if st == "Live" else "",
                            serial=f"SER{nvr[-1]}{i:04d}" if st == "Live" else ""))
# one duplicate serial across NVRs
entries[0].update(status="Live", serial="DUPSER1")
entries[64].update(status="Live", serial="DUPSER1")
entries[1].update(serial="DS-2CD1021G0E-I/ECO20201008AAWRE92050976")  # 40-char serial must fit

js = """
const fs=require('fs');const a=require('./nvr_compare.js');
const entries=JSON.parse(fs.readFileSync('/tmp/v33_entries.json','utf8'));
const cmp=a.compare(entries,[],{scanDone:false});
fs.writeFileSync('/tmp/v33.xlsx',a.buildTotalReportXlsx([],entries,cmp,{site:'Nv',date:'2026-12-20'}));
const perNvr={};let live=0,off=0;
entries.forEach(e=>{const g=perNvr[e.nvr]=perNvr[e.nvr]||{total:0,live:0,offline:0};
 g.total++;if(e.status==='Live'){g.live++;live++}else{g.offline++;off++}});
const sum={total:entries.length,live,offline:off,perNvr,duplicate:cmp.totals.duplicate,
 sameIp:cmp.totals.sameIp,nvrCount:5};
fs.writeFileSync('/tmp/v33.pdf',a.buildSitePdfData('Nv',{entries,savedAt:'2026-12-20'},sum));
console.log(JSON.stringify({totals:cmp.totals,sum}));
"""
pathlib.Path('/tmp/v33_entries.json').write_text(json.dumps(entries))
out = subprocess.run(['node', '-e', js], cwd=R, capture_output=True, text=True)
assert out.returncode == 0, out.stderr
info = json.loads(out.stdout)
assert info['sum']['total'] == 297 and info['sum']['live'] == 219 and info['sum']['offline'] == 78, info

# --- Excel: sheets, styles, widths, freeze, filter, totals, Live counted ---
wb = openpyxl.load_workbook('/tmp/v33.xlsx')
assert wb.sheetnames == ['Summary', 'IDF Locations', 'NVR 1', 'NVR 2', 'NVR 3', 'NVR 4', 'NVR 5',
                         'Offline', 'Empty Channels', 'Duplicate-IP Changed'], wb.sheetnames
z = zipfile.ZipFile('/tmp/v33.xlsx')
assert 'xl/styles.xml' in z.namelist()
ws = wb['Summary']
assert ws['A1'].value.startswith('AinV Solution') and ws['A1'].font.bold and ws['A1'].font.sz == 16
assert 'Channels: 320' in ws['A2'].value and 'Added: 297' in ws['A2'].value and 'Live: 219' in ws['A2'].value and 'Empty: 23' in ws['A2'].value
assert ws.row_dimensions[1].height == 20 and ws.row_dimensions[2].height == 15
assert {str(r) for r in ws.merged_cells.ranges} >= {'A1:P1', 'A2:P2'}, ws.merged_cells.ranges
hdr = ws['A3']
assert hdr.value == 'NVR' and hdr.font.bold and hdr.font.color.rgb == 'FFFFFFFF'
assert hdr.fill.fgColor.rgb == 'FF0B6B4F' and hdr.border.left.style == 'thin'
assert ws.freeze_panes == 'A4' and ws.auto_filter.ref.startswith('A3:')
total_row = [c.value for c in ws[ws.max_row]]
assert total_row[0] == 'Total' and total_row[6] == 320 and total_row[7] == 297 and total_row[8] == 219 and total_row[9] == 78 and total_row[10] == 23, total_row
n1 = wb['NVR 1']
assert n1['A1'].value == 'NVR 1 — Cameras'
assert n1.freeze_panes == 'A4' and n1.auto_filter.ref == f'A3:G{n1.max_row}'
assert {str(r) for r in n1.merged_cells.ranges} >= {'A1:G1', 'A2:G2'}
assert n1.column_dimensions['F'].width >= 46, n1.column_dimensions['F'].width  # serial fits inside shading
assert n1.column_dimensions['D'].width <= 16, n1.column_dimensions['D'].width  # auto-adjust: short names, narrow column
# empty/N/A summary columns auto-shrink; missing data is plain N/A
for col in 'BCDEF':  # Brand/Model/Serial/Firmware/IP all N/A
    assert ws.column_dimensions[col].width <= 16, (col, ws.column_dimensions[col].width)
summary_text = ' '.join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
assert 'N/A' in summary_text and 'Not available' not in summary_text, summary_text
assert ws.row_dimensions[3].height == 26 and ws.row_dimensions[4].height == 15  # compact rows
assert list(n1.merged_cells.ranges), 'title merge missing'
live_cell = next(c for row in n1.iter_rows(min_row=4) for c in row if c.value == 'Live')
off_cell = next(c for row in n1.iter_rows(min_row=4) for c in row if c.value == 'Offline')
assert live_cell.font.color.rgb == 'FF137333' and off_cell.font.color.rgb == 'FFB3261E'
assert live_cell.fill.fgColor.rgb == 'FFBBF7D0' and off_cell.fill.fgColor.rgb == 'FFFECACA'
# full-row colour + Empty rows for missing channel numbers (D35 example)
n4 = wb['NVR 4']
rows4 = {c[0].value: c for c in n4.iter_rows(min_row=4)}
assert rows4['D34'][1].value == 'Live' and rows4['D35'][1].value == 'Empty' and rows4['D36'][1].value in ('Live', 'Offline')
assert rows4['D35'][1].fill.fgColor.rgb == 'FFFDE68A' and rows4['D35'][3].fill.fgColor.rgb == 'FFFEF3C7'
assert rows4['D1'][3].fill.fgColor.rgb == 'FFDCFCE7'  # live row green across
assert 'Channels: 64' in n4['A2'].value and 'Added: 48' in n4['A2'].value and 'Empty: 16' in n4['A2'].value
assert wb['NVR 3'].max_row == 3 + 64 + 1  # 57 added + 7 empty rows
assert wb['Empty Channels'].max_row == 3 + 23 + 1
assert n1.cell(row=n1.max_row, column=1).value == 'Total'
assert wb['Offline'].max_row == 3 + 78 + 1  # title/info/header + 78 + total
dup_text = ' '.join(str(c.value) for row in wb['Duplicate-IP Changed'].iter_rows() for c in row if c.value)
assert 'DUPSER1' in dup_text, dup_text

# --- PDF: landscape, many pages, header repeated, page numbers, sections ---
pdf = pathlib.Path('/tmp/v33.pdf').read_bytes()
assert pdf.startswith(b'%PDF-1.4')
text = subprocess.run(['pdftotext', '-layout', '/tmp/v33.pdf', '-'],
                      capture_output=True, text=True).stdout
pages = subprocess.run(['pdfinfo', '/tmp/v33.pdf'], capture_output=True, text=True).stdout
assert '842 x 595' in pages, pages
n_pages = int([l for l in pages.splitlines() if l.startswith('Pages')][0].split(':')[1])
assert n_pages >= 15, n_pages
for needle in ['AinV Solution Site Report', 'Summary by NVR', 'NVR 1 - Cameras', 'NVR 5 - Cameras',
               'Offline Cameras', 'Serial Number', 'Page 1 of', f'Page {n_pages} of {n_pages}',
               'Channels: 320', 'Added: 297', 'Live: 219', 'Offline: 78', 'Empty: 23', 'Empty Channels', 'D35']:
    assert needle in text, needle
assert text.count('Serial Number') >= 10, 'header row must repeat per page'
assert ' | ' not in text, 'old pipe copy-paste lines must be gone'
assert 'Not available' not in text

# --- 3 copies in sync + version ---
nvc = (R / 'nvr_compare.js').read_text().strip()
assert nvc in (R / 'net_tools.py').read_text()
java = (R / 'android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java').read_text()
for needle in ('buildSitePdfData', 'XLSX_STYLES', 'Summary by NVR'):
    assert needle in java and needle in nvc, needle
assert 'VERSION = "1.5.12.50"' in (R / 'app.py').read_text()
assert 'versionCode 312' in (R / 'android/app/build.gradle').read_text()
print('PASS test_v33_report_format: styled xlsx + pdf grid, 297/219/78,', n_pages, 'pdf pages')
