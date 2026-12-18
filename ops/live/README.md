# 반띵 운영 자동화

운영 주소 https://bantting.store/app · 작업 경로 ~/bantting-ops · 배포 저장소 ~/foodshare-new · 실제 Compose 설정 ~/foodshare

## 배포
main push → GitHub Actions live.yml 검증 → EC2 타이머가 5분 간격으로 같은 SHA의 push 성공 확인 → 운영 브라우저 환경으로 다시 패키징 → DB 백업 → 예비 컨테이너 직접 검사 → Nginx 전환 준비 → 주 컨테이너 교체 → 내부 API와 외부 HTTPS 검사. 배포 직전 main이 바뀌면 다음 주기에 다시 확인한다. GitHub에는 SSH 키를 저장하지 않는다. main 쓰기 권한은 운영 배포 권한이므로 보호한다.

운영 스크립트와 docs만 변경되면 앱은 재시작하지 않는다. 운영 스크립트는 검토 후 별도 설치한다. 서버에 설치한 파일과 browser.env는 Git checkout과 분리한다. browser.env에는 공개 VITE 설정만 사용한다. 기존 런타임 이미지 bantting-backend:runtime과 태그 previous를 보존한다. Dockerfile, JRE, DB 스키마, 인프라 변경은 별도로 검토한다. 컨테이너 교체는 DB 스키마를 되돌리지 않는다.

## 점검과 복구
서버에서 아래 명령을 사용한다.

```sh
cd ~/bantting-ops
systemctl list-timers 'bantting-*'
sudo journalctl -u bantting-deploy -u bantting-backup -u bantting-restore -n 80
cat current
docker ps
bash probe.sh
sudo systemctl start bantting-backup
sudo systemctl start bantting-restore
```

교체 후 검사 실패 시 previous 이미지로 복구를 시도한다. 실패 커밋은 failed 파일에 기록된다. 원인을 고친 새 커밋을 올리거나 환경 문제를 해결한 뒤 failed를 다른 이름으로 옮기고 sudo systemctl start bantting-deploy 로 재시도한다. 배포 중지는 sudo systemctl stop bantting-deploy.timer 로 다음 실행부터 적용된다. 재개는 sudo systemctl start bantting-deploy.timer 로 한다.

매일 한국시간 03시 10분과 배포 전 ~/bantting-db 에 MySQL 앱 DB를 gzip으로 저장한다. 성공한 백업 생성 시 14일 이상 지난 파일을 정리한다. 일요일 04시 10분 최신 백업을 격리된 MySQL에 복원하고 검증한다. 운영 복구는 별도 DB에 복원 → 데이터 확인 → 쓰기 중단 및 최종 백업 → 연결 변경 순으로 진행한다. 업로드 볼륨과 비밀 설정, 다른 장비로의 백업은 포함하지 않는다.

## 한계
한 EC2에서 Nginx가 주 앱과 예비 앱으로 연결한다. 예비 백엔드는 스케줄러와 자동 DDL을 끈다. EC2, 디스크, Nginx, MySQL은 단일 장애 지점이다. WebSocket은 재접속이 필요하며 이미 전송된 쓰기 요청은 중복 실행 방지를 위해 자동 재시도를 보장하지 않는다. 서버 디스크와 메모리 및 타이머 로그를 주기적으로 확인한다.
