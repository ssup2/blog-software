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
3. **Istio 측** (Egress 집행 전환 시):
   - Sandbox Namespace Sidecar 주입 + `holdApplicationUntilProxyStarts: true`
     (기동 전 틈새 완화)
   - `outboundTrafficPolicy: REGISTRY_ONLY` + ServiceEntry Allowlist (k8s CR로 가시화)
   - OpenSandbox egress와 중복 방지: Istio 사용 시 생성 요청에 `networkPolicy` 미선언
     (egress sidecar/nftables와 iptables 충돌 방지)
4. **검증**: kyverno validate 정책으로 Sandbox Namespace Pod의 caps drop을
   감사(audit)하면 Template 우회/누락을 k8s Level에서 상시 확인 가능

## 한계와 후속 후보

- Istio Sidecar 유지 구성의 잔여 한계: TLS Passthrough의 SNI Allowlist는
  Client가 쓰는 값이라 스푸핑 가능. istiod/Envoy 취약점 노출면도 Pod 내부에 존재.
- 더 강한 대안(후속): **Istio Egress Gateway 패턴** — k8s NetworkPolicy로
  Sandbox Egress를 Gateway로만 강제(집행점이 Pod 밖 → 우회 불가)하고,
  Gateway의 ServiceEntry로 정책 가시화. 단 Sandbox 단위 동적 정책은 포기
  (Namespace/Tenant 공통 Allowlist 단위, 수명 짧은 Sandbox별 CR 생성은 istiod Push 부담).
- Sandbox별 세밀 Allowlist가 꼭 필요한 경우에만 OpenSandbox egress(dns+nft)를
  그 위에 추가하는 2계층 구성.
