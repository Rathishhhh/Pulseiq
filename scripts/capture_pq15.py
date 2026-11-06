"""Actual Streamlit navigation, responsive/theme and A4 PDF acceptance."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',default='http://127.0.0.1:8535')
    parser.add_argument('--theme',choices=['light','dark'],default='light')
    parser.add_argument('--skip-links',action='store_true')
    parser.add_argument('--print-only',action='store_true')
    parser.add_argument('--existing-pages-only',action='store_true')
    parser.add_argument('--period-print-only',action='store_true')
    parser.add_argument('--output',type=Path,default=Path('docs/evidence/pq15'))
    parser.add_argument('--product-dir',type=Path,default=Path('data/logs/pq15'))
    args=parser.parse_args()
    assert urlparse(args.url).hostname in ('127.0.0.1','localhost')
    out=args.output/args.theme;out.mkdir(parents=True,exist_ok=True)
    checks={};errors=[]
    def ready(page):
        expect(page.locator('.pq15-card')).to_have_count(8,timeout=240000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=240000)
        expect(page.get_by_test_id('stException')).to_have_count(0)

    def enter(page):
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.goto(args.url,timeout=60000)
        link=page.get_by_role('link',name='Executive Company Health',exact=True)
        expect(link).to_be_attached(timeout=60000)
        if page.viewport_size['width']<600:page.get_by_test_id('stExpandSidebarButton').click()
        link.click()
        if page.viewport_size['width']<600 and page.get_by_test_id('stSidebarCollapseButton').is_visible():
            page.get_by_test_id('stSidebarCollapseButton').get_by_role('button').click()
        ready(page)

    def select(page,value):
        field=page.get_by_role('combobox',name='Executive reporting month',exact=True)
        field.click();field.fill(value);page.get_by_role('option',name=value,exact=True).click()
        page.wait_for_timeout(300);ready(page)

    def check(page,month):
        source=json.loads((args.product_dir/f'product_{month}.json').read_text())
        assert {c['metric'] for c in source['cards'] if c.get('department_performance')}=={'M05','M13','M22','M09'},'Run the current independent verifier before capture'
        actual=page.locator('.pq15-value').all_text_contents()
        expected=[]
        for c in source['cards']:
            v=None if c['value'] is None else Decimal(c['value'])
            expected.append('Unavailable' if v is None else f'INR {v:,.2f}' if c['unit']=='INR' else f'{v:,.0f}' if c['unit']=='count' else f'{v:.2f}%')
        assert actual==expected,(actual,expected)
        rendered_trends=page.locator('.pq15-trend').all_text_contents()
        for actual_trend,card in zip(rendered_trends,source['cards']):
            assert 'Trend' in actual_trend,(card['metric'],actual_trend)
            if card['trend']['delta'] is None:
                assert 'Unavailable' in actual_trend and card['trend']['text'].removeprefix('MoM unavailable: ') in actual_trend
            else:
                assert card['trend']['text'].split(' MoM')[0] in actual_trend and card['trend']['interpretation'] in actual_trend
                indicator='▲' if Decimal(card['trend']['delta'])>0 else '▼' if Decimal(card['trend']['delta'])<0 else '↔'
                assert indicator in actual_trend
        assert page.locator('.pq15-status').count()==8
        assert all('Status' in t and 'Company status' not in t for t in page.locator('.pq15-status').all_text_contents())
        assert 'Neutral · Unscored' not in page.locator('.st-key-pq15_report').inner_text()
        department_checks={}
        for card in source['cards']:
            element=page.locator('[data-metric="'+card['metric']+'"]')
            assert element.locator('section[data-category]').evaluate_all('ns=>ns.map(n=>n.dataset.category)')==['value','target','trend','status']
            for key in ('value','target','trend','status'):
                expect(element.locator('[data-category="'+key+'"]')).to_be_visible()
            performance=card.get('department_performance')
            if performance:
                text=element.locator('.pq15-performance').inner_text()
                assert ('Department monthly attrition targets (M04)' if card['metric']=='M05' else
                        'Department budget performance' if performance['kind']=='budget' else 'Department target status') in text
                labels=('within budget','over budget') if performance['kind']=='budget' else ('achieved','missed')
                for key,label in (('achieved',labels[0]),('missed',labels[1]),('not_evaluated','not evaluated')):
                    assert str(performance[key])+' '+label in text
                misses=element.locator('.pq15-screen-misses .pq15-miss').all_text_contents()
                assert len(misses)==len(performance['misses'])
                def shortfall(r):
                    return Decimal(r['variance']) if performance['kind']=='budget' else (Decimal(r['actual'])-Decimal(r['target'])) * (1 if performance['metric']=='M04' else -1)
                rows=sorted(performance['misses'],key=shortfall,reverse=True)
                for rendered,row in zip(misses,rows):
                    assert row['label'] in rendered
                    unit='INR' if performance['kind']=='budget' else '%'
                    for key in ('actual','target'):
                        value=Decimal(row[key]);formatted=f'INR {value:,.2f}' if unit=='INR' else f'{value:.2f}%'
                        assert formatted in rendered
                    if unit=='INR':
                        assert 'Overspend INR '+f'{Decimal(row["variance"]):,.2f}' in rendered
                more=element.locator('details.pq15-more')
                if more.count():
                    more.locator('summary').click()
                    assert element.locator('.pq15-screen-misses .pq15-miss:visible').count()==len(misses)
                    more.locator('summary').click()
                department_checks[card['metric']]=dict(achieved=performance['achieved'],missed=performance['missed'],not_evaluated=performance['not_evaluated'],misses=[r['label'] for r in performance['misses']],complete_list_verified=True)
        assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
        clipped=page.locator('.pq15-value,.pq15-card h3').evaluate_all('ns=>ns.filter(n=>n.scrollWidth>n.clientWidth+1).map(n=>n.textContent)')
        assert clipped==[],clipped
        text=page.locator('.st-key-pq15_report').inner_text()
        assert 'EMP-' not in text and 'No official company target or amber policy' in text
        # Text is evaluated against each element's first opaque ancestor.
        contrast=page.locator('.pq15-card h3,.pq15-value,.pq15-card p,.pq15-heading p,.pq15-green,.pq15-red').evaluate_all('''ns=>ns.map(n=>{
          const rgb=s=>(s.match(/[\\d.]+/g)||[]).map(Number);
          const lum=a=>a.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
          let bg=[255,255,255];for(let a=n;a;a=a.parentElement){let b=rgb(getComputedStyle(a).backgroundColor);if(b.length>=3&&(b.length<4||b[3]===1)){bg=b;break;}}
          let l=[lum(rgb(getComputedStyle(n).color)),lum(bg)].sort((a,b)=>b-a);return {ratio:(l[0]+.05)/(l[1]+.05),text:n.textContent,fg:getComputedStyle(n).color,bg}})''')
        minimum=min(c['ratio'] for c in contrast)
        if minimum<4.5:
            Path(f'data/logs/pq15/{args.theme}_contrast.json').write_text(json.dumps(contrast,indent=2))
            page.screenshot(path=f'data/logs/pq15/{args.theme}_contrast.png',full_page=True)
        assert minimum>=4.5,minimum
        bg=page.locator('[class*="st-key-pq15_card_M01"]').evaluate('n=>getComputedStyle(n).backgroundColor')
        assert bg==('rgb(23, 31, 46)' if args.theme=='dark' else 'rgb(255, 255, 255)'),bg
        return dict(month=month,values=actual,overflow=False,clipping=clipped,min_text_contrast=minimum,card_background=bg,
                    category_order='VALUE_TARGET_TREND_STATUS',meaningful_statuses=8,department_checks=department_checks)

    def capture(page,name):
        old=page.viewport_size
        height=page.get_by_test_id('stMain').evaluate('e=>e.scrollHeight')+100
        page.set_viewport_size(dict(width=old['width'],height=height))
        page.get_by_test_id('stMain').evaluate('e=>e.scrollTop=0');page.wait_for_timeout(300)
        page.screenshot(path=str(out/name),full_page=True);page.set_viewport_size(old)

    def print_page(page,path,current):
        """Print the live page and check every card's visible print content/geometry."""
        import pymupdf
        from scripts.verify_pq15 import inspect_print
        source=json.loads((args.product_dir/f'product_{current["month"]}.json').read_text())
        page.emulate_media(media='print')
        layout=page.locator('.pq15-card').evaluate_all('''ns=>ns.map(n=>{
          const r=n.getBoundingClientRect();
          const visible=e=>!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length)&&getComputedStyle(e).display!=='none';
          return {metric:n.dataset.metric,rect:r.toJSON(),sections:[...n.querySelectorAll('section[data-category]')].map(s=>({category:s.dataset.category,visible:visible(s),text:s.innerText})),
            clipped:[...n.querySelectorAll('h3,p,.pq15-value')].filter(visible).filter(e=>{let b=e.getBoundingClientRect();return b.left<r.left-1||b.right>r.right+1||b.top<r.top-1||b.bottom>r.bottom+1||e.scrollWidth>e.clientWidth+1}).map(e=>e.textContent)}
        })''')
        assert len(layout)==8 and all(not c['clipped'] and all(s['visible'] for s in c['sections']) for c in layout),layout
        for i,a in enumerate(layout):
            for b in layout[i+1:]:
                x,y=a['rect'],b['rect']
                assert min(x['right'],y['right'])-max(x['left'],y['left'])<=1 or min(x['bottom'],y['bottom'])-max(x['top'],y['top'])<=1,(a,b)
        assert page.locator('.pq15-more:visible').count()==0
        assert page.get_by_role('button',name='Explore',exact=False).count()==0
        assert page.get_by_role('combobox',name='Executive reporting month',exact=True).count()==0
        assert page.locator('.st-key-pq15_trace:visible').count()==0
        page.pdf(path=str(path),format='A4',landscape=True,prefer_css_page_size=True,
                 print_background=True,display_header_footer=False,scale=1)
        (args.product_dir/(args.theme+'_last_print_geometry.json')).write_text(json.dumps(layout,indent=2))
        result=inspect_print(path)
        with pymupdf.open(path) as document:
            text=' '.join(document[0].get_text().split())
            required=[]
            for c in source['cards']:
                required.append(c['label'])
                p=c.get('department_performance')
                if p:
                    required.extend([f'{p["achieved"]} '+('within' if p['kind']=='budget' else 'achieved'),
                                     f'{p["missed"]} '+('over' if p['kind']=='budget' else 'missed'),f'{p["not_evaluated"]} not evaluated'])
                    def shortfall(r):
                        return Decimal(r['variance']) if p['kind']=='budget' else (Decimal(r['actual'])-Decimal(r['target'])) * (1 if p['metric']=='M04' else -1)
                    rows=sorted(p['misses'],key=shortfall,reverse=True)
                    for row in rows[:2]:
                        required.append(row['label'])
                        for key,label in (('actual','Actual'),('target','Budget' if p['kind']=='budget' else 'Target')):
                            v=Decimal(row[key]);required.append(label+' '+(f'INR {v:,.2f}' if p['kind']=='budget' else f'{v:.2f}%'))
                        if p['kind']=='budget':required.append('Overspend INR '+f'{Decimal(row["variance"]):,.2f}')
                    if len(rows)>2:required.append(f'+{len(rows)-2} additional exceptions; full list in dashboard.')
            assert all(value in text for value in current['values'])
            assert all(' '.join(value.split()) in text for value in required),[value for value in required if value not in text]
            document[0].get_pixmap(matrix=pymupdf.Matrix(1.75,1.75)).save(path.with_suffix('.png'))
        result.update(mandatory_card_information=True,exception_values_and_additional_notices=True,
                      no_card_overlap_or_clipping=True,live_print_geometry=layout,
                      format='A4',orientation='landscape',scale=1,headers_and_footers=False)
        page.emulate_media(media='screen')
        return result

    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,channel='chrome')
        page=browser.new_page(viewport=dict(width=1440,height=1100),color_scheme=args.theme)
        if args.existing_pages_only:
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(args.url,timeout=60000)
            existing=[]
            for title in ('Budget vs Actual & KPI Targets','Cross-Department Impact','AI Signals','Data & definitions'):
                link=page.get_by_role('link',name=title,exact=True)
                expect(link).to_be_attached(timeout=60000);link.click()
                expect(page.get_by_role('heading',name=title,exact=True)).to_be_visible(timeout=180000)
                page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=240000)
                expect(page.get_by_test_id('stException')).to_have_count(0)
                if title!='Data & definitions':
                    # Streamlit mounts plots lazily when their viewport appears.
                    main=page.get_by_test_id('stMain')
                    height=main.evaluate('e=>e.scrollHeight')
                    for offset in range(0,height,700):
                        main.evaluate('(e,y)=>e.scrollTop=y',offset)
                        page.wait_for_timeout(100)
                    expect(page.get_by_test_id('stPlotlyChart').first).to_be_attached(timeout=60000)
                chart_count=page.get_by_test_id('stPlotlyChart').count()
                existing.append(dict(page=title,url=page.url,charts=chart_count,exception=False))
            assert errors==[],errors
            (out/'existing_pages.json').write_text(json.dumps(dict(status='PASS',pages=existing,browser_errors=errors),indent=2))
            browser.close();print(json.dumps(dict(status='PASS',existing_pages=len(existing))))
            return
        enter(page)
        if args.period_print_only:
            import pymupdf
            periods={}
            for label,month in [('Jul 2026','2026-07-01'),('Apr 2025','2025-04-01')]:
                select(page,label);current=check(page,month)
                path=out/f'executive_{month}_a4.pdf'
                periods[month]=print_page(page,path,current)
            assert errors==[],errors
            (out/'period_print_checks.json').write_text(json.dumps(periods,indent=2))
            browser.close();print(json.dumps(dict(status='PASS',theme=args.theme,period_print=periods)))
            return
        checks['desktop']=check(page,'2026-09-01');capture(page,'executive_desktop.png')
        # Print the actual page, not a separate simplified report.
        checks['print']=print_page(page,out/'executive_a4.pdf',checks['desktop'])
        (out/'print_checks.json').write_text(json.dumps(checks['print'],indent=2),encoding='utf-8')
        if args.print_only:
            browser.close()
            print(json.dumps(dict(status='PASS',theme=args.theme,print=checks['print'])))
            return
        select(page,'Jul 2026');checks['july']=check(page,'2026-07-01');capture(page,'executive_july.png')
        select(page,'Apr 2025');checks['earliest']=check(page,'2025-04-01');capture(page,'executive_earliest.png')
        select(page,'Sep 2026')
        Path(f'data/logs/pq15/{args.theme}_browser_progress.json').write_text(json.dumps(checks,indent=2))
        if not args.skip_links:
            targets=[('M01','Headcount','Workforce & headcount'),('M05','Rolling annual attrition','Attrition Analytics'),
                     ('M13','Attendance','Attendance & leave trends'),('M22','Task completion','Team Productivity'),
                     ('M09','Employer payroll cost','Payroll Cost & Reconciliation'),
                     ('M17','Net profit','Profit & Loss and Expenses'),('M18','Operating margin','Profit & Loss and Expenses'),
                     ('M21','Overdue receivables','Receivables & Cash Flow')]
            navigation=[]
            for mid,label,title in targets:
                page.get_by_role('button',name='Explore '+label+' →',exact=True).click()
                expect(page.get_by_role('heading',name=title,exact=True)).to_be_visible(timeout=180000)
                page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=240000)
                expect(page.get_by_test_id('stException')).to_have_count(0)
                if mid in ('M01','M13','M09'):
                    # Workforce/attendance place controls inside a collapsed expander.
                    from_box=page.get_by_role('combobox',name='From month',exact=True)
                    expect(from_box).to_have_value('Sep 2026')
                if mid=='M05':
                    expect(page.get_by_role('combobox',name='From month',exact=True)).to_have_value('Oct 2025')
                    expect(page.get_by_role('combobox',name='Through month',exact=True)).to_have_value('Sep 2026')
                if mid in ('M17','M18'):
                    expect(page.get_by_role('combobox',name='Reporting month',exact=True)).to_have_value('Sep 2026')
                navigation.append(dict(metric=mid,url=page.url,heading=title,exception=False))
                Path(f'data/logs/pq15/{args.theme}_navigation_progress.json').write_text(json.dumps(navigation,indent=2))
                page.get_by_role('link',name='Executive Company Health',exact=True).click();ready(page)
                assert page.get_by_role('combobox',name='Executive reporting month',exact=True).input_value()=='Sep 2026'
            checks['navigation']=navigation
        # A separate local-owner session exercises mobile layout and authorization.
        mobile=browser.new_page(viewport=dict(width=390,height=844),color_scheme=args.theme)
        enter(mobile);checks['mobile']=check(mobile,'2026-09-01');capture(mobile,'executive_mobile.png')
        assert errors==[],errors
        checks['browser_errors']=errors
        (out/'browser_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
        browser.close()
    print(json.dumps(dict(status='PASS',theme=args.theme,checks=list(checks))))


if __name__=='__main__':main()
