from pathlib import Path
p=Path(__file__).parent
s=(p/'index.template.html').read_text()
for token,filename in [('STYLE','style.css'),('CORE','core.js'),('LIVE','live.js'),('EXTRA','extra.js'),('APP','app.js'),('INIT','init.js')]: s=s.replace('/*'+token+'*/',(p/filename).read_text())
(p/'index.html').write_text(s,encoding='utf-8')
