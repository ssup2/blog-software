# nvidia-openshell-architecture 문서 작업 컨텍스트

NVIDIA OpenShell(AI Agent용 정책 기반 Sandbox 런타임, Rust, Apache 2.0)의 Architecture 분석 글.
opensandbox-architecture 글과 같은 계열의 Theory, Analysis 분석 글.

## 문서 구성 및 상태

- 2026-12-22 초안 작성 완료 (draft: true, KR만). 섹션 구성 — 1. OpenShell(구성 요소) / 1.1 Test 환경 구축 /
  2. Kubernetes 위의 Sandbox / 3. 네트워크 정책 집행 경로 / 4. 참조.
- 그림 3장 자리만 비워둠 (전체 아키텍처 / Kubernetes Runtime 구성 / 네트워크 중재 경로) — HTML 주석으로 표시.
- 본문 Shell/File/Text는 전부 dumps/와 manifests/의 실측에서 발췌 (Shell 1~8, File 1~2, Text 1).
- 분석 기준 Version: gateway/supervisor 0.1.9, CLI 0.1.13 (ghcr.io/nvidia/openshell).
- 테스트 sandbox(demo)는 실측 후 삭제 완료 (dumps/sandbox-lifecycle/06-delete.txt). dev 클러스터의
  Gateway 설치는 유지. 로컬 CLI는 brew openshell 0.1.13, gateway 등록명 "dev"(mtls 번들
  ~/.config/openshell/gateways/dev/mtls, port-forward 18080 기반 — 재실험시 port-forward 재실행 필요).

## 실측에서 확인된 핵심 (본문 반영됨)

- 기본 정책: network_policies 없음 = 전부 거부. connect()가 EPERM (seccomp user notification 경유).
- Policy DNS: hostname마다 198.18.0.0/15 합성 IP 발급, synthetic IP→hostname 매핑으로 TCP를 정책 판정.
- 정책 판정 엔진은 OPA (감사 로그 engine:opa), 감사 로그는 OCSF 형식 (NET:OPEN ALLOWED/DENIED + reason 코드).
- Supervisor CA가 표준 env(SSL_CERT_FILE 등)로 주입 — TLS 종단(MITM) 기반 요청 수준 정책/자격증명 주입.
- 정책 반영은 Supervisor의 설정 Polling이라 수십 초 지연 (실측 ~25초; policy set 직후 테스트시 주의).
- filesystem policy 변경이 포함된 policy set은 runtime 교체를 유발해 main process가 종료될 수 있음(Completed).

## 실험 환경

- 사용자 dev EKS 클러스터: context `arn:aws:eks:ap-northeast-2:651188579251:cluster/alpha-kr-dev`
  (kubectl 현재 컨텍스트 전환 금지, --context 플래그로만 접근).
- OpenShell Gateway: `addon-openshell` ns, StatefulSet `openshell-alpha-kr-dev`,
  image ghcr.io/nvidia/openshell/gateway:0.1.9, sqlite DB(PVC), mTLS + JWT, fail_closed.
  compute_driver=kubernetes, sandbox namespace=addon-openshell, boundary_port=5500,
  supervisor image 0.1.9, default sandbox image nvcr.io/nvidia/base/ubuntu:24.04,
  workspace_mode=shared, resource_admission/managed_ssh_ingress enabled.
- Agent Sandbox controller(kubernetes-sigs, sandboxes.agents.x-k8s.io CRD): `addon-agent-sandbox` ns.
  OpenShell의 k8s 드라이버가 Sandbox 리소스 + Supervisor Pod + boundary Service + NetworkPolicy + PVC 생성.
- Gateway 설정 전문: dumps/setup/gateway-config.toml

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
