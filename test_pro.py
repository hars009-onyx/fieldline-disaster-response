import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from video_engine import prepare_camera, parse_start
from server import State, Handler

class CameraTests(unittest.TestCase):
    base=dict(width=1280,height_px=720,fx=800,fy=800,cx=640,cy=360)
    pose=dict(lat=13.006,lon=80.252,height=100,yaw=0,pitch=0,roll=0)
    def test_moving_camera_matches_nearest(self):
        c=prepare_camera({**self.base,'poses':[{'seconds':0,**self.pose},{'seconds':1,**self.pose,'lon':80.253}]},1280,720)
        self.assertEqual(c(.1)['lon'],80.252); self.assertEqual(c(.9)['lon'],80.253);self.assertIsNone(c(.5));self.assertIsNone(c(2))
    def test_static_requires_explicit_confirmation(self):
        with self.assertRaises(ValueError):prepare_camera({**self.base,**self.pose},1280,720)
        self.assertEqual(prepare_camera({**self.base,**self.pose,'stationary':True},1280,720)(3)['lat'],13.006)
    def test_dimensions(self):
        with self.assertRaises(ValueError):prepare_camera(self.base,640,480)
    def test_no_camera(self):self.assertIsNone(prepare_camera(None,1280,720)(0))
    def test_capture_timezone(self):
        with self.assertRaises(ValueError):parse_start('2026-12-01T10:00:00')
        self.assertIsNotNone(parse_start('2026-12-01T10:00:00+05:30'))

class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.state=State(self.temp.name,Path(self.temp.name)/'missing.pt','cpu');self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.url=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()
    def test_health_and_static(self):
        self.assertFalse(json.load(urlopen(self.url+'/api/health'))['ready']);self.assertIn(b'FIELDLINE',urlopen(self.url+'/').read())
    def test_missing_model_rejected(self):
        with self.assertRaises(HTTPError) as err:urlopen(Request(self.url+'/api/jobs',data=b'{}',headers={'X-Fieldline':'local','Content-Type':'application/json'}))
        self.assertEqual(err.exception.code,409)
    def test_cross_origin_rejected(self):
        with self.assertRaises(HTTPError) as err:urlopen(Request(self.url+'/api/jobs',data=b'{}',headers={'Origin':'https://evil.example','X-Fieldline':'local'}))
        self.assertEqual(err.exception.code,403)
    def test_private_file_not_served(self):
        with self.assertRaises(HTTPError) as err:urlopen(self.url+'/server.py')
        self.assertEqual(err.exception.code,404)

if __name__=='__main__':unittest.main()
