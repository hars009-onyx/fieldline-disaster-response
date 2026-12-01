"""Optional offline video detector. Local model weights and calibrated camera data required.
Uses a fixed camera pose for the entire clip, suitable only for a stationary UAV.
"""
import argparse, json, math
from datetime import datetime, timedelta, timezone
from pathlib import Path

def project(m,x,y):
    keys=('lat','lon','height','fx','fy','cx','cy','yaw','pitch','roll')
    if not all(k in m and isinstance(m[k],(int,float)) and math.isfinite(m[k]) for k in keys): raise ValueError('Invalid camera metadata')
    if abs(m['lat'])>89 or abs(m['lon'])>180 or min(m['height'],m['fx'],m['fy'])<=0: raise ValueError('Invalid camera metadata')
    a,b,c=(x-m['cx'])/m['fx'],-(y-m['cy'])/m['fy'],-1
    r,p,t=map(math.radians,(m['roll'],m['pitch'],m['yaw']))
    b,c=b*math.cos(r)-c*math.sin(r),b*math.sin(r)+c*math.cos(r)
    a,c=a*math.cos(p)+c*math.sin(p),-a*math.sin(p)+c*math.cos(p)
    a,b=a*math.cos(t)+b*math.sin(t),-a*math.sin(t)+b*math.cos(t)
    if c>=-.05: raise ValueError('Unreliable ground intersection')
    k=-m['height']/c; R=6371008.8
    lat=m['lat']+math.degrees(b*k/R); lon=m['lon']+math.degrees(a*k/(R*math.cos(math.radians(m['lat']))))
    if abs(lat)>90 or abs(lon)>180: raise ValueError('Projection outside valid coordinates')
    return lat,lon

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('video','weights','camera','start','out'): p.add_argument('--'+name,required=True)
    p.add_argument('--stride',type=int,default=3);p.add_argument('--size',type=int,default=640);p.add_argument('--device',default='cpu');args=p.parse_args()
    if args.stride<1 or not 160<=args.size<=1280: p.error('Invalid stride or inference size')
    for path in (args.video,args.weights,args.camera):
        if not Path(path).is_file(): p.error('Local file required: '+path)
    from ultralytics import YOLO
    import cv2
    m=json.loads(Path(args.camera).read_text()); start=datetime.fromisoformat(args.start.replace('Z','+00:00'))
    if start.tzinfo is None: p.error('Start timestamp must include timezone')
    project(m,m['cx'],m['cy']); out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    model=YOLO(args.weights);cap=cv2.VideoCapture(args.video);writer=None; frame=0; saved=0; skipped=0; limited=0
    try:
        if not cap.isOpened(): raise RuntimeError('Cannot open input video')
        fps=cap.get(cv2.CAP_PROP_FPS);w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if not math.isfinite(fps) or fps<=0 or w<=0 or h<=0: raise RuntimeError('Invalid video metadata')
        if m.get('width')!=w or m.get('height_px')!=h: raise ValueError('Camera calibration dimensions must match video')
        writer=cv2.VideoWriter(str(out/'annotated.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),fps/args.stride,(w,h))
        if not writer.isOpened(): raise RuntimeError('Cannot initialize MP4 writer')
        with (out/'detections.json').open('w') as f:
            f.write('[\n')
            while True:
                ok,img=cap.read()
                if not ok:break
                idx=frame;frame+=1
                if idx%args.stride:continue
                result=model.predict(img,imgsz=args.size,device=args.device,conf=.35,verbose=False,max_det=100)[0]
                for box in result.boxes:
                    x1,y1,x2,y2=map(float,box.xyxy[0].tolist());cls=str(result.names[int(box.cls.item())]);conf=float(box.conf.item())
                    cls='vehicle' if cls in {'car','truck','bus','motorcycle','bicycle','boat'} else cls
                    try: lat,lon=project(m,(x1+x2)/2,y2 if cls in ('person','vehicle') else (y1+y2)/2)
                    except ValueError: skipped+=1;continue
                    if saved>=10000: limited+=1;continue
                    if x2<=x1 or y2<=y1:continue
                    record={'class':cls,'bbox':[max(0,x1),max(0,y1),max(0,x2),max(0,y2)],'lat':lat,'lon':lon,'confidence':conf,'timestamp':(start+timedelta(seconds=idx/fps)).astimezone(timezone.utc).isoformat(),'zone':'Unassigned'}
                    if saved:f.write(',\n')
                    f.write(json.dumps(record,allow_nan=False));saved+=1
                writer.write(result.plot())
            f.write('\n]\n')
        print(f'{saved} observations saved; {skipped} unprojectable; {limited} beyond import cap. Review manually.')
    finally:
        cap.release()
        if writer is not None:writer.release()
if __name__=='__main__':main()
