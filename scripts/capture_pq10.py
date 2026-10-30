"""Actual authenticated desktop/mobile PQ-10 acceptance, exact traces and filters."""
import argparse,csv,json
from pathlib import Path
from decimal import Decimal,ROUND_HALF_UP
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8529')
    parser.add_argument('--evidence',type=Path,default=Path('data/logs/pq10/numerical/independent.json'))
    parser.add_argument('--output',type=Path,default=Path('data/logs/pq10/browser'))
    parser.add_argument('--screenshots',type=Path,default=Path('docs/evidence/pq10'))
    args=parser.parse_args();assert urlparse(args.url).hostname in ('127.0.0.1','localhost')
    args.output.mkdir(parents=True,exist_ok=True);args.screenshots.mkdir(parents=True,exist_ok=True)
    evidence=json.loads(args.evidence.read_text());checks={};errors=[]
    money=lambda x:'Unavailable' if x is None else f"INR {Decimal(x).quantize(Decimal('.01'),rounding=ROUND_HALF_UP):,.2f}"
    def ready(page):
        page.wait_for_function("()=>document.querySelectorAll('[data-testid=stPlotlyChart]').length===4||document.querySelector('[data-testid=stException]')||document.querySelector('[data-testid=stAlert]')?.textContent?.includes('withheld')",timeout=300000)
        expect(page.get_by_test_id('stException')).to_have_count(0)
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(4,timeout=300000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=300000)
        page.wait_for_function("()=>[...document.querySelectorAll('[data-testid=stPlotlyChart]')].every(n=>n.querySelector('.js-plotly-plot')?.data?.length)",timeout=60000)
    def enter(page):
        # Exercise Streamlit's CSV fallback without a native OS save dialog.
        page.add_init_script("window.showSaveFilePicker=async()=>{throw new Error('Use CSV download fallback during automated verification')}")
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.goto(args.url,timeout=60000)
        link=page.get_by_role('link',name='Budget vs Actual & KPI Targets',exact=True)
        expect(link).to_be_attached(timeout=60000)
        if page.viewport_size['width']<600:page.get_by_test_id('stExpandSidebarButton').click()
        link.click()
        if page.viewport_size['width']<600 and page.get_by_test_id('stSidebarCollapseButton').is_visible():page.get_by_test_id('stSidebarCollapseButton').get_by_role('button').click()
        page.wait_for_function("()=>document.querySelector('input[type=password]')||document.querySelector('[data-testid=stMetricValue]')||document.querySelector('[data-testid=stAlert]')?.textContent?.includes('withheld')",timeout=300000)
        field=page.get_by_label('Company access token',exact=True)
        if field.count():field.fill(Path('data/remediation/owner_token.txt').read_text().strip());field.press('Enter')
        ready(page)
    def specs(page):
        return page.get_by_test_id('stPlotlyChart').evaluate_all('''nodes=>nodes.map(n=>{
            const p=n.querySelector('.js-plotly-plot');const labels=[...n.querySelectorAll('.ytick text,.xtick text')].filter(e=>e.getBoundingClientRect().width>0);
            const clipped=labels.filter(e=>{const r=e.getBoundingClientRect(),b=n.getBoundingClientRect();return r.left<b.left-2||r.right>b.right+2}).map(e=>e.textContent);
            return {clipped,traces:p.data.map(t=>({x:Array.from(t.x),y:Array.from(t.y),customdata:t.customdata,hovertemplate:t.hovertemplate}))};
        })''')
    def verify(page,case):
        p=evidence['selections'][case];t=p['totals'];s=p['kpi_summary']
        values=[money(t['budget']),money(t['actual']),money(t['variance']),f"{Decimal(t['variance_pct']):+.2f}%",f"{p['departments_over']} / {len(p['comparison'])}",f"{s['met']} / {s['evaluated']}"]
        expect(page.get_by_test_id('stMetricValue').nth(0)).to_have_text(values[0],timeout=300000)
        assert page.get_by_test_id('stMetricValue').all_text_contents()[:6]==values
        values=specs(page)
        for i,field in enumerate(('budget','actual')):assert values[0]['traces'][i]['y']==[float(r[field]) for r in p['trend']]
        assert values[1]['traces'][0]['y']==[float(r['variance']) for r in p['trend']]
        order=sorted(p['comparison'],key=lambda r:Decimal(r['actual']))
        for i,field in enumerate(('budget','actual')):
            assert values[2]['traces'][i]['x']==[float(r[field]) for r in order]
            assert values[2]['traces'][i]['y']==[r['label'] for r in order]
        ranked=sorted(p['comparison'],key=lambda r:Decimal(r['variance']))
        assert values[3]['traces'][0]['y']==[r['label'] for r in ranked]
        assert all(not s['clipped'] for s in values),values
        assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
        assert 'EMP-' not in page.locator('body').inner_text()
        assert 'one-person complement' not in page.locator('body').inner_text()
        expect(page.get_by_text('D10 attendance rates require a joint proof protecting the small complementary group',exact=False)).to_be_visible()
        for rec in p['recommendations']:
            expect(page.get_by_text(rec['text'],exact=False)).to_be_visible()
        return values
    def expand(page,name):
        exp=page.get_by_test_id('stExpander').filter(has=page.get_by_text(name,exact=True));exp.locator('summary').click();return exp
    def capture(page,name,width):
        page.set_viewport_size(dict(width=width,height=1000 if width>500 else 844));page.wait_for_timeout(500)
        height=page.get_by_test_id('stMain').evaluate('e=>e.scrollHeight')+80
        page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(500)
        page.get_by_test_id('stMain').evaluate('e=>e.scrollTop=0')
        page.screenshot(path=str(args.screenshots/name),full_page=True)
        page.set_viewport_size(dict(width=width,height=1000 if width>500 else 844))
    def exported_rows(page,table,name):
        # Reveal the toolbar at the table header, rather than hovering the
        # canvas centre after a full-page capture changed the scroll position.
        table.hover(position=dict(x=20,y=20))
        button=table.get_by_role('button',name='Download as CSV')
        button.scroll_into_view_if_needed();button.hover()
        with page.expect_download() as pending:button.click()
        path=args.output/name;pending.value.save_as(str(path))
        with path.open(encoding='utf-8-sig',newline='') as source:return list(csv.DictReader(source))
    def verify_month_table(page,month):
        expected=[r for r in evidence['selections']['default']['scorecard'] if r['month']==month]
        actual=exported_rows(page,page.get_by_test_id('stDataFrame').nth(1),'monthly_'+month+'.csv')
        assert len(actual)==len(expected)==40
        for shown,r in zip(actual,expected):
            assert shown['Department']==r['label']
            assert shown['Actual']==(('No applicable source tasks' if r['reason']=='NO_APPLICABLE_TEAM_OR_SPRINT' else 'Privacy protected') if r['actual'] is None else f"{Decimal(r['actual']):.4f}%")
            assert shown['Target']==('Source target missing' if r['target'] is None else f"{Decimal(r['target']):.4f}%")
        return len(actual)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,channel='chrome')
        desktop=browser.new_page(viewport=dict(width=1440,height=1000));enter(desktop)
        print('Desktop opened',flush=True)
        checks['desktop']=verify(desktop,'default')
        capture(desktop,'budget_desktop.png',1440)
        desktop.get_by_test_id('stPlotlyChart').nth(3).screenshot(path=str(args.screenshots/'department_ranking.png'))
        desktop.get_by_test_id('stDataFrame').nth(0).screenshot(path=str(args.screenshots/'kpi_status_matrix.png'))
        exact=expand(desktop,'Exact authorized financial values');expect(exact.get_by_test_id('stDataFrame')).to_have_count(2)
        exact.screenshot(path=str(args.screenshots/'financial_verification_table.png'))
        checks['financial_tables']=2
        sources=expand(desktop,'Full monthly KPI verification and configured source targets');expect(sources.get_by_test_id('stDataFrame')).to_have_count(2)
        checks['kpi_and_source_tables']=2
        checks['september_rendered_kpi_values']=verify_month_table(desktop,'2026-09-01')
        pooled=expand(desktop,'Authorized pooled KPI actuals — no complete-pool target')
        pooled_rows=exported_rows(desktop,pooled.get_by_test_id('stDataFrame'),'pooled_actuals.csv')
        assert len(pooled_rows)==36 and sum(r['Actual'] not in ('Privacy protected','No applicable source tasks') for r in pooled_rows)==27
        checks['retained_pooled_actuals']=27
        inspect=desktop.get_by_label('Inspect monthly KPI actuals and targets',exact=True)
        for label,month in [('Feb 2026','2026-02-01'),('Apr 2026','2026-04-01')]:
            inspect.click();inspect.fill(label);desktop.get_by_role('option',name=label,exact=True).click();ready(desktop)
            checks[month+'_rendered_kpi_values']=verify_month_table(desktop,month)
        # Desktop one department, one month; exact source-backed evidence.
        filters=expand(desktop,'Reporting filters')
        mult=filters.get_by_test_id('stMultiSelect').nth(0);mult.get_by_role('button',name='Clear all').click()
        expect(desktop.get_by_test_id('stMetricValue')).to_have_count(0,timeout=60000);checks['empty_selection']=True
        mult.get_by_role('combobox').fill('Customer');desktop.get_by_role('option',name='Customer Support',exact=True).click();mult.get_by_role('combobox').press('Escape');ready(desktop)
        combos=filters.get_by_test_id('stSelectbox')
        combos.nth(0).locator('input').fill('Apr 2025');desktop.get_by_role('option',name='Apr 2025',exact=True).click();ready(desktop)
        combos.nth(1).locator('input').fill('Apr 2025');desktop.get_by_role('option',name='Apr 2025',exact=True).click();ready(desktop)
        checks['support_april2025']=verify(desktop,'support_april2025')
        print('Department/month filters verified',flush=True)
        capture(desktop,'department_month.png',1440)
        # KPI and tolerance controls must change only the selected comparisons.
        kpis=filters.get_by_test_id('stMultiSelect').nth(1);kpis.get_by_role('button',name='Clear all').click();ready(desktop)
        expect(desktop.get_by_test_id('stMetricValue').nth(5)).to_have_text('0 / 0');checks['empty_kpis']=True
        kpis.get_by_role('combobox').fill('Overtime');desktop.get_by_role('option',name='Overtime share',exact=True).click();kpis.get_by_role('combobox').press('Escape');ready(desktop)
        expect(desktop.get_by_test_id('stMetricValue').nth(5)).to_have_text('1 / 1');checks['one_kpi']=True
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile)
        print('Mobile opened',flush=True)
        checks['mobile']=verify(mobile,'default')
        # Each metric must be inside its card and visible at phone width.
        checks['mobile_card_clipping']=mobile.get_by_test_id('stMetricValue').evaluate_all("ns=>ns.some(n=>n.scrollWidth>n.clientWidth+2)")
        assert not checks['mobile_card_clipping']
        capture(mobile,'budget_mobile.png',390)
        mobile.close();desktop.close();browser.close()
    checks['browser_errors']=errors;assert not errors
    (args.output/'checks.json').write_text(json.dumps(checks,indent=2,default=str))
    print(json.dumps(dict(passed=True,checks=list(checks),browser_errors=errors)))


if __name__=='__main__':main()
