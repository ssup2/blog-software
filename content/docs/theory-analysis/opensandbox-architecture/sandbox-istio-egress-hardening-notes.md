# Sandbox Egress를 Istio Sidecar로 집행하기 위한 Hardening 전략

> 2026-11-30 정리. 아직 미적용 — PoC 이후 적용 예정.
> 배경: SRE 관점에서 Egress 정책의 k8s Level 가시성(CR 인벤토리, Istio Metric)을 원함.
> OpenSandbox egress(dns+nft)는 정책이 k8s 리소스로 남지 않는다.

## 목표

1차 목표: Sandbox의 Egress 집행을 **Istio Sidecar로 유지**하되,
Sandbox 내부 App(신뢰 불가 Code)이 집행을 무력화하지 못하도록
**Capability 차단을 Platform 소유 설정으로 강제**한다.

## 전제: Istio Sidecar의 우회 경로와 차단 수단

Istio 공식 문서도 Egress 제어를 "보안 경계가 아니다"라고 명시한다.
집행이 Pod 안 iptables REDIRECT라서 우회 경로가 두 개 존재한다.

| 우회 경로 | 필요한 권한 | 차단 수단 |
|---|---|---|
| iptables 규칙 변조/삭제 | `NET_ADMIN` | `drop: [NET_ADMIN]` |
| `setuid(1337)`로 Envoy UID 행세 → UID 예외 규칙으로 Redirect 통과 | `SETUID` (root 기본 보유, NET_ADMIN 불필요) | `drop: [SETUID, SETGID]` 또는 runAsNonRoot |

- **NET_ADMIN 차단만으로는 부족하다** — UID 우회는 기본 Capability만으로 가능.
- `drop: [SETUID, SETGID]`는 root 유지(이미지 호환성: 시스템 경로 `pip install` 등)하면서
  UID 변경만 봉쇄하는 절충. 부작용: `sudo`/`su` 불가.
- `NET_RAW` drop은 Raw Socket 보강. 부작용: Sandbox 안 `ping` 불가 (보통 수용 가능).
- runAsNonRoot는 더 강하지만 임의 사용자 이미지 호환성을 깨므로 1차에서는 제외.

권장 1차 세트:

```yaml
securityContext:
  capabilities:
    drop: [NET_ADMIN, NET_RAW, SETUID, SETGID]
```

## 적용 지점: BatchSandbox Template

Sandbox Pod의 골격은 Server에 Mount된 BatchSandbox Template
(`[kubernetes].batchsandbox_template_file`)이 결정하고, 생성 요청은 그 위에 Merge된다.
Scheduling, SecurityContext 같은 **Platform 소유 설정은 Template이 강제**하므로
사용자가 요청으로 뒤집을 수 없다. Capability drop은 `sandbox` Container에만 걸리고,
Server가 주입하는 다른 Container(egress-init, Istio Sidecar 등)에는 영향이 없다.

업스트림에 동일 방식의 예제가 있다:
`server/opensandbox_server/examples/e2e.batchsandbox-template-caps-drop.yaml`
(`containers[name=sandbox].securityContext.capabilities.drop`).

```yaml
# 하드닝된 BatchSandbox Template (sandbox container에만 적용)
metadata:
spec:
  replicas: 1
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: sandbox
          securityContext:
            capabilities:
              drop: [NET_ADMIN, NET_RAW, SETUID, SETGID]
```

## 구현 계획 (미적용)

1. **helm-charts** `charts/opensandbox/subcharts/server`:
   - values에 `batchsandboxTemplate`(multiline string) 추가
   - 값이 있으면 ConfigMap에 `batchsandbox-template.yaml` 키 추가 +
     Deployment에 `/etc/opensandbox/batchsandbox-template.yaml` subPath Mount
   - 현재 기본값은 Server Image에 내장된
     `/etc/opensandbox/example.batchsandbox-template.yaml` (차트에서 제어 불가)
2. **argocd-env-charts** `charts/opensandbox/values-template.yaml`:
   - configToml의 `batchsandbox_template_file`을 새 Mount 경로로 변경
   - `server.batchsandboxTemplate`에 위 하드닝 Template 선언
3. **Istio 측**:
   - Sandbox Namespace Sidecar 주입 + `holdApplicationUntilProxyStarts: true`
     (기동 전 틈새 완화)
   - Mesh가 기본인 환경이므로 아래 "공존 구성" 레시피로 OpenSandbox egress와 병행
   - OpenSandbox egress를 쓰지 않는 경우에만: `outboundTrafficPolicy: REGISTRY_ONLY` +
     ServiceEntry Allowlist로 Istio 단독 집행 (생성 요청에 `networkPolicy` 미선언)
4. **검증**: kyverno validate 정책으로 Sandbox Namespace Pod의 caps drop을
   감사(audit)하면 Template 우회/누락을 k8s Level에서 상시 확인 가능

## Istio Sidecar와 OpenSandbox Egress 공존 구성 (범위 분할)

같은 Pod 안에서 두 집행자가 같은 트래픽을 보면 충돌한다
(Istio REDIRECT가 목적지를 127.0.0.1로 바꿔 OpenSandbox IP Rule 무의미화,
Envoy발 연결이 Default-Deny에 차단, DNS Redirect 경합).
따라서 **한 트래픽을 한 집행자만 보도록 범위를 나눈다**.

```yaml
# BatchSandbox Template의 Pod annotation (Platform 소유)
traffic.sidecar.istio.io/includeOutboundIPRanges: "<Service CIDR>,<Pod CIDR>"
```

- **내부 트래픽** (Cluster CIDR): Envoy 경유 → mTLS, Mesh 관측, AuthorizationPolicy 유지
- **외부 트래픽**: Redirect 없이 직행 → OpenSandbox nftables가 원래 목적지를 그대로 보고
  Domain/IP Allowlist 집행 (Sandbox 단위 동적 정책 유지)
- **Istio DNS Capture는 off 유지** (기본값) → OpenSandbox DNS Proxy가 53번 단독 소유

역할 분담: Istio = 내부 mTLS/관측/내부 인가, OpenSandbox = 외부 Egress Allowlist.
Caps Hardening(위 1차 세트)은 두 집행자 모두 Pod 안이므로 공존 구성에서도 동일하게 전제.

추가 요구사항:

1. **Envoy발 내부 연결 허용**: 내부행 트래픽은 Envoy(UID 1337)가 새로 맺는 연결이라
   OpenSandbox Default-Deny에 걸린다. Platform Backend가 SDK 생성 요청을 감쌀 때
   `networkPolicy`에 Cluster CIDR allow rule을 항상 주입해서 해결.
   내부 접근 제어는 Istio AuthorizationPolicy가 담당하므로 역할 중복 없음.
2. **실측 검증 필수** (업스트림 미테스트 조합): ① 내부 mTLS 호출 정상,
   ② 외부 Allowlist 통과/차단 정상, ③ Sidecar 재시작 후 iptables/nftables 규칙 생존.

### 제약: Credential Vault는 공존 불가 → Two-Lane 모델

Credential Vault 가이드는 "같은 Network Namespace에 투명 Mesh Sidecar(Istio/Envoy
주입)가 없을 것"을 명시적으로 요구한다 — Egress Sidecar가 유일한 투명 Outbound
가로채기 계층이어야 하며, 범위 분할 공존 구성도 이 요구사항 밖이다.
Istio로 동등 구현도 불가: Outbound TLS MITM 미지원, Secret을 CR에 넣지 않는 주입
수단 부재, Sandbox 단위 동적 Binding이 istiod Push 모델과 충돌.

운영 모델:

* **기본 Lane** : Istio Sidecar + OpenSandbox egress 공존 (위 범위 분할).
  Credential Vault 미사용. 대부분의 Sandbox가 여기에 해당.
* **Credential Vault Lane** : 필요한 Workload만 전용 Sandbox Namespace(Istio 미주입) +
  전용 Server 인스턴스로 분리. OpenSandbox 설정은 Server 단위이므로
  Server 추가 배포로 Namespace를 나누는 것이 설계에 맞는 패턴
  (gVisor/runc 분리와 같은 "Server당 프로필" 원리).

## 한계와 후속 후보

- Istio Sidecar 유지 구성의 잔여 한계: TLS Passthrough의 SNI Allowlist는
  Client가 쓰는 값이라 스푸핑 가능. istiod/Envoy 취약점 노출면도 Pod 내부에 존재.
- 더 강한 대안(후속): **Istio Egress Gateway 패턴** — k8s NetworkPolicy로
  Sandbox Egress를 Gateway로만 강제(집행점이 Pod 밖 → 우회 불가)하고,
  Gateway의 ServiceEntry로 정책 가시화. 단 Sandbox 단위 동적 정책은 포기
  (Namespace/Tenant 공통 Allowlist 단위, 수명 짧은 Sandbox별 CR 생성은 istiod Push 부담).
- Sandbox별 세밀 Allowlist가 꼭 필요한 경우에만 OpenSandbox egress(dns+nft)를
  그 위에 추가하는 2계층 구성.
