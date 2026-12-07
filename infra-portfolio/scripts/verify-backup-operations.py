#!/usr/bin/env python3
"""Exercise cron, retention, locking, and a genuinely full isolated tmpfs."""
import pathlib, subprocess, time, os, json, tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]; EV=ROOT/'evidence'
results=[]
def run(args,env=None):
    p=subprocess.run(args,text=True,capture_output=True,env=env)
    with (EV/'backup-operations.log').open('a') as f:f.write(f'{args}\n{p.stdout}{p.stderr}exit={p.returncode}\n')
    return p
def record(test,ok,**data):
    row=dict(test=test,passed=bool(ok),**data); results.append(row)
    (EV/'backup-operations.json').write_text(json.dumps(results,indent=2)); print(row,flush=True); assert ok,row
backup=ROOT/'scripts/backup.sh'
p=run(['flock',str(ROOT/'backups/.backup.lock'),'bash',str(backup)])
record('Backup concurrent execution rejected',p.returncode==75,exit_code=p.returncode)
old=ROOT/'backups/foodshare_lab_retention_fixture.sql'; old.write_text('retention fixture')
os.utime(old,(time.time()-9*86400,time.time()-9*86400))
keep=ROOT/'backups/unrelated-retention-fixture.txt'; keep.write_text('must keep')
os.utime(keep,(time.time()-9*86400,time.time()-9*86400))
p=run(['bash',str(backup)])
record('Retention deletes only old lab backups after success',p.returncode==0 and not old.exists() and keep.exists())
with tempfile.TemporaryDirectory(prefix='fs-backup-full-') as tmp:
    p=run(['sudo','mount','-t','tmpfs','-o','size=64k,mode=0777','tmpfs',tmp]); assert p.returncode==0,p.stderr
    try:
        pathlib.Path(tmp,'filler').write_bytes(b'x'*(64*1024))
        env=os.environ.copy();env['BACKUP_DIR']=tmp
        p=run(['bash',str(backup)],env)
        record('Full backup filesystem rejected',p.returncode!=0 and not list(pathlib.Path(tmp).glob('*.partial')) and not list(pathlib.Path(tmp).glob('*.sql')),exit_code=p.returncode,isolated_tmpfs_bytes=65536)
    finally: run(['sudo','umount',tmp])
# Install a dedicated one-minute cron entry only on this disposable Actions runner.
# Existing crontabs remain untouched. Remove exactly this job in finally.
job=pathlib.Path('/etc/cron.d/fs-portfolio-verification')
assert not job.exists()
entry=f'SHELL=/bin/bash\nPATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n* * * * * runner /bin/bash {backup} >> {EV}/cron.log 2>&1\n'
tmp=ROOT/'cron.verification';tmp.write_text(entry)
start=time.time()
try:
    assert run(['sudo','cp',str(tmp),str(job)]).returncode==0
    assert run(['sudo','chmod','644',str(job)]).returncode==0
    assert run(['sudo','systemctl','start','cron']).returncode==0
    (EV/'cron-installed.txt').write_text(entry)
    for _ in range(80):
        log=EV/'cron.log'
        if log.exists() and 'BACKUP_OK' in log.read_text():break
        time.sleep(1)
    log=EV/'cron.log'
    record('Real cron-triggered backup completed',log.exists() and 'BACKUP_OK' in log.read_text(),wait_s=round(time.time()-start,3),verification_schedule='every minute; removed after test',operational_schedule_example='daily 03:00 in configured server timezone')
finally:
    run(['sudo','rm','-f',str(job)])
    tmp.unlink(missing_ok=True)
