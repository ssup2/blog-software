# nvidia-openshell-architecture 문서 작업 컨텍스트

NVIDIA OpenShell(AI Agent용 정책 기반 Sandbox 런타임, Rust, Apache 2.0)의 Architecture 분석 글.
opensandbox-architecture 글과 같은 계열의 Theory, Analysis 분석 글.

## 문서 구성 및 상태

- 2026-12-22 초안 작성 완료 (draft: true, KR만). 섹션 구성 — 1. OpenShell(구성 요소) / 1.1 Test 환경 구축 /
  2. Kubernetes 위의 Sandbox / 3. 네트워크 정책 집행 경로 / 4. 참조.
- 그림 3장 반영 완료 (전체 아키텍처 / Kubernetes Resource 구성 / 네트워크 중재 경로) — images/generate_figures.py로
  생성 (matplotlib, Karpenter 글과 동일한 스타일).
- 본문 Shell/File/Text는 전부 dumps/와 manifests/의 실측에서 발췌 (Shell 1~9, File 1~3, Text 1).
- 분석 기준 Version: 0.1.13 (chart/gateway/supervisor/CLI 동일).
- 테스트 sandbox(demo)는 실측 후 삭제 완료 (dumps/sandbox-lifecycle/06-delete.txt). Kind Cluster
  `openshell`은 로컬에 유지 중 — 불필요하면 `kind delete cluster --name openshell`.
- 0.1.13 버전 차이 메모: 기본 filesystem 정책에 /sys/fs/cgroup 추가, 라이브 Sandbox에서 read_only 경로
  제거 변경은 거부됨("cannot be removed on a live sandbox"), 네트워크 정책만의 변경은 재시작 없이 반영됨
  (0.1.9에서는 filesystem 포함 policy set시 runtime 교체로 main process가 종료됐었음).

## 실측에서 확인된 핵심 (본문 반영됨)

- 기본 정책: network_policies 없음 = 전부 거부. connect()가 EPERM (seccomp user notification 경유).
- Policy DNS: hostname마다 198.18.0.0/15 합성 IP 발급, synthetic IP→hostname 매핑으로 TCP를 정책 판정.
- 정책 판정 엔진은 OPA (감사 로그 engine:opa), 감사 로그는 OCSF 형식 (NET:OPEN ALLOWED/DENIED + reason 코드).
- Supervisor CA가 표준 env(SSL_CERT_FILE 등)로 주입 — TLS 종단(MITM) 기반 요청 수준 정책/자격증명 주입.
- 정책 반영은 Supervisor의 설정 Polling이라 수십 초~수 분 지연 (실측 25초~2.5분; policy set 직후 테스트시 주의).
- Supervisor Pod는 Gateway가 직접 생성 (managedFields manager가 workload는 sandbox-controller, supervisor는 아님),
  ownerReference는 Sandbox CR → Sandbox 삭제시 함께 GC (dumps/sandbox-lifecycle/07-supervisor-owner.txt,
  2026-12-23 demo2 임시 재생성으로 확인 후 삭제). Gateway Pod의 Volume 소스는 dumps/setup/gateway-pod-volumes.txt.
- Sandbox 간 통신(sb-a→sb-b, 2026-12-23 실측, 본문 3장 [Shell 9]로 반영): raw Pod IP는 정책 허용과 무관하게 항상 EPERM
  (합성 IP 경유만 가능), Service hostname을 정책 허용하면 Policy DNS가 매핑까지 만들지만 connect는 runtime
  network broker에서 거부 (NET:OPEN 로그 없음) — Cluster 내부 대역 목적지는 중계 안 열림. 상세는
  dumps/policy/05-sandbox-to-sandbox.txt, 정책은 manifests/policy-allow-sandbox-b.yaml. sb-a/sb-b 삭제 완료.
- 동일 Sandbox 자기 자신(127.0.0.1 boundary port, 자기 Pod IP)으로의 connect도 기본 정책에서 EPERM
  (2026-12-24 sb-c 실측, 같은 dump [7]절) — 합성 IP가 아닌 모든 목적지가 거부되는 동일 메커니즘.
- (0.1.9에서) filesystem policy 변경 포함 policy set은 runtime 교체로 main process 종료(Completed) 유발 — 0.1.13 동작은 상단 버전 차이 메모 참조.

## 실험 환경 (2026-12-22 Kind로 재실측, 글 기준 환경)

- 로컬 Kind Cluster `openshell` (worker 2대, k8s v1.37.0, kind v0.33.0): 생성/구성은 manifests/setup-kind.sh
  (kind-cluster.yaml + Calico v3.33.1 + Agent Sandbox + Helm Chart 0.1.13 순서) 하나로 재현 가능.
- 주의 1: kindnet은 NetworkPolicy 미집행 → disableDefaultCNI + Calico 필수. podSubnet은 Docker Network와
  겹치면 안 됨 (이 환경의 kind Docker Network가 192.168.97.0/24라서 Calico 기본 192.168.0.0/16과 충돌
  → 10.244.0.0/16으로 변경, CALICO_IPV4POOL_CIDR도 동일 지정).
- 주의 2: Calico v3.33 CRD는 k8s 1.31에서 CEL cost 초과로 거부됨 (kind 구버전 노드) → kind 업그레이드로 해결.
- OpenShell: ns `openshell`, StatefulSet `openshell`, chart/gateway/supervisor/CLI 모두 0.1.13 (quay.io 이미지),
  sqlite DB(PVC), mTLS+JWT, fail_closed, boundary_port=5500, workspace_mode=shared.
- Gateway 설정 전문: dumps/setup/gateway-config.toml. CLI gateway 등록명 "kind"(port-forward 18081).
- 초기 실측은 사용자 dev EKS(alpha-kr-dev, 0.1.9)에서 수행했으나 Kind 재실측으로 전부 대체함.

## 핵심 개념 (공식 docs 기준)

- Gateway = Control Plane: sandbox 프로비저닝, provider 자격증명 보관/전달, 정책 전달, SSH 터널, service routing.
- Sandbox = Data Plane: Agent 실행 환경. Supervisor가 내부 보안 경계(제한된 child process로 agent 실행).
- 정책 enforcement는 sandbox 내부에서: proxy(네트워크, deny-by-default) + Landlock(파일) + seccomp + OPA.
- Policy YAML v1: filesystem_policy/landlock/process/network_policies/network_middlewares.
  소스 우선순위: global → sandbox saved(--policy) → image 내장 → default(restrictive). base + provider rules = effective.
- k8s 드라이버: Agent Sandbox CRD로 workload Pod, 별도 Supervisor Pod, NetworkPolicy는 supervisor→boundary(5500)만 허용,
  workload 발신 신규 연결 금지(egress는 supervisor의 established 채널로 회귀). CNI의 NetworkPolicy enforcement 필수.
- CLI 설치: macOS는 brew (gateway가 brew service로 같이 설치됨 — 로컬 gateway는 불필요시 stop).

## 실험 기록 규칙

- 테스트 과정/결과는 dumps/ 하위에 주제별 폴더로 기록 (예: dumps/setup/, dumps/sandbox-lifecycle/, dumps/policy/).
- 적용한 리소스는 manifests/에 보관. 본문 Shell/Text 출력은 dumps의 실측에서만 발췌 (창작 금지).

## 참조 소스

- Repo: https://github.com/NVIDIA/OpenShell (docs/: about/architecture, how-it-works/{gateways,sandboxes,policies}, kubernetes/)
- NVIDIA 블로그: How NVIDIA OpenShell Reference Architecture Secures and Governs AI Agent Workloads at Scale
- Agent Sandbox: https://agent-sandbox.sigs.k8s.io
