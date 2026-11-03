"""Real-browser numerical, interaction, responsive and theme acceptance for PQ-12."""
import argparse
import csv
import json
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--url',default='http://127.0.0.1:8532')
    parser.add_argument('--theme',choices=['light','dark'],default='light');args=parser.parse_args()
    assert urlparse(args.url).hostname in ('localhost','127.0.0.1')
    out=Path('data/logs/pq12/browser')/args.theme;out.mkdir(parents=True,exist_ok=True)
    shots=Path('docs/evidence/pq12')/args.theme;shots.mkdir(parents=True,exist_ok=True)
    evidence=json.loads(Path('data/logs/pq12/independent.json').read_text(encoding='utf-8'))['selections']
    checks={};errors=[]
    money=lambda v:f'INR {D(v):,.2f}'
    pct=lambda v:f'{D(v):.2f}%'

    def ready(page,chart_count=4):
        expect(page.get_by_test_id('stException')).to_have_count(0)
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(chart_count,timeout=180000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=180000)
        page.wait_for_function("()=>[...document.querySelectorAll('[data-testid=stPlotlyChart]')].every(n=>n.querySelector('.js-plotly-plot')?.data?.length)",timeout=60000)

    def enter(page):
        page.add_init_script("window.showSaveFilePicker=async()=>{throw new Error('Use CSV download fallback')}")
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.goto(args.url,timeout=60000)
        link=page.get_by_role('link',name='Receivables & Cash Flow',exact=True);expect(link).to_be_attached(timeout=60000)
        if page.viewport_size['width']<600:page.get_by_test_id('stExpandSidebarButton').click()
        link.click()
        if page.viewport_size['width']<600 and page.get_by_test_id('stSidebarCollapseButton').is_visible():
            page.get_by_test_id('stSidebarCollapseButton').get_by_role('button').click()
        ready(page)

    def select(page,name,label):
        box=page.get_by_label(name,exact=True);box.click();box.fill(label);page.get_by_role('option',name=label,exact=True).click()
        selected=evidence['CL-001'] if name=='Client' and label!='All clients' else evidence['all']
        count=2+bool(selected['priority'])+bool(selected['totals']['settled_count'])
        page.wait_for_timeout(250);ready(page,count)

    def values(page,case):
        p=evidence[case];t=p['totals']
        expected=[money(t['open']),money(t['overdue']),pct(t['overdue_share']),f"{D(t['average_days']):.2f} days",money(t['cash_in']),money(t['cash_out'])]
        if p['client'] is None:expected.append(money(t['net']))
        expect(page.get_by_test_id('stMetricValue').nth(0)).to_have_text(expected[0],timeout=120000)
        actual=page.get_by_test_id('stMetricValue').all_text_contents();assert actual==expected,(case,actual,expected)
        specs=page.get_by_test_id('stPlotlyChart').evaluate_all('''nodes=>nodes.map(n=>{
            const p=n.querySelector('.js-plotly-plot'),r=n.getBoundingClientRect();
            return {traces:p.data.map(t=>({x:Array.from(t.x),y:Array.from(t.y),customdata:t.customdata,hovertemplate:t.hovertemplate})),
                clipped:[...n.querySelectorAll('.ytick text,.xtick text')].filter(e=>{const a=e.getBoundingClientRect();return a.width>0&&(a.left<r.left-2||a.right>r.right+2)}).map(e=>e.textContent)};
        })''')
        assert specs[0]['traces'][0]['x']==[float(D(r['amount'])) for r in p['ageing']]
        assert specs[0]['traces'][0]['y']==[r['bucket'] for r in p['ageing']]
        speed=sorted([r for r in p['behaviour'] if r['settled_count']],key=lambda r:(-D(r['average_days']),r['client_id']))[:10]
        if speed:
            for n,k in enumerate(('average_days','average_terms')):assert specs[1]['traces'][n]['x']==[float(D(r[k])) for r in speed]
            assert [r[0] for r in specs[1]['traces'][0]['customdata']]==[r['client_name'] for r in speed]
        if p['priority']:
            exposure=specs[1+bool(speed)]['traces'][0]
            assert exposure['x']==[float(D(r['overdue_balance'])) for r in p['priority'][:10]]
            assert [r[0] for r in exposure['customdata']]==[r['client_name'] for r in p['priority'][:10]]
        for k,trace in [('cash_in',0),('cash_out',1)]:assert specs[-1]['traces'][trace]['y']==[float(D(r[k])) for r in p['cash']]
        if p['client'] is None:assert specs[-1]['traces'][2]['y']==[float(D(r['net'])) for r in p['cash']]
        assert all(t['hovertemplate'] for s in specs for t in s['traces'])
        assert all(not s['clipped'] for s in specs),specs
        assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
        assert not page.get_by_test_id('stMetricValue').evaluate_all('ns=>ns.some(n=>n.scrollWidth>n.clientWidth+2)')
        body=page.locator('body').inner_text()
        for finding in p['findings']:assert finding in body
        assert 'EMP-' not in body and 'contact_email' not in body
        assert 'Open statuses: SENT, OVERDUE, PARTIALLY_PAID' in body
        assert 'Difference INR 0.00' in body or 'difference INR 0.00' in body
        # Trigger actual Plotly hover rather than relying only on serialized specs.
        chart=page.get_by_test_id('stPlotlyChart').first;chart.scroll_into_view_if_needed()
        # Plotly's transparent drag rectangle intentionally receives pointer events.
        chart.locator('.barlayer .point path').first.hover(force=True)
        expect(chart.locator('.hoverlayer')).to_contain_text(money(p['ageing'][0]['amount']))
        background=page.get_by_test_id('stApp').evaluate('e=>getComputedStyle(e).backgroundColor')
        assert background==('rgb(14, 17, 23)' if args.theme=='dark' else 'rgb(245, 246, 248)'),background
        contrasts=page.locator('[data-testid="stMetricValue"],.st-key-pq12_page h3,.st-key-pq12_page [data-testid="stCaptionContainer"] p').evaluate_all('''ns=>ns.map(n=>{
            const rgb=s=>(s.match(/[\\d.]+/g)||[]).map(Number);
            const lum=a=>a.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
            let bg=[255,255,255],opacity=1;
            for(let a=n;a;a=a.parentElement){let s=getComputedStyle(a),b=rgb(s.backgroundColor);opacity*=Number(s.opacity);
                if(b.length>=3&&(b.length<4||b[3]===1)){bg=b;break;}}
            let fg=rgb(getComputedStyle(n).color).slice(0,3).map((v,i)=>v*opacity+bg[i]*(1-opacity));
            let l=[lum(fg),lum(bg)].sort((a,b)=>b-a);return (l[0]+.05)/(l[1]+.05);
        })''')
        assert min(contrasts)>=4.5,contrasts
        return dict(kpis=actual,charts=specs,overflow=False,background=background,hover_verified=True,minimum_text_contrast=min(contrasts))

    def capture(page,name):
        old=page.viewport_size;page.set_viewport_size(dict(width=old['width'],height=page.get_by_test_id('stMain').evaluate('e=>e.scrollHeight')+100))
        page.wait_for_timeout(400);page.get_by_test_id('stMain').evaluate('e=>e.scrollTop=0')
        page.screenshot(path=str(shots/name),full_page=True);page.set_viewport_size(old);page.wait_for_timeout(600)

    def table(page,index,name):
        item=page.get_by_test_id('stDataFrame').nth(index)
        item.evaluate("e=>e.scrollIntoView({block:'center'})");page.wait_for_timeout(300);item.hover(position=dict(x=20,y=80),force=True)
        button=item.get_by_role('button',name='Download as CSV');button.hover(force=True)
        # Invoke the actual component export handler; the canvas overlays its
        # toolbar hit area. The page's explicit cash download uses a pointer click.
        with page.expect_download() as pending:button.evaluate('e=>e.click()')
        path=out/name;pending.value.save_as(str(path))
        with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,channel='chrome')
        desktop=browser.new_page(viewport=dict(width=1440,height=1000));enter(desktop)
        checks['desktop_all']=values(desktop,'all');capture(desktop,'receivables_desktop.png')
        checks['ageing_table']=table(desktop,0,'ageing.csv')
        assert [r['Outstanding INR'] for r in checks['ageing_table']]==[money(r['amount']) for r in evidence['all']['ageing']]
        queue=table(desktop,1,'collections.csv');assert queue[0]['Client']==evidence['all']['priority'][0]['client_name']
        assert [r['Overdue INR'] for r in queue]==[money(r['overdue_balance']) for r in evidence['all']['priority']]
        checks['collections_table']=queue
        select(desktop,'Cash period start','Sep 2026');checks['september']=values(desktop,'2026-09')
        select(desktop,'Cash period start','Apr 2025')
        select(desktop,'Client','Meridian Retail Pvt Ltd');checks['client']=values(desktop,'CL-001')
        capture(desktop,'receivables_client.png')
        select(desktop,'Client','All clients')
        desktop.get_by_text('Exact monthly cash values and export',exact=True).click()
        with desktop.expect_download() as pending:desktop.get_by_role('button',name='Download monthly cash values').click()
        path=out/'cash.csv';pending.value.save_as(str(path))
        with path.open(encoding='utf-8',newline='') as f:download=list(csv.DictReader(f))
        assert [r['cash_in'] for r in download]==[r['cash_in'] for r in evidence['all']['cash']]
        checks['download_months']=len(download)
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile)
        checks['mobile_all']=values(mobile,'all');capture(mobile,'receivables_mobile.png')
        select(mobile,'Cash period start','Sep 2026');checks['mobile_september']=values(mobile,'2026-09')
        desktop.close();mobile.close();browser.close()
    assert not errors,errors
    result=dict(passed=True,theme=args.theme,checks=checks,browser_errors=errors)
    (out/'checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    (shots/'browser_checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(passed=True,theme=args.theme,scenarios=list(checks),browser_errors=errors)))


if __name__=='__main__':main()
