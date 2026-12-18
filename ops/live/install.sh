#!/bin/bash
set -eu
cd /home/ubuntu/bantting-ops
for job in backup restore deploy; do
 case "$job" in
 backup) cmd='/bin/bash backup.sh'; schedule='OnCalendar=*-*-* 18:10:00 UTC';;
 restore) cmd='/bin/bash restore-test.sh'; schedule='OnCalendar=Sat *-*-* 19:10:00 UTC';;
 deploy) cmd='/usr/bin/python3 -u release.py'; schedule=$'OnBootSec=3min\nOnUnitInactiveSec=5min';;
 esac
 cat >"/etc/systemd/system/bantting-$job.service" <<EOF
[Unit]
Description=Bantting $job
After=docker.service network-online.target
Requires=docker.service
[Service]
Type=oneshot
User=ubuntu
WorkingDirectory=/home/ubuntu/bantting-ops
Environment=HOME=/home/ubuntu
UMask=0077
TimeoutStartSec=45min
ExecStart=$cmd
EOF
 cat >"/etc/systemd/system/bantting-$job.timer" <<EOF
[Unit]
Description=Bantting $job timer
[Timer]
$schedule
Persistent=true
AccuracySec=10s
[Install]
WantedBy=timers.target
EOF
done
systemctl daemon-reload
systemctl enable --now bantting-{backup,restore,deploy}.timer
systemctl list-timers 'bantting-*'
