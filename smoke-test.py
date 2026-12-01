from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
    page=browser.new_page(); errors=[]
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('https://**/*',lambda route: route.abort())
    page.set_content(Path(__file__).with_name('index.html').read_text());page.wait_for_selector('#realMap')
    assert 'Chennai' in page.locator('h1 + p').inner_text()
    assert page.locator('#realMap').inner_text().find('Open real map')>=0
    page.select_option('#region','Mumbai'); assert 'Mumbai' in page.locator('h1 + p').inner_text()
    page.get_by_role('button',name='Response planner').click()
    for k,v in {'zoneName':'Operator assessment','zoneLat':'13','zoneLon':'80','newlife':'90','newdamage':'75','newexposure':'80','newaccess':'20'}.items():page.locator('#'+k).fill(v)
    page.get_by_role('button',name='Add assessed zone').click(); assert 'Operator assessment' in page.locator('#view').inner_text()
    page.get_by_role('button',name='Reports').click(); assert page.get_by_role('button',name='GeoJSON').count()==1
    page.get_by_role('button',name='Light mode').click();assert page.locator('body').evaluate("e=>e.classList.contains('light')")
    assert not errors,errors
    browser.close()
print('Offline browser smoke test passed')
