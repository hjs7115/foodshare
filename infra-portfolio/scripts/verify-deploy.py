#!/usr/bin/env python3
import subprocess, pathlib, os, json, time, urllib.request, datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
EV=ROOT/'evidence'; EV.mkdir(exist_ok=True)
results=[]
def run(args,env=None):
    p=subprocess.run(args,text=True,capture_output=True,env=env)
    with (EV/'deployment.log').open('a') as f: f.write(f'\n{datetime.datetime.now(datetime.timezone.utc).isoformat()} {args}\n{p.stdout}{p.stderr}\nexit={p.returncode}\n')
    return p
def record(name,ok,**kwargs):
    results.append(dict(test=name,passed=bool(ok),**kwargs)); (EV/'deploy-results.json').write_text(json.dumps(results,indent=2)); print(results[-1],flush=True); assert ok,results[-1]
env=os.environ.copy(); env['BACKEND_IMAGE']='fs-lab-backend:3f78cdb'
dc=['docker','compose','-f',str(ROOT/'compose.deploy.yml')]
p=run(dc+['up','-d','--wait','db'],env); record('Deployment DB ready',p.returncode==0)
db_id=run(dc+['ps','-q','db'],env).stdout.strip()
start=time.perf_counter(); p=run(['bash',str(ROOT/'scripts/deploy.sh'),'fs-lab-backend:3f78cdb'],env)
record('FoodShare healthy deployment',p.returncode==0,elapsed_s=round(time.perf_counter()-start,3),exit_code=p.returncode)
previous=(ROOT/'state/current-image').read_text().strip()
p=run(['docker','build','-t','fs-lab-backend:broken','-f',str(ROOT/'Dockerfile.broken'),str(ROOT)])
record('Fault image built',p.returncode==0)
env['HEALTH_ATTEMPTS']='5'; env['HEALTH_INTERVAL']='1'
start=time.perf_counter(); p=run(['bash',str(ROOT/'scripts/deploy.sh'),'fs-lab-backend:broken'],env)
record('Bad deployment rejected and automatically rolled back',p.returncode==10 and 'ROLLBACK_OK' in p.stdout,total_failure_and_recovery_s=round(time.perf_counter()-start,3),exit_code=p.returncode)
actual=run(['docker','inspect','--format','{{.Image}}',run(dc+['ps','-q','backend'],env).stdout.strip()]).stdout.strip()
record('Rollback restores exact immutable image',actual==previous and (ROOT/'state/current-image').read_text().strip()==previous,image_id=actual)
record('Database container unchanged',run(dc+['ps','-q','db'],env).stdout.strip()==db_id)
p=run(['flock',str(ROOT/'state/deploy.lock'),'bash','-c',f'bash "{ROOT}/scripts/deploy.sh" fs-lab-backend:3f78cdb'],env)
record('Concurrent deployment rejected',p.returncode==75,exit_code=p.returncode)
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
for path in ['/','/api/posts']:
    with opener.open('http://127.0.0.1:18081'+path) as r:
        body=r.read().decode(); record('Final HTTP '+path,r.status==200,status=r.status,body=body[:400])
p=run(dc+['logs','--no-color','backend'],env); (EV/'backend-recovered.log').write_text(p.stdout+p.stderr)
print('DEPLOYMENT INTEGRATION ASSERTIONS PASSED',flush=True)
