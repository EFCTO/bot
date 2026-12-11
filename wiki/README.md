# Tarak Wiki — Phase 1

기존 Discord 봇과 독립적으로 실행되는 읽기 전용 Wiki 초기 버전입니다.
기존 봇의 실행 코드 및 권한 설정을 변경하지 않습니다.

## 로컬 실행 (레포지토리 루트에서)

```sh
python -m venv .venv
.venv/bin/python -m pip install -r wiki/requirements.txt
.venv/bin/python -m wiki.server
```

브라우저에서 http://127.0.0.1:8095/ 접속.
상태 확인: http://127.0.0.1:8095/health

## 테스트

```sh
.venv/bin/python -m unittest wiki.test_server -v
```

## 운영 배포

[systemd 설치, 업데이트, DNS/HTTPS 설정](deploy/README.md)을 참조하세요.
운영 서버에서 관리자의 승인을 얻어 독립 서비스로 배포합니다.

- 기존 dash.tarakbot.xyz 설정은 그대로 유지합니다.
- 공개 문서와 공개 정적 리소스만 구현되어 있습니다.
- Discord OAuth2, 계정/역할별 문서 접근 제어 및 !website_developer 명령은
  운영 봇의 실제 최신 코드와 권한 모델을 검토한 뒤 별도 단계에서 구현합니다.
- 공개 GitHub 레포에는 비공개 문서, Discord OAuth 비밀키, 토큰, 운영 데이터 및
  권한 DB를 커밋하지 마세요. 제한 문서는 별도의 비공개 저장소/운영 경로에 두고
  서버 측 권한 검사를 통해서만 제공해야 합니다.
