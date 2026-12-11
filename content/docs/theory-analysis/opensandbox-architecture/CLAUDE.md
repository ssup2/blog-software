# opensandbox-architecture 문서 작업 컨텍스트

OpenSandbox(신뢰할 수 없는 Workload용 Sandbox Platform)의 Kubernetes Runtime Architecture 분석 문서. 분석 기준 v1.2.1.
KR 발행 상태이며 index.en.md는 `draft: true` 유지. 작업 노트 2건(sandbox-log-collection-notes.md,
sandbox-istio-egress-hardening-notes.md)은 본문이 아닌 참고 자료.

## 실측 환경 (2026-12-10)

- 회사 Alpha EKS Cluster `alpha-kr-dev`, OpenSandbox v1.2.1 (`addon-opensandbox` Namespace = Control Plane,
  `opensandbox` Namespace = Sandbox Workload). 공개 저장소라 AWS 계정/ARN은 기재하지 않음 —
  `aws sso login --profile alpha-sre` 후 context 선택.
- Server 설정: `[ingress] mode=gateway` + `gateway.route.mode=header`, `[egress] mode=dns+nft`,
  `[automation.idle_pause] enabled=true, activity_ttl_seconds=1800`, tenants provider=file
  (API Key는 `opensandbox-tenants` Secret, tenant `opensandbox` → ns `opensandbox`).
- 접근: `kubectl port-forward svc/opensandbox-server 18080:80`, `svc/opensandbox-ingress-gateway 18081:80`.

## 문서 구성 및 상태

- **2026-12-10 실작업 흐름 중심으로 Shell 재구성** (사용자 "부팅 로그보다 실제 동작 로그 — 생성하고 명령 날리는(tool 호출) 흐름",
  KR/EN 동시, 미커밋): Sandbox 3a81e698(python:3.12-alpine + http.server, secureAccess)로 전체 재실측.
  ① [Shell 1] 생성(POST /sandboxes) → endpoints/44772 발급 → Gateway 경유 `POST /command` SSE(init/ping/stdout 42/
  execution_complete, 12ms) — Exec API의 실체가 execd(44772) Route임을 실측으로 연결
  ② [Shell 2] HTTP Server(8080) 접근 200 + Gateway `ingress requested` 로그 4줄 — 같은 Sandbox가 Route Port에 따라
  44772(/ping, /command)와 8080(/)으로 중계되는 것을 한 로그 목록에서 표시
  ③ [Shell 3] 거부 4종(새 id 재캡처), [Shell 4] Redis Activity(새 id) — 기존 내용 유지 재번호
  ④ Egress 기동 로그 블록(구 [Shell 4]) 삭제 — 부팅 로그 성격. [Shell 5] 집행 블록만 유지하고 설명 첫 문장에
  networkPolicy 맥락을 흡수. 기동 로그 원본은 dumps/egress/egress-sidecar.log에 보존
  ⑤ [Shell 6] Node Agent를 새 Sandbox 증적으로 교체 — sandbox.log에 execd의 `command: received`(command_id),
  SSE init/complete, Gateway 중계 HTTP 접근 로그가 남는 것으로 "무엇을 실행했는가" 스토리 강화.
  execd Command API 형식(POST /command {"command": ...}, SSE Stream)은 OpenSandbox 로컬 clone
  sdks/sandbox/go/execd.go, types.go RunCommandRequest에서 확인.
- **2026-12-10 [Shell 1~6] 실측 추가 (초기 버전, 위 재구성으로 대체)** (사용자 요청 "Ingress Gateway/Node Agent/Egress Sidecar 로그 실측", KR/EN 동시, 미커밋):
  - 1.4 Ingress 경로: [Shell 1] Endpoint 발급(두 Header) + Gateway 경유 200 + `ingress requested` info 로그(target/client/uri),
    [Shell 2] 거부 4종 — Token 누락 401 "signature required", Token 불일치 401 "secure access header mismatch",
    미존재 Sandbox 404, Route Header 없음 400(Host에서 Route 추출 시도 실패). **거부는 INFO Level 로그에 남지 않음**(실측 관찰).
    [Shell 3] Redis `opensandbox:activity:<sandboxId>` Key(Epoch ms, TTL 1800에서 감소) — Activity Source 역할 증빙.
  - 1.5 Egress 경계: [Shell 4] Sidecar 기동 로그 — Policy 적재(`egress.loaded`) → DNS Proxy(127.0.0.1:15353) →
    iptables DNS Redirect(OUTPUT 53→15353, mark 0x1 bypass) → nftables 기본 거부 정책 적용(table inet opensandbox).
    [Shell 5] 집행 — 허용 pypi.org 200/`egress outbound` Event(해석 IP 목록), 거부 example.com `[dns] denied by policy` +
    curl (6) 해석 실패, Search Domain 변형 질의도 거부 로그로 남는 점 명시, `dyn_allow_v4` Set(해석 IP + TTL 1m30s).
  - 1.6 Node Agent: [Shell 6] 적재 경로 실측 — `alpha-kr-dev/opensandbox/<sandbox_id>/<pod_uid>/sandbox.log`
    ([Text 3] 구조 일치, 첫 세대는 generation 접미사 없음), 내용에 execd 기동 로그 + Gateway가 중계한 HTTP 접근 로그
    (stdout/stderr 구분, 수집 시각 포함). **Node Agent 자체 stdout은 기동 배너뿐**(sinks=file,
    NODEAGENT_FILE_PATH=/var/lib/opensandbox/nodeagent-data, 보존 24h).
- **검토 필요 — 1.5 Bootstrap 순서 서술과 실측 불일치**: 본문은 "`egress-init` Init Container가 Default-Deny Fence를 먼저
  설치하고 Sidecar 초기화 후 원자적 교체"로 서술하지만, v1.2.1 실측 Pod에는 egress-init Init Container가 없음 —
  initContainers는 `execd-installer`(privileged, IPv6 비활성화 + execd/bootstrap 복사)뿐이고, nftables 기본 거부 정책은
  `egress` Container(NET_ADMIN)가 기동하면서 직접 적용(위 [Shell 4]). dumps/egress/pod.yaml, bootstrap.sh 참고.
  본문 수정은 사용자 결정 대기 (다른 Mode/Version에서 egress-init이 존재할 가능성 미확인).

## Test 재현 절차

1. Kyverno 예외 전제: `opensandbox` ns가 pss-baseline의 disallowCapabilities/disallowPrivilegedContainers/disallowHostPaths
   제외 목록에 있어야 networkPolicy Sandbox 생성 가능 (argocd-env-charts PR #1583, env/alpha/alpha-kr-dev.yaml —
   생성 파일은 직접 수정 금지, env 소스 수정 후 gen_values.py). 예외 전 거부: egress Container NET_ADMIN,
   execd-installer privileged, Pause Commit Job hostPath 3종.
2. Ingress: `POST /sandboxes` (image python:3.12-alpine, entrypoint `python3 -m http.server 8080`, secureAccess true,
   resourceLimits 필수) → `GET /sandboxes/<id>/endpoints/8080` → Gateway에 Header 2종으로 curl, 거부 4종 시나리오,
   Gateway 로그/Redis activity 확인.
3. Egress: `POST /sandboxes` (image curlimages/curl, entrypoint 허용/거부 curl loop,
   networkPolicy defaultAction deny + allow pypi.org) → sandbox/egress Container 로그, nft list set.
4. Node Agent: Sandbox Node의 node-agent Pod에서 `find /var/lib/opensandbox/nodeagent-data`, sandbox.log 확인.
5. 정리: `DELETE /sandboxes/<id>` (204). timeout(기본 1800초) 만료 시 자동 정리됨 — 캡처는 만료 전에.
6. 미수행: Pause/Resume 세대(generation) 적재 실측 — Pause는 Snapshot Commit Job이 Registry 설정을 요구하는지 미확인
   (hostPath 예외는 해결됨), Resume 취소는 Pausing 중 409. Fast Sandbox(Wake-on-Access Parking 로그), eBPF Syscall 수집 미실측.

## 폴더 구조

- `index.md`, `index.en.md` — 문서 본문 (KR 발행, EN draft).
- `dumps/ingress/` — endpoint 발급, Gateway 시나리오 응답, Gateway 로그, Redis activity.
- `dumps/egress/` — Sidecar 전체 로그, sandbox stdout, Pod Spec, nft ruleset, bootstrap.sh, 발췌 명령 출력.
- `dumps/nodeagent/` — 적재 경로 tree, sandbox.log, Agent stdout(배너).
- `gen_diagrams.py`, `gen_netns_diagram.py` — Figure 생성 Script.
- `sandbox-*-notes.md` — 본문 외 작업 노트.
