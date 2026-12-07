#!/usr/bin/env python3
"""Real Docker/HTTP/MySQL integration tests; never synthesizes a passing result."""
import subprocess, pathlib, time, json, datetime, urllib.request, urllib.error, hashlib, os
ROOT = pathlib.Path(__file__).resolve().parents[1]
EV = ROOT / 'evidence'
EV.mkdir(exist_ok=True)
urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
DC = ['docker', 'compose', '-f', str(ROOT / 'compose.yml')]
results = []
def run(args, input=None, check=True):
    p = subprocess.run(args, input=input, text=True, capture_output=True)
    with (EV / 'commands.log').open('a') as f:
        f.write(f'\n[{datetime.datetime.now(datetime.timezone.utc).isoformat()}] {" ".join(args)}\n{p.stdout}{p.stderr}\nexit={p.returncode}\n')
    if check and p.returncode: raise RuntimeError(f'{args}: {p.stderr}')
    return p
def dc(*args, **kwargs): return run(DC + list(args), **kwargs)
def sql(service, query):
    cnf = '/tmp/root.cnf' if service == 'source-db' else '/tmp/restore.cnf'
    return dc('exec','-T',service,'mysql',f'--defaults-extra-file={cnf}','-N','-B','-e',query).stdout.strip()
def record(name, ok, **data):
    row = dict(test=name, passed=bool(ok), **data)
    results.append(row)
    print(json.dumps(row), flush=True)
    (EV/'results.json').write_text(json.dumps(results, indent=2))
    assert ok, row
def request():
    start=time.perf_counter()
    try:
        with urllib.request.urlopen('http://127.0.0.1:18080/',timeout=5) as r:
            code, body, upstream = r.status, r.read().decode().strip(), r.headers.get('X-Upstream')
    except urllib.error.HTTPError as e: code,body,upstream=e.code,'HTTP_ERROR',e.headers.get('X-Upstream')
    except (urllib.error.URLError, TimeoutError, ConnectionError): code,body,upstream=0,'CONNECTION_FAILED',None
    row=dict(timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(), status=code, body=body, upstream=upstream, elapsed_ms=round((time.perf_counter()-start)*1000,3))
    with (EV/'requests.jsonl').open('a') as f: f.write(json.dumps(row)+'\n')
    return row
def batch(n=30): return [request() for _ in range(n)]
def ha():
    dc('exec','-T','lb','nginx','-t')
    r=batch(); record('HA normal distribution',all(x['status']==200 for x in r) and {x['body'] for x in r}=={'WEB-A','WEB-B'},requests=30,distribution={k:sum(x['body']==k for x in r) for k in ['WEB-A','WEB-B']})
    for failed,survivor in [('web-a','WEB-B'),('web-b','WEB-A')]:
        start=time.perf_counter(); dc('stop','-t','1',failed); stopped=time.perf_counter()
        r=batch(); record(f'HA {failed} down', all(x['status']==200 and x['body']==survivor for x in r),requests=30,successes=sum(x['status']==200 for x in r),first_probe_ms=r[0]['elapsed_ms'],stop_command_ms=round((stopped-start)*1000,3),max_latency_ms=max(x['elapsed_ms'] for x in r))
        dc('start',failed); time.sleep(4); r=batch()
        record(f'HA {failed} rejoin', {x['body'] for x in r}=={'WEB-A','WEB-B'} and all(x['status']==200 for x in r),requests=30,wait_before_probe_s=4)
    dc('stop','-t','1','web-a','web-b'); r=batch(5)
    record('HA both backends down',all(x['status'] in (502,504) for x in r),statuses=[x['status'] for x in r])
    dc('start','web-a','web-b'); time.sleep(4)
    dc('stop','-t','1','lb'); r=request(); record('HA load balancer SPOF',r['status']==0,status=r['status'])
    dc('start','lb'); time.sleep(2); record('HA final recovery',request()['status']==200)
    p=dc('logs','--no-color','lb'); (EV/'nginx.log').write_text(p.stdout+p.stderr)
def setup_db():
    for service,path,user,password in [('source-db','/tmp/root.cnf','root','lab-only-root-password'),('source-db','/tmp/backup.cnf','backup','lab-only-backup-password'),('restore-db','/tmp/restore.cnf','root','lab-only-restore-password')]:
        # Deliberately public fixture credentials, never production secrets.
        dc('exec','-T',service,'sh','-c',f'cat > {path} && chmod 600 {path}',input=f'[client]\nuser={user}\npassword={password}\n')
    for _ in range(90):
        try: sql('source-db','SELECT 1'); sql('restore-db','SELECT 1'); break
        except RuntimeError: time.sleep(2)
    else: raise RuntimeError('MySQL startup timed out')
def fingerprint(service):
    return sql(service,'SELECT * FROM foodshare_lab.users ORDER BY id; SELECT * FROM foodshare_lab.posts ORDER BY id;')
def db():
    setup_db()
    before=fingerprint('source-db'); (EV/'db-before.tsv').write_text(before+'\n')
    start=time.perf_counter(); p=run(['bash',str(ROOT/'scripts/backup.sh')]); elapsed=time.perf_counter()-start
    (EV/'backup.log').write_text(p.stdout+p.stderr)
    backups=sorted((ROOT/'backups').glob('*.sql')); backup=backups[-1]
    record('DB backup created',backup.stat().st_size>0,elapsed_s=round(elapsed,3),bytes=backup.stat().st_size,file=backup.name)
    start=time.perf_counter(); run(['bash',str(ROOT/'scripts/restore.sh'),str(backup)]); restored=fingerprint('restore-db')
    record('DB independent restore exact match',before==restored,elapsed_s=round(time.perf_counter()-start,3),rows_users=3,rows_posts=4,sha256=hashlib.sha256(before.encode()).hexdigest())
    sql('restore-db','DELETE FROM foodshare_lab.posts;'); record('DB deletion injected',sql('restore-db','SELECT COUNT(*) FROM foodshare_lab.posts')=='0')
    start=time.perf_counter(); run(['bash',str(ROOT/'scripts/restore.sh'),str(backup)]); restored=fingerprint('restore-db')
    (EV/'db-restored.tsv').write_text(restored+'\n')
    record('DB deletion recovery',before==restored,recovery_including_validation_s=round(time.perf_counter()-start,3))
    corrupt=ROOT/'backups/corrupt.sql'; corrupt.write_bytes(backup.read_bytes()+b'\nCORRUPTED\n')
    checksum=hashlib.sha256(backup.read_bytes()).hexdigest(); corrupt.with_suffix('.sql.sha256').write_text(checksum+'  corrupt.sql\n')
    p=run(['bash',str(ROOT/'scripts/restore.sh'),str(corrupt)],check=False)
    record('DB corruption rejected before restore',p.returncode!=0 and fingerprint('restore-db')==before,exit_code=p.returncode)
    count=len(list((ROOT/'backups').glob('foodshare_lab_*.sql')))
    p=run(['env','BACKUP_CONFIG=/tmp/nonexistent.cnf','bash',str(ROOT/'scripts/backup.sh')],check=False)
    record('DB invalid credentials/config rejected',p.returncode!=0 and len(list((ROOT/'backups').glob('foodshare_lab_*.sql')))==count and not list((ROOT/'backups').glob('*.partial')),exit_code=p.returncode)
    p=dc('exec','-T','source-db','mysql','--defaults-extra-file=/tmp/backup.cnf','-e','DELETE FROM foodshare_lab.posts;',check=False)
    record('DB backup user cannot delete',p.returncode!=0 and fingerprint('source-db')==before,exit_code=p.returncode)
    backup_epoch=time.time(); time.sleep(1)
    sql('source-db',"INSERT INTO foodshare_lab.posts VALUES (5,1,'after-backup',1)")
    run(['bash',str(ROOT/'scripts/restore.sh'),str(backup)])
    record('DB post-backup write lost without PITR',sql('source-db','SELECT COUNT(*) FROM foodshare_lab.posts')=='5' and sql('restore-db','SELECT COUNT(*) FROM foodshare_lab.posts')=='4',lost_rows=1,explanation='Full dump restores backup snapshot, not post-backup writes; no PITR configured.')
    sql('source-db','DELETE FROM foodshare_lab.posts WHERE id=5')
if __name__=='__main__':
    ha(); db()
    dc('ps'); print('ALL INTEGRATION ASSERTIONS PASSED',flush=True)
