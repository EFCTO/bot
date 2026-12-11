# Tarak Wiki 운영 배포

## 범위와 전제

Linux + systemd 서버, Git 및 Python 3(venv/pip 지원), curl, sudo,
util-linux(runuser/flock)가 필요합니다. 서버 관리자 승인 하에 실행하세요.
Debian/Ubuntu에서는 python3-venv 패키지가 추가로 필요할 수 있습니다.
설치 스크립트는 GNU/Linux 명령어를 사용합니다.
Cloudflare 또는 Nginx가 같은 호스트 네트워크에 있다는 전제입니다.
컨테이너에서 실행 중이라면 네트워크 설정을 별도로 검토해야 합니다.

## 최초 설치

검토한 main 커밋을 일반 배포 계정으로 체크아웃합니다.
이미 봇이 설치된 경로는 사용하지 않습니다.

```sh
git clone --branch main https://github.com/EFCTO/bot.git ~/tarak-wiki-src
cd ~/tarak-wiki-src
sudo bash wiki/deploy/deploy.sh
```

스크립트는 현재 HEAD의 추적된 wiki/ 파일만 별도 릴리스에 설치하고,
가상환경을 생성하여 의존성을 설치하며 기존 HTTP 테스트를 실행합니다.
검증을 통과한 뒤 current 심볼릭 링크를 교체하고 systemd 서비스를 등록/재시작합니다.
헬스체크에 실패하면 이전 릴리스로 복귀를 시도합니다.
최초 설치 시 다른 서비스가 8095 포트를 사용하면 중단합니다.
기존에 수동 설치된 다른 tarak-wiki.service는 자동으로 덮어쓰지 않습니다.

설치 위치: /opt/tarak-wiki/releases/ 및 /opt/tarak-wiki/current.
실행 계정: systemd DynamicUser (봇 계정, root와 분리).
실행 코드는 읽기 전용이며 127.0.0.1:8095에만 바인딩합니다.
배포 계정은 sudo 권한이 필요하고, 의존성 설치 및 테스트는 해당 일반 계정으로 수행합니다.
신뢰하는 커밋만 배포하세요. 이 스크립트를 일반 Wiki 사용자에게 sudo로 위임하지 마세요.

## 업데이트

```sh
cd ~/tarak-wiki-src
git pull --ff-only origin main
sudo bash wiki/deploy/deploy.sh
```

기존 릴리스는 자동 삭제하지 않습니다. 디스크 사용량을 점검하고,
현재 및 복구에 필요한 릴리스를 제외한 오래된 릴리스를 관리자가 정리하세요.
실패한 준비 릴리스도 남을 수 있습니다.
unit 파일 변경이 필요한 경우 관리자가 차이를 검토 후 수동으로 교체해야 합니다.

## 운영 확인

```sh
systemctl status tarak-wiki --no-pager
journalctl -u tarak-wiki -n 100 --no-pager
curl --noproxy '*' -fsS http://127.0.0.1:8095/health
cat /opt/tarak-wiki/current/REVISION
```

재시작: sudo systemctl restart tarak-wiki
중지: sudo systemctl stop tarak-wiki
자동 시작 해제: sudo systemctl disable --now tarak-wiki

## 도메인 연결 (관리자 작업, 둘 중 하나)

### Cloudflare Tunnel

Cloudflare Zero Trust의 기존 Tunnel에 Published application route를 추가:
hostname = wiki.tarakbot.xyz, service = HTTP, URL = 127.0.0.1:8095.
기존 Dashboard route를 유지합니다. DNS 및 TLS 상태를 확인하세요.
로컬 관리 터널이라면 cloudflared.yml.example의 hostname 규칙만 기존 ingress에
합치고 catch-all 앞에 둡니다. 기존 설정 전체를 이 예시로 교체하지 마세요.
터널 UUID, 토큰, 인증서는 레포에 저장하지 않습니다.

### 일반 DNS + Nginx

wiki 서브도메인 A 레코드를 실제 서버 IPv4 주소로 설정합니다.
IPv6를 실제 사용하는 경우에만 AAAA를 설정합니다.
nginx.conf.example을 검토 후 별도 virtual host로 활성화합니다.
기존 dash 설정은 수정하지 않습니다. nginx -t 성공 후에만 reload합니다.
DNS/방화벽/인증서 발급 조건을 충족하면 certbot --nginx -d wiki.tarakbot.xyz
등 기존 운영 방식에 맞게 HTTPS를 활성화합니다.
8095 포트를 인터넷에 직접 개방할 필요가 없습니다.

### 최종 확인

```sh
curl -fsS https://wiki.tarakbot.xyz/health
curl -fsS https://wiki.tarakbot.xyz/ >/dev/null
```

DNS 변경, 서버 설치, TLS 발급, 운영 테스트는 실제 관리자가 수행해야 합니다.
현재는 공개 읽기 전용 Wiki입니다. OAuth2 및 제한 문서는 별도 보안 구현 후 배포합니다.
공개 저장소에 제한 문서, 토큰 또는 권한 DB를 커밋하지 마세요.
