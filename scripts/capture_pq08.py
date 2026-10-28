"""Inspect and capture the authenticated PQ-08 page with existing Edge/Playwright."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8501')
    parser.add_argument('--output',type=Path,default=Path('data/logs/pq08/browser'))
    parser.add_argument('--screenshots',type=Path,default=Path('docs/evidence/pq08'))
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True);args.screenshots.mkdir(parents=True,exist_ok=True)
    assert urlparse(args.url).hostname in ('localhost','127.0.0.1')
    evidence=json.loads(Path('data/logs/pq08/independent.json').read_text())['selections']
    checks={};errors=[]
    def metric_values(case):
        r=evidence[case]['manual']
        return [f"{r['velocity']:,}",f"{r['cycle']:.1f} days",f"{r['on_time']:.1f}%",str(r['blocked']),str(r['reopened'])]
    def ready(page):
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(6,timeout=180000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=180000)
        page.wait_for_function("()=>[...document.querySelectorAll('[data-testid=stPlotlyChart]')].every(n=>n.querySelector('.js-plotly-plot')?.data?.length)",timeout=60000)
    def enter(page):
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(args.url,timeout=60000)
        link=page.get_by_role('link',name='Team Productivity',exact=True)
        expect(link).to_be_attached(timeout=60000)
        page.goto(link.get_attribute('href'),timeout=60000)
        field=page.get_by_label('Company access token',exact=True)
        # The existing loopback-owner host may authenticate automatically.
        page.wait_for_function("()=>document.querySelector('input[type=password]')||document.querySelector('[data-testid=stMetricValue]')",timeout=180000)
        if field.count():
            field.fill(Path('data/remediation/owner_token.txt').read_text().strip());field.press('Enter')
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
            return {width:node.getBoundingClientRect().width,collisions,
                traces:plot.data.map(t=>({x:t.x,y:t.y,text:t.text,hovertemplate:t.hovertemplate,orientation:t.orientation}))};
        })''')
    def verify_specs(values,case):
        p=evidence[case]['product'];trend=p['trend'];comparison=p['comparison']
        expected=[[r['velocity'] for r in trend],[r['on_time'] for r in trend],[r['cycle'] for r in trend]]
        for i in range(3):assert values[i]['traces'][0]['y']==expected[i]
        for i,k in enumerate(('blocked','reopened','overdue')):assert values[3]['traces'][i]['y']==[r[k] for r in trend]
        for i,k in enumerate(('on_time','cycle'),4):
            assert values[i]['traces'][0]['x']==[r[k] for r in comparison]
            assert values[i]['traces'][0]['y']==[r['team_name'] for r in comparison]
        assert all(t['hovertemplate'] for v in values for t in v['traces'])
    def capture(page,name,width):
        page.set_viewport_size(dict(width=width,height=1000 if width>500 else 844));page.wait_for_timeout(700)
        height=page.get_by_test_id('stMain').evaluate('(e)=>e.scrollHeight')+80
        page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(700)
        page.get_by_test_id('stMain').evaluate('(e)=>e.scrollTop=0')
        page.screenshot(path=str(args.screenshots/name),full_page=True,
            mask=[page.get_by_label('Company access token',exact=True)],mask_color='#E7E9ED')
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        desktop=browser.new_page(viewport=dict(width=1440,height=1000));enter(desktop)
        checks['desktop_metrics']=desktop.get_by_test_id('stMetricValue').all_text_contents()
        assert checks['desktop_metrics']==metric_values('default')
        checks['desktop_charts']=specs(desktop);verify_specs(checks['desktop_charts'],'default')
        assert all(not c['collisions'] for c in checks['desktop_charts'])
        checks['desktop_overflow']=desktop.evaluate('document.documentElement.scrollWidth>innerWidth');assert not checks['desktop_overflow']
        findings=desktop.locator('[data-testid=stMarkdownContainer]').all_text_contents()
        checks['three_findings']=[s for s in findings if s.startswith(('1. ','2. ','3. '))];assert len(checks['three_findings'])==3
        capture(desktop,'team_productivity_desktop.png',1440)
        desktop.set_viewport_size(dict(width=1440,height=1000))
        # Exercise real team/sprint widgets, including empty and single-sprint scope.
        multi=desktop.get_by_test_id('stMultiSelect');multi.get_by_role('button',name='Clear all').click()
        expect(desktop.get_by_test_id('stMetricValue')).to_have_count(0,timeout=60000)
        checks['empty_sprint_selection']=True
        multi.get_by_role('combobox').fill('Sprint 38');desktop.get_by_role('option',name='Sprint 38',exact=False).click()
        multi.get_by_role('combobox').press('Escape');ready(desktop)
        expect(desktop.get_by_test_id('stMetricValue').nth(0)).to_have_text('202',timeout=60000)
        combo=desktop.get_by_test_id('stSelectbox').get_by_role('combobox')
        combo.click();combo.fill('Payments');desktop.get_by_role('option',name='Payments & Billing',exact=True).click();ready(desktop)
        expect(desktop.get_by_test_id('stMetricValue').nth(0)).to_have_text('157',timeout=60000)
        checks['payments_sprint38_metrics']=desktop.get_by_test_id('stMetricValue').all_text_contents()
        assert checks['payments_sprint38_metrics']==metric_values('payments_sprint38')
        verify_specs(specs(desktop),'payments_sprint38')
        desktop.get_by_text('Values, workload and fair-comparison context',exact=True).click()
        expect(desktop.get_by_test_id('stDataFrame')).to_have_count(2);checks['accessible_values']=True
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile)
        checks['mobile_metrics']=mobile.get_by_test_id('stMetricValue').all_text_contents()
        assert checks['mobile_metrics']==metric_values('default')
        checks['mobile_charts']=specs(mobile);verify_specs(checks['mobile_charts'],'default')
        (args.output/'inspection.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
        capture(mobile,'team_productivity_mobile.png',390)
        assert all(not c['collisions'] for c in checks['mobile_charts'])
        boxes=[mobile.get_by_test_id('stPlotlyChart').nth(i).bounding_box() for i in range(6)]
        checks['mobile_stacking']=all(boxes[i+1]['y']>boxes[i]['y'] for i in range(5));assert checks['mobile_stacking']
        checks['mobile_overflow']=mobile.evaluate('document.documentElement.scrollWidth>innerWidth');assert not checks['mobile_overflow']
        checks['browser_errors']=errors;assert not errors
        browser.close()
    (args.output/'checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in checks.items() if not k.endswith('charts')},indent=2))


if __name__=='__main__':main()
