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

- **2026-12-18 1.7 Telemetry 섹션 신설** (사용자 요청 "오늘 확인한 내용 반영", KR/EN 동시): OTLP Push 모델(execd 직접 push,
  Node IP 폴백 HOST_IP → /etc/hostinfo → sandbox.host.local, Controller 용량 Gauge도 OTLP 전용), 핵심 Metric 4종
  (`execd.execution.duration` operation/result, `execd.system.*`, `controller.pool.pods` state 4종, `controller.batchsandbox.count`),
  명령어 본문은 Label 미포함([Shell 6] 로그로 추적), failure는 사용자 Code 실패 포함, sandbox_id Cardinality, execd는 Trace 미제공.
  **모든 내용 v1.2.1(release/1.2.1-rc.2 브랜치) 기준으로 검증** — run_isolated operation과 disk 게이지는 1.2.1에 없어 제외,
  pool capacity bounds(poolMin/poolMax) Metric은 상류 미존재(ssup2 PR #3838 오픈 상태)라 본문 미기재. Shell 실측 없는 서술 섹션.
  같은 날 dev 클러스터에서 execd 로그 4줄(http: POST /command, command: received, sse: OnExecuteInit/Complete) 직접 재확인 —
  [Shell 6] 기존 서술과 일치, 본문 변경 없음.
- **2026-12-17 [Shell 1] SSE 출력 위에 출처 주석 추가** (사용자 요청, KR/EN 동시, 미커밋): `POST /command`의 SSE 출력
  4줄(init/ping/stdout/execution_complete) 위에 `# SSE event stream emitted by execd inside the sandbox pod` 주석 —
  이벤트 생성 주체가 Gateway가 아닌 execd임을 명시 ([Shell 6]의 execd `sse: OnExecuteInit/Complete write` 로그가 근거).
- **2026-12-11 [Shell 1~6] 모든 명령어에 영문 주석 추가** (사용자 요청, KR/EN 동시, 미커밋): 명령어 18개 각각의 위에
  `# ...` 한 줄 주석 (kubernetes-hami 글 [Shell 2] webhook 주석과 같은 영문 스타일). 출력은 변경 없음.
  이어서 사용자 요청으로 [Shell 5] 맨 앞에 Egress Sandbox 생성 명령 추가 — curl loop Entrypoint(allowed pypi.org / denied
  example.com)와 networkPolicy가 블록 안에 보여서 로그의 출처가 자명해짐. 표시 명령은 실제 실행과 동일하되 metadata 필드만
  생략([Shell 1] 생성 명령과 같은 관례), 출력은 json.tool 앞 4줄 + `...` 발췌. 설명 문단 첫 문장도 생성 포함으로 갱신.
- **2026-12-11 [Shell 6]을 동작별 grep 조회로 재구성 + stdout 미적재 확인** (사용자 "exec(command) 로그와 어떤 명령어였는지도
  남겨달라", KR/EN 동시, 미커밋): tail -8을 두 개의 조회로 교체 — ① `grep <command_id>`: [Shell 1]에서 실행한 명령 자체
  (`command: received python3 -c "print(21 * 2)"`)와 실행 Event(OnExecuteInit/Complete) 3줄 ② `grep " stderr "`: [Shell 2]의
  Gateway 중계 HTTP 접근 로그 1줄. **실측 확인(2026-12-11, 보존된 적재 파일 재조회)**: 명령의 stdout(`42`)은 적재 파일에 없음
  (grep exit 1) — SSE Stream으로 Client에게만 전달. 설명 문단에 "stdout은 적재되지 않는다" 명시, 구조/내용으로 2분할.
  dumps/nodeagent/exec-evidence.txt에 grep 결과 추가.
- **2026-12-11 Gateway 로그를 동작별로 분리** (사용자 요청 "command 실행과 HTTP 접근 각각의 로그로", KR/EN 동시, 미커밋):
  [Shell 2]에 몰려 있던 Gateway 로그 4줄을 분리 — [Shell 1] 끝에 Exec 경로 로그 2줄(/ping, /command → 44772, `--since=1m`),
  [Shell 2]에 HTTP 접근 로그 1줄(GET / → 8080, `--tail=1`). 07:52:58의 상태 확인용 /ping 1줄은 발췌에서 제외.
  `ingress requested` 필드 정의 문장은 로그가 처음 나오는 [Shell 1] 설명으로 이동(문단 1042B라 SSE 설명과 로그 설명 사이에서 2분할),
  [Shell 2] 설명은 44772 vs 8080 대비만 담당, [Shell 3] 설명의 참조를 "[Shell 1]과 [Shell 2]의 로그"로 갱신.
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
