import subprocess as sp,os,time,json,pathlib,urllib.request,shutil,fcntl
P=pathlib.Path
base=P.home()/'bantting-ops'
os.chdir(base)
lock=open('release.lock','w')
fcntl.flock(lock,fcntl.LOCK_EX)
root=P.home()/'foodshare'
repo=P.home()/'foodshare-new'
def run(*args):sp.run(args,check=True)
def out(*args):return sp.check_output(args,text=True).strip()
def git(*args):return out('git','-C',repo,*args)
def image(name):return out('docker','inspect','-f','{{.Image}}',name)
dc=['docker','compose','-p','foodshare','--project-directory',root,'--env-file',root/'.env.docker','-f',root/'docker-compose.production.yml','-f',base/'images.yml']
def configure(ids):
 P('images.yml').write_text('services:\n'+''.join('  '+k+':\n    image: '+v+'\n' for k,v in ids.items()))
def check(host,port,path):
 for _ in range(60):
  if sp.run(['docker','exec','foodshare-nginx','wget','-T','4','-qO','/dev/null',f'http://{host}:{port}{path}']).returncode==0:return
  time.sleep(2)
 raise RuntimeError(host+' unavailable')
def standby(ids):
 configure(ids)
 for svc in ('frontend','backend'):
  name='bantting-'+svc+'-standby'
  sp.run(['docker','rm','-f',name],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
  args=['-e','APP_SCHEDULING_ENABLED=false','-e','SPRING_JPA_HIBERNATE_DDL_AUTO=none','-e','JAVA_TOOL_OPTIONS=-Xmx220m -XX:ActiveProcessorCount=1','-e','SPRING_DATASOURCE_HIKARI_MAXIMUM_POOL_SIZE=4'] if svc=='backend' else []
  run(*dc,'run','-d','--no-deps','--name',name,*args,svc)
  run('docker','update','--restart','unless-stopped',name)
  if svc=='backend':check(name,8080,'/api/posts/page?size=1')
  else:check(name,80,'/app')
def nginx():
 conf=root/'nginx/conf.d/default.conf'
 s=conf.read_text()
 if 'bantting-backend-standby' not in s:
  P('original.conf').write_text(s)
  for role,port in [('frontend',80),('backend',8080)]:
   line=f'    server {role}:{port};'
   assert s.count(line)==1
   s=s.replace(line,f'''    zone bantting_{role} 64k;
    resolver 127.0.0.11 valid=3s ipv6=off;
    server {role}:{port} resolve max_fails=1 fail_timeout=5s;
    server bantting-{role}-standby:{port} resolve backup;''')
  conf.write_text(s)
  try:run('docker','exec','foodshare-nginx','nginx','-t')
  except Exception:
   conf.write_text(P('original.conf').read_text());raise
 run('docker','exec','foodshare-nginx','nginx','-s','reload')
def promote(ids):
 configure(ids)
 run(*dc,'up','-d','--no-deps','--no-build','backend','frontend')
 check('backend',8080,'/api/posts/page?size=1')
 check('frontend',80,'/app')
 nginx()
 time.sleep(6)
 for path in ['/app','/api/posts/page?size=1']:
  with urllib.request.urlopen('https://bantting.store'+path,timeout=15) as r:assert r.status==200
def main():
 git('fetch','origin','main')
 rev=git('rev-parse','origin/main')
 if P('current').exists() and P('current').read_text()==rev:return
 if P('failed').exists() and P('failed').read_text()==rev:
  raise RuntimeError('Release quarantined. Inspect logs before clearing failed marker.')
 url='https://api.github.com/repos/hjs7115/foodshare/actions/workflows/live.yml/runs?branch=main&event=push&head_sha='+rev
 with urllib.request.urlopen(url,timeout=20) as response:
  runs=json.load(response)['workflow_runs']
 if not runs or runs[0]['head_sha']!=rev or runs[0]['conclusion']!='success':
  print('CI not green, keeping current release',rev)
  return
 if P('current').exists() and sp.run(['git','-C',repo,'diff','--quiet',P('current').read_text(),rev,'--','.',':(exclude)ops/live/**',':(exclude)docs/**']).returncode==0:
  git('checkout','--detach',rev)
  P('current').write_text(rev)
  print('No app changes',rev)
  return
 if shutil.disk_usage('.').free<2000000000:raise RuntimeError('disk low')
 if not P('built').exists() or P('built').read_text()!=rev:
  if P('tree').exists():run('docker','run','--rm','-v',str(base/'tree')+':/clean','node:22-alpine','sh','-ec','find /clean -mindepth 1 -delete')
  P('tree').mkdir(exist_ok=True)
  with open('code.tar','wb') as f:sp.run(['git','-C',repo,'archive',rev],stdout=f,check=True)
  run('tar','xf','code.tar','-C','tree')
  try:run('bash','build.sh')
  except Exception:
   P('failed').write_text(rev)
   raise
  P('built').write_text(rev)
 git('fetch','origin','main')
 if rev!=git('rev-parse','origin/main'):raise RuntimeError('main changed')
 old={k:image('foodshare-'+k) for k in ['backend','frontend']}
 P('previous.json').write_text(json.dumps(old))
 ids={}
 for k in old:
  tag='bantting-'+k+':'+rev[:12]
  prev='bantting-'+k+':previous'
  run('docker','tag',old[k],prev)
  old[k]=prev
  if k=='backend':
   runtime='bantting-backend:runtime'
   if not P('current').exists():run('docker','tag',prev,runtime)
   copy='FROM '+runtime+'\nCOPY build/libs/*SNAPSHOT.jar /app/app.jar'
  else:
   copy='FROM nginx:1.27-alpine\nCOPY docker/frontend-nginx.conf /etc/nginx/conf.d/default.conf\nCOPY dist/ /usr/share/nginx/html/'
  P('tree/Livefile').write_text(copy+'\n')
  P('tree/.dockerignore').write_text('*\n!build/\nbuild/*\n!build/libs/\n!dist/\n!docker/\n')
  run('docker','build','-t',tag,'-f','tree/Livefile','tree')
  ids[k]=tag
 run('bash','backup.sh')
 started=False
 try:
  standby(ids)
  nginx()
  started=True
  promote(ids)
 except Exception:
  P('failed').write_text(rev)
  if started:promote(old)
  if P('current').exists():standby(old)
  raise
 git('checkout','--detach',rev)
 P('current').write_text(rev)
 print('deployed',rev)
 for role in ('backend','frontend'):
  repository='bantting-'+role
  tags=out('docker','image','ls',repository,'--format','{{.Tag}}').splitlines()
  for tag in tags:
   if len(tag)==12 and all(c in '0123456789abcdef' for c in tag) and tag!=rev[:12]:
    # The previous image remains tagged :previous, and runtime is never removed.
    sp.run(['docker','image','rm',repository+':'+tag])
if __name__=='__main__':main()
