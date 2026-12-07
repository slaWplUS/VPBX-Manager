"""Printable history summary; no UI or network dependencies."""
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from io import BytesIO
from tempfile import NamedTemporaryFile
from xml.sax.saxutils import escape
from core.history_stats import summarize_calls

LABELS = [('placed', 'Wychodzące', '#16834a'), ('received', 'Przychodzące', '#2563b9'),
          ('missed', 'Nieodebrane', '#b73333')]


def export_history_pdf(path, records, date_range, target_user, category, query):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    from reportlab.graphics.shapes import Drawing, Rect, String, Line

    font = 'VPBXFreeSans'
    if font not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font, str(Path(__file__).resolve().parents[1] / 'assets/fonts/FreeSans.ttf')))
    stats = summarize_calls(records, date_range)
    style = ParagraphStyle('body', fontName=font, fontSize=10, leading=14, spaceAfter=7)
    heading = ParagraphStyle('heading', parent=style, fontSize=16, leading=20, spaceBefore=10, spaceAfter=10)
    small = ParagraphStyle('small', parent=style, fontSize=8, leading=11)
    def para(text, chosen=style):
        return Paragraph(escape(str(text)).replace('\n', '<br/>'), chosen)
    def label(drawing, x, y, text, size=9, anchor='start', color='#243247'):
        drawing.add(String(x, y, str(text), fontName=font, fontSize=size, textAnchor=anchor, fillColor=colors.HexColor(color)))
    width = A4[0] - 80
    stream = BytesIO()
    document = SimpleDocTemplate(stream, pagesize=A4, leftMargin=40, rightMargin=40,
                                 topMargin=35, bottomMargin=40, title='Historia połączeń - VPBX', author='VPBX Manager')
    generated = datetime.now(ZoneInfo('Europe/Warsaw')).strftime('%Y-%m-%d %H:%M:%S')
    story = [para('Historia połączeń', heading), para(f'Zarządzany numer: {target_user}'),
             para(f'Pobrany zakres dat: {date_range[0]} - {date_range[1]}' if date_range else 'Zakres dat pobrania: nieznany'),
             para(f'Filtr rodzaju: {category}\nWyszukiwanie numeru lub nazwy: {query or "brak"}'),
             para(f'Wygenerowano: {generated} (Europe/Warsaw)', small)]
    counts = [['Wszystkie'] + [title for _, title, _ in LABELS],
              [stats['total']] + [stats['counts'][key] for key, _, _ in LABELS]]
    summary = Table(counts, colWidths=[width / 4] * 4)
    summary.setStyle(TableStyle([('FONTNAME',(0,0),(-1,-1),font), ('FONTSIZE',(0,0),(-1,0),10),
        ('FONTSIZE',(0,1),(-1,1),20), ('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#edf2f7')),
        ('TOPPADDING',(0,0),(-1,-1),10), ('BOTTOMPADDING',(0,0),(-1,-1),10)]))
    story += [Spacer(1,8), summary, Spacer(1,10)]
    story.append(para('Połączenia w czasie', heading))
    step = stats['step']
    story.append(para('Dziennie.' if step == 1 else f'Przedziały co {step} dni; ostatni może być krótszy.', small))
    bins = stats['bins']
    drawing = Drawing(width,180)
    left, right, bottom, top = 35, width-10, 30, 160
    peak = max([row['total'] for row in bins] + [1]); tick = max(1,(peak+3)//4); maximum=tick*4
    for i in range(5):
        y=bottom+(top-bottom)*i/4
        drawing.add(Line(left,y,right,y,strokeColor=colors.HexColor('#d9e0e7'),strokeWidth=0.5))
        label(drawing,left-7,y-3,i*tick,anchor='end')
    for index, row in enumerate(bins):
        cell=(right-left)/len(bins); x=left+index*cell; h=(top-bottom)*row['total']/maximum
        if h:
            drawing.add(Rect(x+1,bottom,cell-2,h,fillColor=colors.HexColor('#2563b9'),strokeColor=None))
        if len(bins)<=15:
            label(drawing,x+cell/2,bottom+h+5,row['total'],size=8,anchor='middle')
        if index % max(1,(len(bins)+5)//6)==0:
            label(drawing,x+cell/2,15,row['start'][5:],size=8,anchor='middle')
    if not records or stats['undated']==stats['total']:
        label(drawing,width/2,95,'Brak połączeń z poprawną datą',anchor='middle')
    story += [drawing, para('Oś pozioma: data początku przedziału. Oś pionowa: liczba połączeń.',small)]
    story.append(para('Rodzaje połączeń',heading))
    distribution=Drawing(width,105)
    highest=max(list(stats['counts'].values())+[1])
    for index,(kind,title,color) in enumerate(LABELS):
        y=85-index*33; value=stats['counts'][kind]; bar=(width-235)*value/highest
        label(distribution,0,y,title)
        if value:
            distribution.add(Rect(115,y-3,bar,14,fillColor=colors.HexColor(color),strokeColor=None))
        percent=f'{100*value/stats["total"]:.1f}%' if stats['total'] else '-'
        label(distribution,125+bar,y,f'{value} ({percent})')
    story.append(distribution)
    story.append(para(f'Raport obejmuje wszystkie {stats["total"]} pobrane rekordy pasujące do filtrów, niezależnie od strony tabeli. '
                      f'Bez poprawnej daty: {stats["undated"]}; są uwzględnione w licznikach, lecz pominięte na osi czasu. '
                      'API może ograniczać historię. Zero oznacza brak rekordów w pobranych danych.',small))
    if bins:
        story += [PageBreak(),para('Dane wykresu w czasie',heading),
                  para(f'Zakres osi: {stats["start"]} - {stats["end"]}. Filtry zgodne z pierwszą stroną.',small)]
        rows=[['Od','Do','Razem','Wychodzące','Przychodzące','Nieodebrane']]
        rows += [[b['start'],b['end'],b['total']] + [b['counts'][k] for k,_,_ in LABELS] for b in bins]
        table=Table(rows,repeatRows=1,colWidths=[85,85,45,100,100,width-415])
        table.setStyle(TableStyle([('FONTNAME',(0,0),(-1,-1),font),('FONTSIZE',(0,0),(-1,-1),9),
            ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#edf2f7')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f5f7fa')]),
            ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('ALIGN',(2,1),(-1,-1),'RIGHT')]))
        story.append(table)
    def footer(canvas, doc):
        canvas.setFont(font,8); canvas.setFillColor(colors.HexColor('#526176'))
        canvas.drawString(40,22,'VPBX Manager | Historia połączeń | Europe/Warsaw')
        canvas.drawRightString(A4[0]-40,22,f'Strona {doc.page}')
    document.build(story,onFirstPage=footer,onLaterPages=footer)
    destination=Path(path)
    temporary=None
    try:
        with NamedTemporaryFile(dir=destination.parent,suffix='.pdf',delete=False) as file:
            temporary=Path(file.name); file.write(stream.getvalue())
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return stats
