"""Actual-company PQ-11 browser acceptance with source-verified rendered values."""
import argparse
import csv
from decimal import Decimal as D,ROUND_HALF_UP
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright,expect


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8531')
    parser.add_argument('--theme',choices=['light','dark'],default='light')
    parser.add_argument('--evidence',type=Path,default=Path('data/logs/pq11/independent.json'))
    parser.add_argument('--output',type=Path,default=Path('data/logs/pq11/browser'))
    parser.add_argument('--screenshots',type=Path,default=Path('docs/evidence/pq11'))
    args=parser.parse_args();assert urlparse(args.url).hostname in ('localhost','127.0.0.1')
    args.output.mkdir(parents=True,exist_ok=True);args.screenshots.mkdir(parents=True,exist_ok=True)
    evidence=json.loads(args.evidence.read_text(encoding='utf-8'))['selections'];checks={};errors=[]
    money=lambda v:f"INR {D(v).quantize(D('.01'),rounding=ROUND_HALF_UP):,.2f}"
    pct=lambda v:'Undefined' if v is None else f'{D(str(v)):.2f}%'

    def ready(page):
        expect(page.get_by_test_id('stException')).to_have_count(0)
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(3,timeout=180000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=180000)
        page.wait_for_function("()=>[...document.querySelectorAll('[data-testid=stPlotlyChart]')].every(n=>n.querySelector('.js-plotly-plot')?.data?.length)",timeout=60000)

    def enter(page):
        page.add_init_script("window.showSaveFilePicker=async()=>{throw new Error('Use automated CSV download fallback')}")
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.goto(args.url,timeout=60000)
        link=page.get_by_role('link',name='Profit & Loss and Expenses',exact=True)
        expect(link).to_be_attached(timeout=60000)
        if page.viewport_size['width']<600:page.get_by_test_id('stExpandSidebarButton').click()
        link.click()
        if page.viewport_size['width']<600 and page.get_by_test_id('stSidebarCollapseButton').is_visible():
            page.get_by_test_id('stSidebarCollapseButton').get_by_role('button').click()
        page.wait_for_function("()=>document.querySelector('input[type=password]')||document.querySelector('[data-testid=stMetricValue]')||document.querySelector('[data-testid=stAlert]')",timeout=180000)
        field=page.get_by_label('Company access token',exact=True)
        if field.count():field.fill(Path('data/remediation/owner_token.txt').read_text().strip());field.press('Enter')
        ready(page)

    def select(page,label,case):
        box=page.get_by_label('Reporting month',exact=True)
        box.click();box.fill(label);page.get_by_role('option',name=label,exact=True).click()
        t=evidence[case]['totals']
        expect(page.get_by_test_id('stMetricValue').nth(0)).to_have_text(money(t['revenue']),timeout=120000)
        ready(page)

    def values(page,case):
        p=evidence[case];t=p['totals']
        expected=[money(t['revenue']),money(t['expenses']),money(t['profit']),pct(t['margin_pct'])]
        assert page.get_by_test_id('stMetricValue').all_text_contents()==expected
        specs=page.get_by_test_id('stPlotlyChart').evaluate_all('''nodes=>nodes.map(n=>{
            const p=n.querySelector('.js-plotly-plot');const rect=n.getBoundingClientRect();
            const clipped=[...n.querySelectorAll('.ytick text,.xtick text')].filter(e=>{
              const r=e.getBoundingClientRect();return r.width>0&&(r.left<rect.left-2||r.right>rect.right+2);
            }).map(e=>e.textContent);
            return {clipped,traces:p.data.map(t=>({x:Array.from(t.x),y:Array.from(t.y),customdata:t.customdata,hovertemplate:t.hovertemplate}))};
        })''')
        for i,key in enumerate(('revenue','expenses','profit')):
            assert specs[0]['traces'][i]['y']==[float(r[key]) for r in p['trend']]
        for i,key in [(1,'categories'),(2,'top_vendors')]:
            assert specs[i]['traces'][0]['x']==[float(r['amount']) for r in p[key]]
            assert [D(str(v[1].replace('INR ','').replace(',',''))) for v in specs[i]['traces'][0]['customdata']]==[D(r['amount']) for r in p[key]]
            name='account_name' if key=='categories' else 'vendor_name'
            assert [v[0] for v in specs[i]['traces'][0]['customdata']]==[r[name] for r in p[key]]
            assert [v[2] for v in specs[i]['traces'][0]['customdata']]==[pct(r['share_pct']) for r in p[key]]
            assert [v[3] for v in specs[i]['traces'][0]['customdata']]==[r['rank'] for r in p[key]]
        labels=page.get_by_test_id('stPlotlyChart').nth(1).evaluate('''n=>{
            const chart=n.getBoundingClientRect();
            return [...n.querySelectorAll('.bartext')].map(e=>{
                const r=e.getBoundingClientRect();return {text:e.textContent,
                    left:r.left,right:r.right,top:r.top,bottom:r.bottom,
                    visible:r.width>0&&r.height>0&&getComputedStyle(e).opacity!=='0',
                    clipped:r.left<chart.left-2||r.right>chart.right+2||r.top<chart.top-2||r.bottom>chart.bottom+2,
                    color:getComputedStyle(e).fill};
            });
        }''')
        expected_labels=[]
        for row in p['categories']:
            amount=D(row['amount'])
            scale,suffix=next(((D(scale),suffix) for scale,suffix in [(10**9,'B'),(10**6,'M'),(10**3,'K')] if abs(amount)>=scale),(D(1),''))
            value=f'{amount/scale:.2f}'
            if suffix not in ('B','M'):value=value.rstrip('0').rstrip('.')
            expected_labels.append('₹'+value+suffix)
        assert [r['text'] for r in labels]==expected_labels,(labels,expected_labels)
        assert all(r['visible'] and not r['clipped'] for r in labels),labels
        for i,a in enumerate(labels):
            for b in labels[i+1:]:
                assert a['right']<=b['left'] or b['right']<=a['left'] or a['bottom']<=b['top'] or b['bottom']<=a['top'],(a,b)
        assert all(not s['clipped'] for s in specs),specs
        tick_rects=page.get_by_test_id('stPlotlyChart').nth(0).locator('.xtick text').evaluate_all('ns=>ns.map(n=>{const r=n.getBoundingClientRect();return {left:r.left,right:r.right}})')
        assert all(a['right']<=b['left'] for a,b in zip(tick_rects,tick_rects[1:])),tick_rects
        assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
        assert not page.get_by_test_id('stMetricValue').evaluate_all('ns=>ns.some(n=>n.scrollWidth>n.clientWidth+2)')
        body=page.locator('body').inner_text()
        assert 'EMP-' not in body and 'README headline tie-out: BLOCKED' not in body
        expect(page.get_by_role('heading',name='Financial reconciliation',exact=True)).to_have_count(1)
        for finding in p['findings']:assert finding in body
        background=page.get_by_test_id('stApp').evaluate('e=>getComputedStyle(e).backgroundColor')
        assert background==('rgb(14, 17, 23)' if args.theme=='dark' else 'rgb(245, 246, 248)'),background
        def luminance(color):
            rgb=[int(v)/255 for v in re.findall(r'\d+',color)[:3]]
            linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
            return sum(v*w for v,w in zip(linear,(.2126,.7152,.0722)))
        contrasts=[]
        for label in labels:
            light,dark=sorted((luminance(label['color']),luminance(background)),reverse=True)
            contrasts.append((light+.05)/(dark+.05))
        assert min(contrasts)>=4.5,contrasts
        return dict(kpis=expected,charts=specs,category_labels=labels,label_minimum_contrast=min(contrasts),overflow=False,individual_identifiers=False,theme=args.theme,background=background)

    def download_table(page,table,name):
        table.hover(position=dict(x=20,y=20))
        button=table.get_by_role('button',name='Download as CSV');button.scroll_into_view_if_needed();button.hover()
        with page.expect_download() as pending:button.click()
        path=args.output/name;pending.value.save_as(str(path))
        with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

    def table_values(page,case):
        p=evidence[case]
        actual=download_table(page,page.get_by_test_id('stDataFrame').nth(0),case+'_pnl.csv')
        expected=[dict(zip(['Financial line','Value'],[r['line'],pct(r['value']) if r['unit']=='%' else money(r['value'])])) for r in p['pnl']]
        assert actual==expected,(actual,expected)
        reconciliation=download_table(page,page.get_by_test_id('stDataFrame').last,case+'_reconciliation.csv')
        expected_tie=[{'Metric':r['metric'],'Period':r['period'],'Calculated (INR)':money(r['calculated']),
            'Headline reference':'Not supplied','Absolute difference':'Not evaluable','Status':r['status']} for r in p['tie_out']]
        assert reconciliation==expected_tie,(reconciliation,expected_tie)
        assert all(r['Status']=='BLOCKED' for r in reconciliation)
        return actual

    def capture(page,name,width):
        page.set_viewport_size(dict(width=width,height=1000 if width>500 else 844));page.wait_for_timeout(400)
        height=page.get_by_test_id('stMain').evaluate('e=>e.scrollHeight')+80
        page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(600)
        page.get_by_test_id('stMain').evaluate('e=>e.scrollTop=0')
        page.screenshot(path=str(args.screenshots/name),full_page=True)
        page.set_viewport_size(dict(width=width,height=1000 if width>500 else 844))

    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,channel='chrome')
        desktop=browser.new_page(viewport=dict(width=1440,height=1000));enter(desktop)
        checks['desktop_september']=values(desktop,'2026-09');checks['september_pnl']=table_values(desktop,'2026-09')
        capture(desktop,'profit_loss_desktop.png',1440)
        for label,case in [('Apr 2025','2025-04'),('Mar 2026','2026-03'),('Apr 2026','2026-04'),('All available months','all')]:
            select(desktop,label,case);checks[case]=values(desktop,case);checks[case+'_pnl']=table_values(desktop,case)
        capture(desktop,'profit_loss_all_months.png',1440)
        # Actual download preserves blank reference/difference and BLOCKED.
        with desktop.expect_download() as pending:desktop.get_by_role('button',name='Download financial tie-out',exact=True).click()
        path=args.output/'downloaded_tie_out.csv';pending.value.save_as(str(path))
        with path.open(encoding='utf-8',newline='') as f:ties=list(csv.DictReader(f))
        assert len(ties)==4 and all(r['status']=='BLOCKED' and r['reference']=='' and r['absolute_difference']=='' for r in ties)
        checks['tie_out_download']=ties
        for i,h in enumerate(evidence['all']['hypotheses'],1):
            desktop.get_by_text(f"{i}. {h['cause']}",exact=True).click()
            expect(desktop.get_by_text(h['support'],exact=False)).to_be_visible()
        checks['hypotheses_opened']=3
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile)
        checks['mobile_september']=values(mobile,'2026-09');checks['mobile_pnl']=table_values(mobile,'2026-09')
        capture(mobile,'profit_loss_mobile.png',390)
        select(mobile,'Apr 2026','2026-04');checks['mobile_april2026']=values(mobile,'2026-04')
        checks['mobile_april_pnl']=table_values(mobile,'2026-04')
        desktop.close();mobile.close();browser.close()
    checks['browser_errors']=errors;assert not errors
    (args.output/'checks.json').write_text(json.dumps(dict(passed=True,checks=checks),indent=2),encoding='utf-8')
    print(json.dumps(dict(passed=True,scenarios=list(checks),browser_errors=errors)))


if __name__=='__main__':main()
