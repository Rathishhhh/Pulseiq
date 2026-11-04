"""Actual authenticated browser checks for PQ-13, serialized after pytest."""
import argparse
import csv
import json
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--url',default='http://127.0.0.1:8534');parser.add_argument('--theme',choices=['light','dark'],default='light');parser.add_argument('--review',action='store_true',help='Save targeted review evidence separately from original PQ-13 evidence');args=parser.parse_args()
    assert urlparse(args.url).hostname in ('localhost','127.0.0.1')
    shots=(Path('docs/evidence/pq13/quality_review') if args.review else Path('docs/evidence/pq13'))/args.theme;shots.mkdir(parents=True,exist_ok=True)
    out=(Path('data/logs/pq13_quality_review/browser') if args.review else Path('data/logs/pq13/browser'))/args.theme;out.mkdir(parents=True,exist_ok=True)
    evidence=json.loads(Path('data/logs/pq13_quality_review/authorized.json' if args.review else 'data/logs/pq13/authorized.json').read_text())
    errors=[];checks={};money=lambda v:'Unavailable' if v is None else f'INR {D(v):,.2f}'

    def ready(page):
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(1,timeout=240000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=240000)
        expect(page.get_by_test_id('stException')).to_have_count(0)
        page.wait_for_function("()=>!!document.querySelector('.js-plotly-plot')?.data?.length",timeout=60000)

    def enter(page):
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.goto(args.url,timeout=60000)
        link=page.get_by_role('link',name='Cross-Department Impact',exact=True);expect(link).to_be_attached(timeout=60000)
        if page.viewport_size['width']<600:page.get_by_test_id('stExpandSidebarButton').click()
        link.click()
        if page.viewport_size['width']<600 and page.get_by_test_id('stSidebarCollapseButton').is_visible():page.get_by_test_id('stSidebarCollapseButton').get_by_role('button').click()
        try:
            ready(page)
        except Exception:
            (out/'navigation_failure.txt').write_text(page.locator('body').inner_text(),encoding='utf-8')
            page.screenshot(path=str(out/'navigation_failure.png'),full_page=True)
            raise

    def check(page,case):
        p=evidence[case];t=p['totals']
        leave_card=(f"{sum(r['leave_days_per_head'] is not None for r in p['comparison'])} / {len(p['comparison'])}" if t['leave_days'] is None else f"{D(t['leave_days']):,.1f}")
        expected=[money(t['employer_cost']),money(t['overtime_cost']),leave_card,str(len(p['monthly']))]
        expect(page.get_by_test_id('stMetricValue').first).to_have_text(expected[0],timeout=240000)
        assert page.get_by_test_id('stMetricValue').all_text_contents()==expected
        body=page.locator('body').inner_text()
        for f in p['findings']:assert f in body
        assert 'Correlation does not establish causation.' in body
        assert 'EMP-' not in body and 'payroll_item_id' not in body
        safe=[r for r in p['comparison'] if all(r[k] is not None for k in ('overtime_cost_per_paid_employee','attrition_pct','employer_cost'))]
        spec=page.locator('.js-plotly-plot').evaluate('e=>({x:Array.from(e.data[0].x),y:Array.from(e.data[0].y),customdata:e.data[0].customdata,hover:e.data[0].hovertemplate,size:e.data[0].marker.size,sizemode:e.data[0].marker.sizemode,type:e.data[0].type,barwidth:e.data[0].width,height:e.layout.height})')
        if safe and len({r['attrition_pct'] for r in safe})>1:
            assert spec['x']==[float(D(r['overtime_cost_per_paid_employee'])) for r in safe]
            assert spec['y']==[float(D(r['attrition_pct'])) for r in safe]
            assert [r[0] for r in spec['customdata']]==[r['label'] for r in safe]
            assert spec['sizemode']=='area'
            assert spec['size']==[float(D(r['employer_cost'])) for r in safe]
        elif spec['type']=='scatter':
            shown=sorted([r for r in p['comparison'] if r['overtime_cost_per_paid_employee'] is not None and r['employer_cost'] is not None],key=lambda r:D(r['overtime_cost_per_paid_employee']))
            assert spec['x']==[float(D(r['overtime_cost_per_paid_employee'])) for r in shown]
            assert spec['y']==[r['label'] for r in shown]
            assert spec['size']==[float(D(r['employer_cost'])) for r in shown]
            assert spec['sizemode']=='area' and 'Department comparison alternative' in body
        else:
            assert spec['type']=='bar' and 'Cost comparison alternative' in body
            if args.review and len(p['comparison'])==1:
                assert spec['height']<=220 and spec['barwidth']<=.4
                assert spec['x']==[float(D(p['comparison'][0]['employer_cost']))]
                assert 'highest' not in ' '.join(p['findings']).lower()
        assert spec['hover']
        chart=page.get_by_test_id('stPlotlyChart');chart.scroll_into_view_if_needed()
        point=chart.locator('.scatterlayer .point' if spec['type']=='scatter' else '.barlayer .point path').last
        point.hover(force=True)
        expect(chart.locator('.hoverlayer')).not_to_be_empty()
        assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
        assert not page.get_by_test_id('stMetricValue').evaluate_all('ns=>ns.some(n=>n.scrollWidth>n.clientWidth+2)')
        clipped=chart.evaluate('e=>{const r=e.getBoundingClientRect();return [...e.querySelectorAll(".xtick text,.ytick text")].filter(n=>{const a=n.getBoundingClientRect();return a.width>0&&(a.left<r.left-2||a.right>r.right+2)}).map(n=>n.textContent)}')
        assert not clipped,clipped
        background=page.get_by_test_id('stApp').evaluate('e=>getComputedStyle(e).backgroundColor')
        assert background==('rgb(14, 17, 23)' if args.theme=='dark' else 'rgb(245, 246, 248)'),background
        contrasts=page.locator('[data-testid="stMetricValue"],.st-key-pq13_page h3,.st-key-pq13_page [data-testid="stCaptionContainer"] p').evaluate_all('''ns=>ns.map(n=>{
          const rgb=s=>(s.match(/[\\d.]+/g)||[]).map(Number),lum=a=>a.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
          let bg=[255,255,255],opacity=1;for(let a=n;a;a=a.parentElement){let s=getComputedStyle(a),b=rgb(s.backgroundColor);opacity*=Number(s.opacity);if(b.length>=3&&(b.length<4||b[3]===1)){bg=b;break;}}
          const fg=rgb(getComputedStyle(n).color).slice(0,3).map((v,i)=>v*opacity+bg[i]*(1-opacity)),ls=[lum(fg),lum(bg)].sort((a,b)=>b-a);return (ls[0]+.05)/(ls[1]+.05);
        })''')
        assert min(contrasts)>=4.5,contrasts
        if args.review:
            if t['leave_days'] is None:
                assert 'Approved leave totals available: 1 of 10 groups.' in body
                assert 'Per-head intensity comparisons available: '+('0' if case=='range' else '1')+' of 10.' in body
            if page.viewport_size['width']<600:
                selection=page.locator('.pq13-selection');expect(selection).to_be_visible()
                expect(selection.locator('summary')).to_have_text(f"Selected departments: {len(p['comparison'])} of 10 groups")
                if selection.get_attribute('open') is None:selection.locator('summary').click()
                expect(selection.locator('li').first).to_be_visible()
                assert selection.locator('li').all_text_contents()==[r['label'] for r in p['comparison']]
                assert selection.locator('li').evaluate_all('ns=>ns.every(n=>n.scrollWidth<=n.clientWidth+1)')
                tags=page.get_by_test_id('stMultiSelect').locator('[data-tag]')
                expect(tags).to_have_count(len(p['comparison']))
                assert not tags.evaluate_all('ns=>ns.some(n=>getComputedStyle(n).display!=="none")')
                assert page.get_by_test_id('stMultiSelect').bounding_box()['height']<110
            else:expect(page.locator('.pq13-selection')).not_to_be_visible()
            page.get_by_text('Authorized leave totals and availability',exact=True).click()
            leave_grid=rendered_table(page,2,case+'_leave_availability.csv')
            assert [r['Department'] for r in leave_grid]==[r['label'] for r in p['comparison']]
            assert [r['Approved leave days'] for r in leave_grid]==['Protected / missing' if r['leave_days'] is None else f"{D(r['leave_days']):,.1f}" for r in p['comparison']]
            assert [r['Leave days / head-month'] for r in leave_grid]==['Protected / missing' if r['leave_days_per_head'] is None else f"{D(r['leave_days_per_head']):,.3f}" for r in p['comparison']]
            page.get_by_text('Authorized leave totals and availability',exact=True).click()
        print('Verified',case,'at',page.viewport_size['width'],flush=True)
        return dict(kpis=expected,chart=spec,hover_verified=True,leave_table_verified=args.review,overflow=False,clipped_ticks=clipped,minimum_contrast=min(contrasts),background=background)

    def select(page,label,value):
        box=page.get_by_label(label,exact=True);box.click();box.fill(value);page.get_by_role('option',name=value,exact=True).click();page.wait_for_timeout(350);ready(page)

    def engineering(page):
        page.get_by_test_id('stMultiSelect').get_by_role('button',name='Clear all').click()
        expect(page.get_by_text('Select at least one department group.',exact=True)).to_be_visible(timeout=60000)
        box=page.get_by_label('Department groups',exact=True);box.click();box.fill('Engineering')
        page.get_by_role('option',name='Engineering',exact=True).click();box.press('Escape');ready(page)

    def capture(page,name):
        old=page.viewport_size;page.set_viewport_size(dict(width=old['width'],height=page.get_by_test_id('stMain').evaluate('e=>e.scrollHeight')+150))
        page.wait_for_timeout(500);page.get_by_test_id('stMain').evaluate('e=>e.scrollTop=0');page.screenshot(path=str(shots/name),full_page=True);page.set_viewport_size(old)

    def download_check(page,case):
        with page.expect_download() as pending:page.get_by_role('button',name='Download authorized monthly comparison').click()
        target=out/(case+'_monthly.csv');pending.value.save_as(str(target))
        with target.open(encoding='utf-8',newline='') as f:download=list(csv.DictReader(f))
        assert len(download)==len(evidence[case]['monthly'])
        for observed,expected in zip(download,evidence[case]['monthly']):
            assert observed['Department']==expected['label']
            assert observed['Employer cost INR']==money(expected['employer_cost'])
            assert observed['Exits']==('Protected / missing' if expected['exits'] is None else f"{D(expected['exits']):,.0f}")
        page.wait_for_timeout(350);ready(page)
        return len(download)

    def rendered_table(page,index,name):
        # Export the actual rendered Streamlit grid to inspect its canvas data.
        page.add_init_script("window.showSaveFilePicker=async()=>{throw new Error('Use CSV download fallback')}")
        page.evaluate("()=>{window.showSaveFilePicker=async()=>{throw new Error('Use CSV download fallback')};}")
        item=page.get_by_test_id('stDataFrame').nth(index);item.scroll_into_view_if_needed();item.hover(position=dict(x=20,y=70),force=True)
        button=item.get_by_role('button',name='Download as CSV');button.hover(force=True)
        with page.expect_download() as pending:button.evaluate('e=>e.click()')
        target=out/name;pending.value.save_as(str(target))
        with target.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,channel='chrome')
        desktop=browser.new_page(viewport=dict(width=1440,height=1000));enter(desktop)
        checks['desktop']=check(desktop,'default')
        desktop.get_by_test_id('stPlotlyChart').screenshot(path=str(shots/'comparison_chart_desktop.png'))
        capture(desktop,'cross_department_desktop.png')
        checks['download_rows']=download_check(desktop,'default')
        print('Checking rendered monthly grid',flush=True)
        grid=rendered_table(desktop,1,'rendered_monthly.csv')
        assert [r['Employer cost INR'] for r in grid]==[money(r['employer_cost']) for r in evidence['default']['monthly']]
        checks['rendered_monthly_grid_rows']=len(grid)
        select(desktop,'From month','Jan 2026');checks['range']=check(desktop,'range');checks['range_download_rows']=download_check(desktop,'range');capture(desktop,'cross_department_range.png')
        select(desktop,'From month','Sep 2026')
        engineering(desktop)
        checks['department']=check(desktop,'department');checks['department_download_rows']=download_check(desktop,'department');capture(desktop,'cross_department_engineering.png')
        desktop.close()
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile);checks['mobile']=check(mobile,'default')
        mobile.get_by_test_id('stPlotlyChart').screenshot(path=str(shots/'comparison_chart_mobile.png'))
        capture(mobile,'cross_department_mobile.png')
        if args.review:
            checks['mobile_download_rows']=download_check(mobile,'default')
            select(mobile,'From month','Jan 2026');checks['mobile_range']=check(mobile,'range');capture(mobile,'cross_department_range_mobile.png')
            select(mobile,'From month','Sep 2026');engineering(mobile)
            checks['mobile_department']=check(mobile,'department');checks['mobile_department_download_rows']=download_check(mobile,'department');capture(mobile,'cross_department_engineering_mobile.png')
        # Proxy-style requests cannot inherit localhost owner authentication.
        mobile.close()
        external=browser.new_page(viewport=dict(width=1440,height=1000),extra_http_headers={'X-Forwarded-For':'203.0.113.10'})
        external.goto(args.url);external.get_by_role('link',name='Cross-Department Impact',exact=True).click()
        expect(external.get_by_label('Company access token',exact=True)).to_be_visible(timeout=60000)
        expect(external.get_by_test_id('stPlotlyChart')).to_have_count(0)
        expect(external.get_by_test_id('stDataFrame')).to_have_count(0)
        checks['proxy_authentication_withheld']=True
        browser.close()
    assert not errors,errors
    result=dict(passed=True,theme=args.theme,checks=checks,browser_errors=errors)
    (shots/'browser_checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(passed=True,theme=args.theme,checks=list(checks),browser_errors=errors)))


if __name__=='__main__':main()
