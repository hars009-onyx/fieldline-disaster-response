"""Local-only Fieldline server. One bounded video job at a time; no cloud upload."""
import argparse, importlib.util, json, re, shutil, subprocess, sys, tempfile, threading, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from video_engine import parse_start

ROOT=Path(__file__).resolve().parent
MAX_VIDEO=250*1024*1024
MAX_CONFIG=4*1024*1024

class State:
    def __init__(self, workspace, weights, device):
        self.workspace=Path(workspace); self.weights=weights; self.device=device
        self.lock=threading.Lock(); self.job=None
    def run(self, job):
        folder=job['folder']
        try:
            with (folder/'worker.log').open('wb') as log:
                subprocess.run([sys.executable,str(ROOT/'video_engine.py'),'--video',str(folder/'input.video'),'--out',str(folder),'--weights',str(self.weights),'--config',str(folder/'config.json'),'--device',self.device],cwd=ROOT,stdout=log,stderr=log,check=True,timeout=3600)
            with self.lock: job['status']='complete'
        except Exception:
            with self.lock: job['status']='failed'; job['message']='Inference failed. Check terminal prerequisites, calibration and video; download worker log for details.'
        finally: (folder/'input.video').unlink(missing_ok=True)

class Handler(BaseHTTPRequestHandler):
    server_version='FieldlineLocal/3'
    def allowed(self):
        host=self.headers.get('Host','')
        origin=self.headers.get('Origin')
        return host in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'} and (not origin or origin in {'http://'+host}) and self.headers.get('Sec-Fetch-Site','none') in {'same-origin','none'}
    def send_json(self, code, data):
        body=json.dumps(data,allow_nan=False).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
    def body(self, maximum):
        length=int(self.headers.get('Content-Length','0'))
        if not 0<length<=maximum: raise ValueError('Invalid upload size.')
        return length
    def send_file(self, path, content_type):
        if not path.is_file(): return self.send_json(404,{'error':'Not available'})
        size=path.stat().st_size; start=0; end=size-1; partial=False
        if self.headers.get('Range') and size:
            m=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers['Range'])
            if not m or int(m[1])>=size or (m[2] and int(m[2])<int(m[1])): return self.send_json(416,{'error':'Unsupported range'})
            start=int(m[1]);end=min(size-1,int(m[2])) if m[2] else size-1;partial=True
        self.send_response(206 if partial else 200);self.send_header('Content-Type',content_type);self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store');self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(max(0,end-start+1)))
        if partial:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.end_headers()
        with path.open('rb') as f:
            f.seek(start);remaining=end-start+1
            while remaining>0:
                data=f.read(min(65536,remaining))
                if not data:break
                self.wfile.write(data);remaining-=len(data)
    def do_GET(self):
        if not self.allowed():return self.send_json(403,{'error':'Local origin only'})
        path=urlsplit(self.path).path; state=self.server.state
        if path in ('/','/index.html'):return self.send_file(ROOT/'index.html','text/html; charset=utf-8')
        if path=='/api/health':return self.send_json(200,{'ready':state.weights.is_file() and all(importlib.util.find_spec(m) is not None for m in ('ultralytics','cv2')),'model':state.weights.name})
        m=re.fullmatch(r'/api/jobs/([a-f0-9]{32})(?:/(annotated\.mp4|observations\.json|detections\.json|worker\.log))?',path)
        if not m:return self.send_json(404,{'error':'Not found'})
        with state.lock:
            j=state.job
            if not j or j['id']!=m[1]:return self.send_json(404,{'error':'Job not found'})
            folder=j['folder']; status=j['status']; data={'id':j['id'],'status':status,'message':j.get('message','')}
        if m[2]:
            if status not in ('complete','failed') or (status=='failed' and m[2]!='worker.log'):return self.send_json(409,{'error':'Not ready'})
            return self.send_file(folder/m[2],{'annotated.mp4':'video/mp4','worker.log':'text/plain; charset=utf-8'}.get(m[2],'application/json'))
        for file,key in [('progress.json','progress'),('summary.json','summary')]:
            try:data[key]=json.loads((folder/file).read_text())
            except (OSError,ValueError):pass
        return self.send_json(200,data)
    def do_POST(self):
        if not self.allowed() or self.headers.get('X-Fieldline')!='local':return self.send_json(403,{'error':'Local app only'})
        state=self.server.state;path=urlsplit(self.path).path
        try:
            if path=='/api/jobs':
                if not state.weights.is_file() or not all(importlib.util.find_spec(m) is not None for m in ('ultralytics','cv2')):return self.send_json(409,{'error':'Install inference dependencies and model weights first.'})
                config=json.loads(self.rfile.read(self.body(MAX_CONFIG)))
                if not isinstance(config,dict):raise ValueError('Invalid configuration')
                parse_start(config.get('start'))
                if config.get('camera') and not isinstance(config['camera'],dict):raise ValueError('Invalid calibration JSON')
                with state.lock:
                    if state.job and state.job['status'] in ('uploading','processing'):return self.send_json(409,{'error':'An inference job is already running'})
                    if state.job:shutil.rmtree(state.job['folder'],ignore_errors=True)
                    identifier=uuid.uuid4().hex;folder=state.workspace/identifier;folder.mkdir();(folder/'config.json').write_text(json.dumps(config,allow_nan=False));state.job={'id':identifier,'folder':folder,'status':'awaiting_video'}
                return self.send_json(201,{'id':identifier})
            m=re.fullmatch(r'/api/jobs/([a-f0-9]{32})/video',path)
            if not m:return self.send_json(404,{'error':'Not found'})
            length=self.body(MAX_VIDEO)
            with state.lock:
                j=state.job
                if not j or j['id']!=m[1] or j['status']!='awaiting_video':return self.send_json(409,{'error':'Invalid job state'})
                j['status']='uploading'
            try:
                self.connection.settimeout(60)
                with (j['folder']/'input.video').open('wb') as out:
                    while length:
                        data=self.rfile.read(min(length,65536))
                        if not data:raise ValueError('Incomplete upload')
                        out.write(data);length-=len(data)
                with state.lock:j['status']='processing'
                threading.Thread(target=state.run,args=(j,),daemon=True).start()
            except Exception:
                with state.lock:j['status']='failed'
                raise
            return self.send_json(202,{'id':j['id'],'status':'processing'})
        except (ValueError,TypeError,OSError,AttributeError) as exc:return self.send_json(400,{'error':str(exc)[:200]})


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--port',type=int,default=8000);parser.add_argument('--weights',default='models/yolo11n.pt');parser.add_argument('--device',choices=['cpu','0','mps'],default='cpu');args=parser.parse_args()
    weights=Path(args.weights).resolve()
    with tempfile.TemporaryDirectory(prefix='fieldline-') as temp:
        server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler);server.state=State(temp,weights,args.device)
        print(f'Fieldline: http://127.0.0.1:{args.port} | Model: {weights}',flush=True)
        if not weights.is_file():print('Model absent. Run python setup_model.py first.',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
        finally:server.server_close()

if __name__=='__main__':main()
