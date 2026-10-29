"""Inspect the real authenticated payroll page, aggregate traces and responsive UI."""
import argparse
from decimal import Decimal,ROUND_HALF_UP
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8529')
    parser.add_argument('--output',type=Path,default=Path('data/logs/pq09/browser'))
    parser.add_argument('--screenshots',type=Path,default=Path('docs/evidence/pq09'))
    parser.add_argument('--evidence',type=Path,default=Path('data/logs/pq09/independent.json'))
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True);args.screenshots.mkdir(parents=True,exist_ok=True)
    assert urlparse(args.url).hostname in ('localhost','127.0.0.1')
    evidence=json.loads(args.evidence.read_text())['selections'];checks={};errors=[]
    def expected(case):
        c=evidence[case]['product']['totals']
        return ['Unavailable' if c[k] is None else f"INR {Decimal(c[k]).quantize(Decimal('.01'),rounding=ROUND_HALF_UP):,.2f}" for k in ('gross','net','employer','cost_per_employee')]
    def ready(page):
        page.wait_for_function("()=>document.querySelectorAll('[data-testid=stPlotlyChart]').length===4||document.querySelector('[data-testid=stException]')",timeout=240000)
        expect(page.get_by_test_id('stException')).to_have_count(0)
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(4,timeout=240000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=240000)
        page.wait_for_function("()=>[...document.querySelectorAll('[data-testid=stPlotlyChart]')].every(n=>n.querySelector('.js-plotly-plot')?.data?.length)",timeout=60000)
        expect(page.get_by_test_id('stException')).to_have_count(0)
    def enter(page):
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.goto(args.url,timeout=60000)
        link=page.get_by_role('link',name='Payroll Cost & Reconciliation',exact=True)
        expect(link).to_be_attached(timeout=60000)
        if page.viewport_size['width']<600:
            page.get_by_test_id('stExpandSidebarButton').click()
        link.click()
        if page.viewport_size['width']<600 and page.get_by_test_id('stSidebarCollapseButton').is_visible():
            page.get_by_test_id('stSidebarCollapseButton').get_by_role('button').click()
        page.wait_for_function("()=>document.querySelector('input[type=password]')||document.querySelector('[data-testid=stMetricValue]')",timeout=240000)
        field=page.get_by_label('Company access token',exact=True)
        if field.count():field.fill(Path('data/remediation/owner_token.txt').read_text().strip());field.press('Enter')
        ready(page)
    def specs(page):
        return page.get_by_test_id('stPlotlyChart').evaluate_all('''nodes=>nodes.map(node=>{
            const plot=node.querySelector('.js-plotly-plot');
            const labels=[...node.querySelectorAll('.barlayer text.bartext,.scatterlayer text')].filter(t=>t.textContent.trim()&&t.getBoundingClientRect().width>0);
            const collisions=[];
            for(let i=0;i<labels.length;i++)for(let j=i+1;j<labels.length;j++){
                const a=labels[i].getBoundingClientRect(),b=labels[j].getBoundingClientRect();
                if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>2&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2)collisions.push([labels[i].textContent,labels[j].textContent]);
            }
            const legend=node.querySelector('.legend')?.getBoundingClientRect();
            const bars=[...node.querySelectorAll('.barlayer .point path')].map(p=>p.getBoundingClientRect()).filter(r=>r.width>0&&r.height>0);
            const legendOverlapsBars=!!legend&&bars.some(r=>Math.min(legend.right,r.right)-Math.max(legend.left,r.left)>2&&Math.min(legend.bottom,r.bottom)-Math.max(legend.top,r.top)>2);
            return {width:node.getBoundingClientRect().width,collisions,legendOverlapsBars,traces:plot.data.map(t=>({x:t.x,y:t.y,text:t.text,customdata:t.customdata,hovertemplate:t.hovertemplate,orientation:t.orientation}))};
        })''')
    def verify_specs(values,case):
        product=evidence[case]['product'];groups=sorted(product['comparison'],key=lambda r:Decimal(r['employer']) if r['employer'] is not None else Decimal(-1))
        for i,k in enumerate(('gross','net','employer')):
            assert values[0]['traces'][i]['y']==[float(r[k]) if r[k] is not None else None for r in product['trend']]
            assert values[1]['traces'][i]['x']==[float(r[k]) if r[k] is not None else None for r in groups]
        assert values[2]['traces'][0]['x']==[float(r['cost_per_employee']) for r in groups if r['cost_per_employee'] is not None]
        roles=sorted((r for r in product['roles'] if r['status']=='AVAILABLE'),key=lambda r:Decimal(r['employer']))
        for i,k in enumerate(('gross','net','employer')):
            assert values[3]['traces'][i]['x']==[float(r[k]) for r in roles]
            assert values[3]['traces'][i]['y']==[r['label'] for r in roles]
        assert all(t['hovertemplate'] for v in values for t in v['traces'])
        text=json.dumps(values);assert 'employee_id' not in text and 'EMP-' not in text and 'payroll_item_id' not in text
    def capture(page,name,width):
        page.set_viewport_size(dict(width=width,height=1000 if width>500 else 844));page.wait_for_timeout(800)
        height=page.get_by_test_id('stMain').evaluate('(e)=>e.scrollHeight')+80
        page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(800)
        page.get_by_test_id('stMain').evaluate('(e)=>e.scrollTop=0')
        page.screenshot(path=str(args.screenshots/name),full_page=True,mask=[page.get_by_label('Company access token',exact=True)])
    def save():
        (args.output/'checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        desktop=browser.new_page(viewport=dict(width=1440,height=1000));enter(desktop)
        print('Desktop page: four charts rendered without Streamlit exceptions',flush=True)
        checks['desktop_metrics']=desktop.get_by_test_id('stMetricValue').all_text_contents();assert checks['desktop_metrics']==expected('default')
        checks['desktop_charts']=specs(desktop);verify_specs(checks['desktop_charts'],'default')
        checks['default_department_rates']=len(checks['desktop_charts'][2]['traces'][0]['x'])
        assert checks['default_department_rates']==10
        checks['selected_period_label']=desktop.get_by_role('heading',name='Selected-period employer cost per employee',exact=True).count()==1
        assert checks['selected_period_label']
        checks['desktop_overflow']=desktop.evaluate('document.documentElement.scrollWidth>innerWidth');assert not checks['desktop_overflow']
        checks['findings']=[s for s in desktop.get_by_test_id('stMarkdownContainer').all_text_contents() if s.startswith(('1. ','2. ','3. '))];assert len(checks['findings'])==3
        checks['reference_match']=desktop.get_by_text('MATCH · Selected company totals',exact=False).count()>0;assert checks['reference_match']
        capture(desktop,'payroll_desktop.png',1440);save()
        desktop.get_by_test_id('stPlotlyChart').nth(3).screenshot(path=str(args.screenshots/'payroll_roles_desktop.png'))
        assert not any(c['collisions'] for c in checks['desktop_charts'])
        assert not checks['desktop_charts'][3]['legendOverlapsBars']
        desktop.set_viewport_size(dict(width=1440,height=1000))
        mult=desktop.get_by_test_id('stMultiSelect');mult.get_by_role('button',name='Clear all').click()
        expect(desktop.get_by_test_id('stMetricValue')).to_have_count(0,timeout=60000);checks['empty_departments']=True
        mult.get_by_role('combobox').fill('Customer');desktop.get_by_role('option',name='Customer Support',exact=True).click();mult.get_by_role('combobox').press('Escape')
        ready(desktop)
        # React Aria hides the other combo from the accessibility tree while
        # its popup is open. Stable widget/input locators avoid reindexing.
        combos=desktop.get_by_test_id('stSelectbox')
        combos.nth(1).locator('input').click();combos.nth(1).locator('input').fill('Apr 2025');desktop.get_by_role('option',name='Apr 2025',exact=True).click()
        combos.nth(0).locator('input').click();combos.nth(0).locator('input').fill('Apr 2025');desktop.get_by_role('option',name='Apr 2025',exact=True).click();ready(desktop)
        expect(desktop.get_by_test_id('stMetricValue').nth(0)).to_have_text(expected('support_april2025')[0],timeout=240000)
        checks['support_april2025_metrics']=desktop.get_by_test_id('stMetricValue').all_text_contents();assert checks['support_april2025_metrics']==expected('support_april2025')
        verify_specs(specs(desktop),'support_april2025');checks['department_reference_limitation']=desktop.get_by_text('department reference unavailable',exact=False).count()>0
        values_expander=desktop.get_by_test_id('stExpander').filter(has=desktop.get_by_text('Exact authorized values',exact=True))
        values_expander.locator('summary').click();expect(values_expander.get_by_test_id('stDataFrame')).to_have_count(3);checks['exact_values_tables']=True
        checks['monthly_m10_table']=values_expander.get_by_text('Official M10: department × month.',exact=False).count()>0
        assert checks['monthly_m10_table']
        role_expander=desktop.get_by_test_id('stExpander').filter(has=desktop.get_by_text('Exact authorized role-level values',exact=True))
        role_expander.locator('summary').click();expect(role_expander.get_by_test_id('stDataFrame')).to_have_count(1);checks['exact_role_values_table']=True
        capture(desktop,'payroll_department_month.png',1440);save()
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile)
        print('Phone page: four charts rendered without Streamlit exceptions',flush=True)
        checks['mobile_metrics']=mobile.get_by_test_id('stMetricValue').all_text_contents();assert checks['mobile_metrics']==expected('default')
        checks['mobile_charts']=specs(mobile);verify_specs(checks['mobile_charts'],'default')
        checks['mobile_department_rates']=len(checks['mobile_charts'][2]['traces'][0]['x']);assert checks['mobile_department_rates']==10
        checks['mobile_overflow']=mobile.evaluate('document.documentElement.scrollWidth>innerWidth');assert not checks['mobile_overflow']
        metrics=mobile.get_by_test_id('stMetric').evaluate_all('(nodes)=>nodes.map(n=>({y:n.getBoundingClientRect().y,w:n.getBoundingClientRect().width,scroll:n.scrollWidth}))')
        checks['mobile_metric_stacking']=all(metrics[i+1]['y']>metrics[i]['y'] for i in range(3));assert checks['mobile_metric_stacking']
        checks['mobile_metric_clipping']=any(r['scroll']>r['w']+2 for r in metrics)
        boxes=[mobile.get_by_test_id('stPlotlyChart').nth(i).bounding_box() for i in range(4)]
        checks['mobile_chart_stacking']=all(boxes[i+1]['y']>boxes[i]['y'] for i in range(3));assert checks['mobile_chart_stacking']
        save();capture(mobile,'payroll_mobile.png',390)
        mobile.get_by_test_id('stPlotlyChart').nth(3).screenshot(path=str(args.screenshots/'payroll_roles_mobile.png'))
        assert not any(c['collisions'] for c in checks['mobile_charts'])
        assert not checks['mobile_charts'][3]['legendOverlapsBars']
        assert not checks['mobile_metric_clipping']
        checks['previous_dashboards']={}
        smoke=browser.new_page(viewport=dict(width=1440,height=1000))
        smoke.on('pageerror',lambda e:errors.append(str(e)))
        smoke.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        smoke.goto(args.url,timeout=60000)
        for name,count in [('Workforce & headcount',6),('Attendance & leave trends',8),('Attrition Analytics',7),('Team Productivity',6)]:
            # Use the actual app navigation. Direct subpage reloads make this
            # Streamlit version probe a false page-prefixed server base URL.
            smoke.get_by_role('link',name=name,exact=True).click()
            expect(smoke.get_by_role('heading',name=name,exact=True,level=1)).to_be_visible(timeout=240000)
            expect(smoke.get_by_test_id('stPlotlyChart')).to_have_count(count,timeout=240000)
            smoke.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=240000)
            expect(smoke.get_by_test_id('stException')).to_have_count(0)
            checks['previous_dashboards'][name]=dict(charts=count,metrics=smoke.get_by_test_id('stMetricValue').all_text_contents())
            save()
        checks['browser_errors']=errors;save()
        if errors:print(json.dumps(dict(browser_errors=errors)),flush=True)
        assert not errors
        browser.close()
    save();print(json.dumps({k:v for k,v in checks.items() if not k.endswith('charts')},indent=2))


if __name__=='__main__':main()
