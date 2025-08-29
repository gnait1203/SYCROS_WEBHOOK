# SYCROS Grafana Webhook Adapter

Grafana Alerting에서 발생하는 알림을 받아 SYCROS Agent의 `scetm` 명령을 호출하는 웹훅 어댑터입니다.

## 기능

- ✅ Grafana 기본/커스텀 웹훅 페이로드 지원
- ✅ HMAC/Basic/Authorization 헤더 인증
- ✅ 중복 알림 방지 (deduplication)
- ✅ 동시 실행 제한 및 타임아웃 관리
- ✅ 구조화된 로깅 및 메트릭
- ✅ 헬스체크 및 준비성 확인 엔드포인트

## 빠른 시작

### 1. 의존성 설치

```bash
# uv 사용 (권장)
uv sync

# 또는 pip 사용
pip install -e .
```

### 2. 환경설정

```bash
cp .env.example .env
# .env 파일을 편집하여 설정 조정
```

### 3. 애플리케이션 실행

```bash
# uv 사용
uv run python main.py

# 또는 직접 실행
python main.py
```

### 4. 테스트

```bash
# 권한 부여
chmod +x scripts/*.sh

# 기본 테스트
./scripts/test_webhook.sh

# HMAC 인증 테스트 (HMAC_ENABLED=true인 경우)
HMAC_SECRET=your-secret ./scripts/test_hmac.sh
```

## API 엔드포인트

### POST /webhook/grafana

Grafana 웹훅을 받는 메인 엔드포인트입니다.

**요청 예시:**
```bash
curl -X POST http://localhost:8080/webhook/grafana \
  -H 'Content-Type: application/json' \
  -d @test_data/sample-firing.json
```

**응답 예시:**
```json
{
  "ok": true,
  "executed": 1,
  "message": "Successfully executed 1 alerts"
}
```

### GET /healthz

헬스체크 엔드포인트

### GET /ready

준비성 확인 엔드포인트

### GET /metrics

메트릭 및 통계 정보

## 환경설정

주요 환경변수:

| 변수 | 기본값 | 설명 |
|-----|-------|------|
| `PORT` | 8080 | 서버 포트 |
| `HMAC_ENABLED` | false | HMAC 인증 활성화 |
| `HMAC_SECRET` | - | HMAC 비밀키 |
| `SCETM_PATH` | /pkg/sycros/Agent/bin/scetm | scetm 명령어 경로 |
| `SCETM_DATA` | /pkg/sycros/Agent/scetm.dat | scetm 데이터 파일 경로 |
| `MAX_CONCURRENCY` | 4 | 최대 동시 실행 수 |
| `DEDUP_WINDOW_SEC` | 60 | 중복 방지 윈도우 (초) |

전체 설정은 `.env.example`을 참고하세요.

## 인증 방식

### 1. HMAC 인증 (권장)

```bash
# 환경변수 설정
HMAC_ENABLED=true
HMAC_SECRET=your-secret-key

# Grafana Contact Point 설정에서
# - URL: http://your-server:8080/webhook/grafana
# - HTTP Method: POST
# - Authentication: Webhook
```

### 2. Basic 인증

```bash
BASIC_USER=webhook_user
BASIC_PASS=webhook_password
```

### 3. Authorization 헤더

```bash
AUTHZ_SCHEME=Bearer
AUTHZ_TOKEN=your-token
```

## SCETM 명령 형식

각 알림에 대해 다음과 같은 형식으로 `scetm` 명령이 실행됩니다:

```bash
/pkg/sycros/Agent/bin/scetm \
  -f /pkg/sycros/Agent/scetm.dat -t \
  -d "{IP}::{Hostname}::{리소스명}::{수치}::{이벤트등급}" \
  "GRAFANA_WEBHOOK"
```

이벤트 등급 맵:
- 1: normal (resolved 상태)
- 2: warning
- 3: critical (기본값)
- 4: fatal

## 로깅

애플리케이션은 구조화된 로깅을 제공합니다:

```bash
# 텍스트 형식 (기본)
LOG_FORMAT=text
LOG_LEVEL=INFO

# JSON 형식 (프로덕션 권장)
LOG_FORMAT=json
LOG_LEVEL=INFO
```

## 배포

### systemd 서비스

```ini
[Unit]
Description=SYCROS Grafana Webhook Adapter
After=network.target

[Service]
Type=simple
User=sycros
WorkingDirectory=/opt/sycros-webhook
ExecStart=/opt/sycros-webhook/.venv/bin/python main.py
Restart=on-failure
RestartSec=5
Environment=HMAC_ENABLED=true
Environment=HMAC_SECRET=***REDACTED***
Environment=SCETM_PATH=/pkg/sycros/Agent/bin/scetm

[Install]
WantedBy=multi-user.target
```

### Docker

```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY . .
RUN pip install -e .

EXPOSE 8080
CMD ["python", "main.py"]
```

## 개발

### 프로젝트 구조

```
├── app/                    # 애플리케이션 패키지
│   ├── auth.py            # 인증 관련
│   ├── config.py          # 환경설정
│   ├── dedup.py           # 중복 방지
│   ├── executor.py        # 명령 실행
│   ├── models.py          # 데이터 모델
│   ├── parser.py          # 페이로드 파싱
│   └── webhook.py         # 웹훅 엔드포인트
├── test_data/             # 테스트 데이터
├── scripts/               # 테스트 스크립트
└── main.py               # 진입점
```

### 테스트 데이터 형식

#### 기본 Grafana 페이로드
```json
{
  "status": "firing",
  "alerts": [{
    "status": "firing",
    "labels": {
      "alertname": "CPU High",
      "instance": "10.20.30.40:9100",
      "severity": "critical"
    }
  }]
}
```

#### 커스텀 페이로드 (권장)
```json
{
  "alerts": [{
    "ip": "10.20.30.40",
    "hostname": "app-01", 
    "resource": "CPU High",
    "value": "95.4",
    "severity_code": 3,
    "status": "firing"
  }]
}
```

## 문제 해결

### 일반적인 문제

1. **scetm 명령을 찾을 수 없음**
   - `SCETM_PATH` 환경변수가 올바른지 확인
   - 파일 권한 확인

2. **인증 실패**
   - HMAC 비밀키가 Grafana와 일치하는지 확인
   - 헤더명이 올바른지 확인

3. **중복 실행**
   - `DEDUP_WINDOW_SEC` 값 조정
   - 로그에서 중복 키 확인

### 로그 확인

```bash
# 실시간 로그
python main.py

# systemd 서비스 로그
journalctl -u sycros-webhook -f
```

## 라이선스

이 프로젝트는 MIT 라이선스 하에 배포됩니다.

