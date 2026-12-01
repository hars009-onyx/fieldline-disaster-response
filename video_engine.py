"""Sequential real YOLO inference. No synthetic detections or coordinates."""
import argparse
import bisect
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import subprocess
from infer import project


def parse_start(value):
    if not value:
        return None
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Capture time needs an explicit timezone.')
    return result


def prepare_camera(config, width, height):
    """Static calibration or timestamped poses. Never extrapolate missing poses."""
    if not config:
        return lambda _: None
    if config.get('width') != width or config.get('height_px') != height:
        raise ValueError('Calibration width and height_px must match the video.')
    intrinsic = {k: config[k] for k in ('fx', 'fy', 'cx', 'cy')}
    if 'poses' not in config:
        if config.get('stationary') is not True:
            raise ValueError('For fixed pose, explicitly set stationary=true; otherwise supply poses.')
        camera = {**intrinsic, **{k: config[k] for k in ('lat','lon','height','yaw','pitch','roll')}}
        project(camera, camera['cx'], camera['cy'])
        return lambda _: camera
    poses = config['poses']
    if not isinstance(poses, list) or not 1 <= len(poses) <= 20000:
        raise ValueError('Provide 1–20,000 timestamped camera poses.')
    times, cameras = [], []
    for p in poses:
        t = p['seconds']
        if not isinstance(t, (int, float)) or not math.isfinite(t) or t < 0 or (times and t <= times[-1]):
            raise ValueError('Pose times must be finite, nonnegative and strictly increasing.')
        camera = {**intrinsic, **{k: p[k] for k in ('lat','lon','height','yaw','pitch','roll')}}
        # A camera pointing at horizon can still have usable rays; validate numeric metadata separately.
        if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in camera.values()) or abs(camera['lat'])>89 or abs(camera['lon'])>180 or min(camera['height'],camera['fx'],camera['fy'])<=0:
            raise ValueError('Invalid pose or calibration.')
        times.append(t); cameras.append(camera)
    tolerance = config.get('max_pose_gap_seconds', .25)
    if not isinstance(tolerance,(int,float)) or not .01 <= tolerance <= 1:
        raise ValueError('Pose tolerance must be 0.01–1 second.')
    def lookup(t):
        i = bisect.bisect_left(times, t)
        candidates = [j for j in (i-1,i) if 0 <= j < len(times)]
        j = min(candidates, key=lambda j: abs(times[j]-t))
        return cameras[j] if abs(times[j]-t) <= tolerance else None
    return lookup


def run(video, output, weights, config, device='cpu'):
    import cv2
    from ultralytics import YOLO
    out = Path(output)
    out.mkdir(exist_ok=True)
    start = parse_start(config.get('start'))
    calibration = config.get('camera')
    if calibration and start is None:
        raise ValueError('Capture start time is required for georeferenced observations.')
    stride = config.get('stride', 3)
    if type(stride) is not int or not 1 <= stride <= 15:
        raise ValueError('Frame stride must be 1–15.')
    cap = cv2.VideoCapture(str(video)); writer = None; raw = out/'annotated-raw.mp4'
    frame = 0; sampled = 0; detected = 0; located = 0; dropped = 0
    try:
        if not cap.isOpened(): raise ValueError('Cannot decode video.')
        fps = cap.get(cv2.CAP_PROP_FPS); w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if not math.isfinite(fps) or not 0 < fps <= 240 or not 0 < w <= 4096 or not 0 < h <= 4096 or w*h > 9000000:
            raise ValueError('Unsupported video dimensions or frame rate (max approximately 4K).')
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not math.isfinite(total) or total <= 0 or total/fps > 600:
            raise ValueError('Video must have a readable duration of at most 10 minutes.')
        lookup = prepare_camera(calibration, w, h)
        model = YOLO(str(weights), task='detect')
        scale = min(1, 1280/max(w,h)); ow = max(2,int(w*scale)//2*2); oh = max(2,int(h*scale)//2*2)
        writer = cv2.VideoWriter(str(raw),cv2.VideoWriter_fourcc(*'mp4v'),fps/stride,(ow,oh))
        if not writer.isOpened(): raise RuntimeError('Video encoder unavailable.')
        with (out/'observations.json').open('w',encoding='utf8') as observations, (out/'detections.json').open('w',encoding='utf8') as geodata:
            observations.write('['); geodata.write('[')
            while frame < min(int(fps*600)+1,144001):
                ok,img=cap.read()
                if not ok: break
                idx=frame; frame+=1
                if idx%stride: continue
                sampled+=1; seconds=idx/fps; pose=lookup(seconds)
                result=model.predict(img,imgsz=640,device=device,conf=.35,verbose=False,max_det=100)[0]
                for box in result.boxes:
                    x1,y1,x2,y2=map(float,box.xyxy[0].tolist()); x1=max(0,x1); y1=max(0,y1); x2=min(w,x2); y2=min(h,y2)
                    if not all(map(math.isfinite,(x1,y1,x2,y2))) or x2<=x1 or y2<=y1: continue
                    if detected>=10000: dropped+=1; continue
                    label=str(result.names[int(box.cls.item())]); confidence=float(box.conf.item())
                    kind='vehicle' if label in {'car','truck','bus','motorcycle','bicycle','boat'} else label
                    record={'class':kind,'model_class':label,'bbox':[x1,y1,x2,y2],'confidence':confidence,'frame':idx,'seconds':seconds,'timestamp':(start+timedelta(seconds=seconds)).astimezone(timezone.utc).isoformat() if start else None}
                    if pose is not None:
                        try: record['lat'],record['lon']=project(pose,(x1+x2)/2,y2 if kind in ('person','vehicle') else (y1+y2)/2)
                        except ValueError: pass
                    if detected: observations.write(',\n')
                    observations.write(json.dumps(record,allow_nan=False)); detected+=1
                    if 'lat' in record:
                        if located: geodata.write(',\n')
                        geodata.write(json.dumps(record,allow_nan=False)); located+=1
                writer.write(cv2.resize(result.plot(),(ow,oh)))
                if sampled%10==0:
                    tmp=out/'progress.tmp'; tmp.write_text(json.dumps({'percent':min(99,round(100*frame/total)),'frames':sampled,'detections':detected})); tmp.replace(out/'progress.json')
            observations.write(']'); geodata.write(']')
    finally:
        cap.release()
        if writer is not None: writer.release()
    if not sampled: raise ValueError('No decodable video frames.')
    ffmpeg=shutil.which('ffmpeg')
    if ffmpeg:
        subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y','-i',str(raw),'-c:v','libx264','-preset','fast','-crf','24','-pix_fmt','yuv420p','-movflags','+faststart',str(out/'annotated.mp4')],check=True,timeout=600)
        raw.unlink()
    else: raw.rename(out/'annotated.mp4')
    (out/'summary.json').write_text(json.dumps({'frames':sampled,'detections':detected,'georeferenced':located,'truncated':dropped,'model':Path(weights).name,'capture_time_supplied':start is not None,'browser_h264':bool(ffmpeg),'timing':'frame index / nominal FPS; constant-frame-rate footage required for accurate pose matching'}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('video','out','weights','config'): p.add_argument('--'+key,required=True)
    p.add_argument('--device',default='cpu'); a=p.parse_args()
    run(a.video,a.out,a.weights,json.loads(Path(a.config).read_text()),a.device)
