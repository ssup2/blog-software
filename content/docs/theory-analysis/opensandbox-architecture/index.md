---
title: OpenSandbox Architecture
---

OpenSandbox의 Architecture를 분석한다. OpenSandbox는 AI Agent가 생성한 Code 실행처럼 신뢰할 수 없는 Workload를 격리된 환경에서 실행하기 위한 Sandbox Platform이며, Sandbox의 Lifecycle을 REST API로 추상화하여 제공한다. OpenSandbox는 단일 Host에서 동작하는 Docker Runtime과 Kubernetes Runtime을 지원하지만, Docker Runtime은 개발 및 단일 Host PoC 용도이기 때문에 본 글에서는 Kubernetes Runtime을 기준으로 분석한다. 분석 기준 Version은 v1.2.1이다.

<!--more-->

## 1. Architecture

{{< figure caption="[Figure 1] OpenSandbox Architecture" src="images/opensandbox-architecture.png" width="1000px" >}}

[Figure 1]은 OpenSandbox를 Kubernetes 위에서 구성할 경우의 Architecture를 나타내고 있다. OpenSandbox는 다음의 Component로 구성된다.

* **Server** : Sandbox Lifecycle REST API를 제공하는 Component이다. SDK 또는 REST API를 통해서 Sandbox 생성/실행/종료 요청을 받으며, Kubernetes의 Custom Resource를 생성하는 방식으로 Sandbox를 관리한다.
* **Controller** : Server가 생성한 **BatchSandbox**, **Pool**, **SandboxSnapshot** Custom Resource를 Reconcile하여 실제 Sandbox Pod를 관리하는 Kubernetes Operator이다.
* **Base** : OpenSandbox의 CRD와 RBAC 같은 Cluster-scoped Resource만 설치하는 Component이다. Workload가 없기 때문에 Cluster당 한번만 설치된다.
* **Ingress Gateway** (Optional) : Sandbox로 향하는 Traffic을 중계하는 Proxy이다. Server는 Gateway의 주소를 Client에게 반환하는 역할만 수행하며, 실제 Sandbox Traffic은 Gateway를 통해서 Sandbox로 전달된다.
* **Node Agent** (Optional) : 각 Node에서 Sandbox의 행위 증적을 수집하여 Sandbox 단위로 적재하는 감사 용도의 DaemonSet이다.
* **Fast Sandbox** (Optional) : Firecracker MicroVM 기반의 고속 Sandbox 실행 경로를 제공하는 별도의 Control Plane과 Node Runtime이다.

OpenSandbox Architecture의 핵심은 **Lifecycle API를 고정점으로 두고 그 아래의 실행 모델을 Layer로 추가**해온 구조라는 점이다. Client가 이용하는 API는 동일하게 유지되고, Sandbox가 실제로 어떻게 실행되는지는 Server 설정의 Runtime(`runtime.type`), Workload Provider(`workload_provider`), Secure Runtime(`secure_runtime`)이라는 서로 직교하는 세 가지 축으로 결정된다. 신규 기능은 Kubernetes의 KEP와 유사한 **OSEP**(OpenSandbox Enhancement Proposal) 프로세스를 통해서 추가되며, 실제로 agent-sandbox Workload Provider와 Fast Sandbox 실행 경로가 Version을 거치며 추가되었다.

### 1.1. Namespace 신뢰 경계

OpenSandbox는 Component의 성격에 따라서 Namespace를 분리하는 것을 전제로 설계되어 있다.

* **Control Plane Namespace** : Server, Controller, Ingress Gateway 같은 Platform Component가 동작하는 Namespace이다. API Key, 서명 Key 같은 Secret도 Control Plane Namespace에 위치한다.
* **Sandbox Workload Namespace** : 실제 Sandbox Pod가 생성되는 Namespace이며, Server 설정의 `[kubernetes].namespace`로 지정한다. Helm Chart는 Sandbox Workload Namespace를 생성하지 않기 때문에 별도로 생성해야 한다.

Sandbox Pod에서는 신뢰할 수 없는 사용자 Code가 직접 실행되기 때문에, Control Plane의 Secret과 Sandbox Workload를 같은 Namespace에 두지 않는 것이 이러한 분리의 핵심 이유이다. Sandbox Workload Namespace는 신뢰할 수 없는 Code의 실행 공간이라는 특성상, LimitRange/ResourceQuota를 통한 Resource 제한이나 NetworkPolicy를 통한 하한선 차단 같은 Kubernetes Level의 가드레일을 적용하는 지점으로도 활용된다.

### 1.2. Server

Server는 Sandbox Lifecycle REST API를 제공하며, 모든 Sandbox 생성과 관리 요청이 거치는 단일 진입점이다. 설정은 TOML 형식의 ConfigMap으로 주입되며, Runtime 종류, Workload Provider, Ingress/Egress Mode 같은 OpenSandbox의 동작 방식 대부분이 Server의 config.toml로 결정된다. 다수의 Replica를 통한 HA 구성은 지원하지 않기 때문에 단일 Replica로 동작하며, Server가 재시작되는 동안 Lifecycle API는 중단되지만 이미 실행 중인 Sandbox는 Controller가 관리하기 때문에 영향을 받지 않는다.

Server의 인증과 Sandbox 접근 라우팅에는 다음의 전용 HTTP Header가 이용된다.

* `OPEN-SANDBOX-API-KEY` : Lifecycle API 인증용 API Key를 담는 요청 Header이다. API Key가 설정되지 않은 경우 Server는 명시적인 위험 승인 없이는 기동되지 않는다.
* `OpenSandbox-Ingress-To` : Ingress Gateway가 요청을 전달할 대상 Sandbox와 Port를 찾기 위한 Route 정보이다. Server가 Sandbox Endpoint를 발급할 때 필요한 Header를 함께 반환하며, Client는 반환된 Header를 요청마다 그대로 전달한다.
* `OpenSandbox-Secure-Access` : Secure Access가 활성화된 경우 Sandbox별로 발급되는 접근 Token이다. Gateway는 Token이 없거나 일치하지 않는 요청을 거부한다.

#### 1.2.1. Lifecycle API

Server가 제공하는 Lifecycle API는 실행 경로와 무관하게 동일한 Endpoint를 제공하며, 실행 경로에 따라서 내부 구현만 달라진다.

* **Create** : Sandbox를 생성한다. Container Image 기반 생성(`image`)과 Fast Sandbox Template 기반 생성(`templateId`)을 지원하며, Volume, Egress Policy(`networkPolicy`), Idle Policy 같은 Sandbox 단위 Spec을 함께 선언한다.
* **Exec** : Sandbox 내부에서 Code를 실행한다. Sandbox Pod에 주입된 `execd`가 처리하며, 요청은 Server가 발급한 Endpoint를 통해서 직접 또는 Ingress Gateway를 경유하여 execd에 전달된다.
* **Timeout / Renew** : 모든 Sandbox는 생성 시점에 수명(`timeout`)을 가지며, Renew API 또는 접근 기반 자동 갱신(OSEP-0009)을 통해서 연장할 수 있다. Server 설정의 `max_sandbox_timeout_seconds`를 통해서 생성 요청의 timeout 상한을 강제할 수 있다.
* **Pause / Resume** : Sandbox를 유휴 상태로 전환하여 Compute Resource를 반납하고, 이후 동일한 `sandboxId`로 재개한다. [Text 2]와 같이 실행 경로별로 구현과 보존 범위가 다르다.

```text {caption="[Text 2] 실행 경로별 Pause/Resume 의미"}
BatchSandbox  : Rootfs를 OCI Image로 Commit하여 Registry에 Push 후 Pod 제거
                (Filesystem 보존, Process 재시작)
agent-sandbox : Sandbox Custom Resource의 operatingMode patch로 Pod만 제거
                (PVC 데이터만 보존)
Fast Sandbox  : MicroVM Memory Checkpoint를 Node Local에 저장
                (Memory/Process까지 보존, 자동 Idle-Pause/Wake 지원)
```

[Text 2]는 동일한 Pause/Resume API가 실행 경로에 따라서 어떻게 다르게 구현되는지를 나타내고 있다. 동일한 API라도 보존되는 범위가 Filesystem, PVC 데이터, Memory로 각각 다르기 때문에, Client는 Server가 이용하는 실행 경로의 의미 차이를 인지하고 이용해야 한다.

Python을 포함한 언어별 SDK는 이 REST API를 감싸는 Client Wrapper이며, SDK의 모든 요청은 Server의 REST API로 전달된다.

#### 1.2.2. Tenant

`[tenants]` 설정을 이용하면 Tenant마다 분리된 API Key를 발급하는 Multi-Tenant 구성이 가능하다. **Single-Tenant** 구성에서는 Server 전체가 하나의 API Key를 공유하기 때문에 모든 호출자가 동일한 공간에 Sandbox를 생성한다. 반면 **Multi-Tenant** 구성에서는 이용하는 Key에 따라서 Sandbox가 생성되는 Namespace와 소유자가 분리되기 때문에, 하나의 Server를 다수의 팀이나 서비스가 격리된 채 공유할 수 있다.

### 1.3. Sandbox

{{< figure caption="[Figure 2] OpenSandbox Sandbox 실행 경로" src="images/opensandbox-execution-paths.png" width="1000px" >}}

[Figure 2]는 Kubernetes Runtime에서 Sandbox가 실행되는 세 가지 경로를 나타내고 있다. Workload Provider는 Server당 하나만 선택할 수 있는 배타적인 설정이지만, Fast Sandbox는 Workload Provider와 무관하게 요청 내용에 따라서 함께 서빙되는 별도의 경로이다.

```toml {caption="[Text 1] Server config.toml의 실행 경로 관련 설정"}
[runtime]
type = "kubernetes"

[kubernetes]
namespace = "opensandbox"                  # Sandbox Workload Namespace
workload_provider = "batchsandbox"         # batchsandbox 또는 agent-sandbox
fastpath_endpoint = "fast-sandbox-fastpath.opensandbox-system.svc:9090"  # Fast Sandbox 경로
```

[Text 1]은 Server config.toml에서 실행 경로를 결정하는 설정을 나타내고 있다. 어떤 Workload Provider를 이용할지와 Fast Sandbox 경로의 활성화 여부가 모두 Server 설정으로 결정되며, Client가 이용하는 API 형식은 실행 경로와 무관하게 동일하게 유지된다.

각 실행 경로의 특징은 다음과 같다.

* **BatchSandbox Provider** : 기본 Workload Provider이다. Server가 자체 CRD인 BatchSandbox Custom Resource를 생성하면 Controller가 Sandbox Pod를 생성하며, Volume Lifecycle 관리, Egress 제약, Snapshot 기반 Pause/Resume 같은 OpenSandbox 기능 대부분이 제공되는 1급 경로이다.
* **agent-sandbox Provider** : Kubernetes SIG의 agent-sandbox Controller에게 Sandbox Pod 관리를 위임하는 Workload Provider이다. Snapshot Registry 없이 Pod 재생성 방식의 Pause/Resume이 가능한 대신, Egress 제약 같은 BatchSandbox Provider의 기능은 제공되지 않는다.
* **Fast Sandbox** : Firecracker MicroVM 기반의 고속 실행 경로이다. 생성 요청에 `templateId`가 포함되면 Workload Provider 대신 이 경로로 서빙되며, 미리 빌드된 Golden Image Snapshot을 복원하는 방식으로 ms 단위의 기동 시간을 제공한다. KVM을 이용할 수 있는 Node가 필요하다.

세 경로의 차이를 정리하면 다음과 같다.

| | BatchSandbox | agent-sandbox | Fast Sandbox |
|---|---|---|---|
| 실행 단위 | Pod | Pod | Fastlet Pod 내부의 MicroVM |
| Sandbox 관리 주체 | OpenSandbox Controller | agent-sandbox Controller | Fast Sandbox Control Plane (FastPath) |
| 선택 방식 | `workload_provider` | `workload_provider` | 요청의 `templateId` (Provider와 병행) |
| 기동 시간 | Pod 생성 + Container 기동 | Pod 생성 + Container 기동 | Snapshot 복원 (ms 단위) |
| Pause/Resume | Rootfs Snapshot Commit (Registry 필요) | Pod 제거/재생성 (Registry 불필요) | Live Snapshot (Memory 포함, Node Local) |
| Egress 제약 | 지원 | 미지원 | 별도 Profile |
| 특수 요구사항 | - | agent-sandbox Controller 설치 | KVM Node, Artifact Store |

### 1.4. Ingress 경로

{{< figure caption="[Figure 3] OpenSandbox Ingress Gateway 요청 경로" src="images/opensandbox-ingress.png" width="900px" >}}

[Figure 3]은 Gateway Mode에서 Client의 요청이 Ingress Gateway를 거쳐서 Sandbox에 도달하는 경로를 나타내고 있다. Sandbox 내부에서 동작하는 HTTP Server에 접근하는 Ingress 경로는 `[ingress].mode` 설정에 따라서 두 가지 방식으로 동작한다.

* **direct** : Server가 Sandbox의 주소를 직접 반환하며, Client가 Sandbox에 직접 접근한다.
* **gateway** : Server가 Ingress Gateway의 주소를 반환하며, Client의 요청은 Gateway를 통해서 Sandbox로 중계된다. Gateway는 Header 또는 URI에 포함된 Route 정보를 기반으로 대상 Sandbox를 찾는다.

```shell {caption="[Shell 1] Sandbox 생성과 Exec 호출"}
# Create a sandbox running an HTTP server as its entrypoint
$ curl -s -X POST http://127.0.0.1:18080/sandboxes -H "OPEN-SANDBOX-API-KEY: $API_KEY" -H "Content-Type: application/json" -d '{
    "image": {"uri": "python:3.12-alpine"},
    "entrypoint": ["python3", "-m", "http.server", "8080"],
    "timeout": 3600,
    "secureAccess": true,
    "resourceLimits": {"cpu": "500m", "memory": "512Mi"}
  }' | python3 -m json.tool
{
    "id": "3a81e698-c425-4450-a552-84771f459fd5",
    "status": {
        "state": "Running",
...

# Issue the endpoint and headers for the execd port (44772)
$ curl -s http://127.0.0.1:18080/sandboxes/3a81e698-c425-4450-a552-84771f459fd5/endpoints/44772 -H "OPEN-SANDBOX-API-KEY: $API_KEY" | python3 -m json.tool
{
    "endpoint": "sandbox-gateway.alpha-dev.kr.krmt.io",
    "headers": {
        "OpenSandbox-Ingress-To": "3a81e698-c425-4450-a552-84771f459fd5-44772",
        "OpenSandbox-Secure-Access": "oWRiq7Am4ylQ0rUES_rixDcjrHVVsSvD"
    }
}

# Execute a command inside the sandbox through the gateway
$ curl -sN -X POST http://127.0.0.1:18081/command \
    -H "OpenSandbox-Ingress-To: 3a81e698-c425-4450-a552-84771f459fd5-44772" \
    -H "OpenSandbox-Secure-Access: oWRiq7Am4ylQ0rUES_rixDcjrHVVsSvD" \
    -H "Content-Type: application/json" -d '{"command": "python3 -c \"print(21 * 2)\""}'
# SSE event stream emitted by execd inside the sandbox pod
{"type":"init","text":"0f298014353642e1a7e4bee8aa3ec1d6","timestamp":1796889165431}
{"type":"ping","text":"pong","timestamp":1796889165432}
{"type":"stdout","text":"42\n","timestamp":1796889165443}
{"type":"execution_complete","exit_code":0,"execution_time":12,"timestamp":1796889165443}

# Gateway logs for the Exec path
$ kubectl -n addon-opensandbox logs deploy/opensandbox-ingress-gateway --since=1m
{"level":"info","ts":"2026-12-10T07:52:45.365Z","logger":"opensandbox.ingress","msg":"ingress requested","target":"//10.210.100.132:44772/ping","client":"127.0.0.1","uri":"/ping","method":"GET"}
{"level":"info","ts":"2026-12-10T07:52:45.429Z","logger":"opensandbox.ingress","msg":"ingress requested","target":"//10.210.100.132:44772/command","client":"127.0.0.1","uri":"/command","method":"POST"}
```

[Shell 1]은 Lifecycle API로 Sandbox를 생성하고, 생성된 Sandbox에 Gateway를 경유하여 명령 실행을 요청한 실측 결과이다. 실측은 EKS Cluster에 설치된 OpenSandbox v1.2.1 환경에서 수행했으며, Server와 Gateway는 각각 `127.0.0.1`의 `18080`, `18081` Port로 Port-forward한 상태이다. Endpoint API에 Port를 지정하면 Gateway 주소와 함께 요청마다 그대로 전달해야 하는 두 Header가 발급되는데, `44772`는 Sandbox Pod에 주입된 execd의 Port이기 때문에 이 Route로 전달하는 `POST /command`가 Exec API의 실체이다. 응답은 SSE Stream으로 전달되며, 명령의 접수 (`init`), stdout 출력, 종료 코드 (`execution_complete`) 가 Event로 흘러온다.

Gateway는 중계에 성공한 요청마다 Route로 찾은 대상 Pod의 주소와 Port (`target`), 요청자 (`client`), 요청 URI가 담긴 `ingress requested` 로그를 남기며, Exec 경로의 `/ping`과 `/command`가 execd의 Port인 `44772`로 중계된 것을 확인할 수 있다.

```shell {caption="[Shell 2] HTTP Server 접근과 Gateway의 요청 로그"}
# Access the HTTP server (8080) inside the sandbox through the gateway
$ curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:18081/ \
    -H "OpenSandbox-Ingress-To: 3a81e698-c425-4450-a552-84771f459fd5-8080" \
    -H "OpenSandbox-Secure-Access: oWRiq7Am4ylQ0rUES_rixDcjrHVVsSvD"
200

# Gateway log for the HTTP access
$ kubectl -n addon-opensandbox logs deploy/opensandbox-ingress-gateway --tail=1
{"level":"info","ts":"2026-12-10T07:52:58.928Z","logger":"opensandbox.ingress","msg":"ingress requested","target":"//10.210.100.132:8080/","client":"127.0.0.1","uri":"/","method":"GET"}
```

[Shell 2]는 같은 Sandbox가 Entrypoint로 실행 중인 HTTP Server (8080) 에 접근한 결과와 그 요청의 Gateway 로그를 나타내고 있다. [Shell 1]의 Exec 요청이 execd의 `44772`로 중계된 것과 달리 이번 요청은 같은 Sandbox의 `8080`으로 중계되어, Gateway가 Route Header의 Port에 따라서 대상을 구분하는 것을 확인할 수 있다.

Gateway Mode에서는 **OSEP-0011 Secure Access**를 통해서 Route 정보의 위변조를 방지할 수 있다. Server와 Gateway가 HMAC-SHA256 서명 Key Ring을 공유하며, Server가 서명한 Route Token을 Gateway가 검증하는 구조이다. Key Ring은 다수의 Key와 Active Key 지정을 지원하기 때문에 무중단 Key Rotation이 가능하다. 서명 Key는 Kubernetes Secret을 통해서 환경변수로 주입되며, Key 원문이 설정 파일이나 Pod Args에 노출되지 않도록 설계되어 있다.

```shell {caption="[Shell 3] Ingress Gateway의 요청 거부 응답"}
# Request without the secure access token
$ curl -s -i http://127.0.0.1:18081/ -H "OpenSandbox-Ingress-To: 3a81e698-c425-4450-a552-84771f459fd5-8080" | sed -n '1p;$p'
HTTP/1.1 401 Unauthorized
OpenSandbox Ingress: signature: signature required for this sandbox

# Request with a mismatched token
$ curl -s -i http://127.0.0.1:18081/ -H "OpenSandbox-Ingress-To: 3a81e698-c425-4450-a552-84771f459fd5-8080" -H "OpenSandbox-Secure-Access: wrong" | sed -n '1p;$p'
HTTP/1.1 401 Unauthorized
OpenSandbox Ingress: signature: secure access header mismatch

# Route to a nonexistent sandbox
$ curl -s -i http://127.0.0.1:18081/ -H "OpenSandbox-Ingress-To: 00000000-dead-beef-0000-000000000000-8080" | sed -n '1p;$p'
HTTP/1.1 404 Not Found
OpenSandbox Ingress: sandbox not found: 00000000-dead-beef-0000-000000000000

# Request without the route header
$ curl -s -i http://127.0.0.1:18081/ | sed -n '1p;$p'
HTTP/1.1 400 Bad Request
OpenSandbox Ingress: invalid ingress route: invalid host: 127.0.0.1:18081
```

[Shell 3]은 Gateway가 요청을 거부하는 경우들을 나타내고 있다. Secure Access가 활성화된 Sandbox에 Token이 없거나 일치하지 않는 요청은 401로, Route가 가리키는 Sandbox가 존재하지 않는 요청은 404로 거부된다. Route Header가 없는 요청은 Host 이름에서 Route 추출을 시도하다 실패하여 400으로 거부된다. 거부 사유는 응답 Body로만 전달되고 거부된 요청은 INFO Level의 Gateway 로그에 남지 않기 때문에, [Shell 1]과 [Shell 2]의 `ingress requested` 로그는 중계에 성공한 요청만 나타낸다.

Gateway는 Sandbox Traffic의 유일한 관문이라는 위치 특성 때문에 Ingress 중계 외의 역할도 수행한다. Fast Sandbox의 Idle-Pause/Wake-on-Access(OSEP-0024)에서 Sandbox별 마지막 활동 시각을 기록하는 Activity Source와, Pause된 Sandbox로 향하는 요청을 복원이 완료될 때까지 Parking하는 Wake 주체가 모두 Gateway이다.

```shell {caption="[Shell 4] Gateway가 기록하는 Sandbox Activity"}
# Activity key recorded by the gateway
$ kubectl -n addon-opensandbox exec deploy/opensandbox-redis -- redis-cli --scan
opensandbox:activity:3a81e698-c425-4450-a552-84771f459fd5

# Last activity time (epoch milliseconds)
$ kubectl -n addon-opensandbox exec deploy/opensandbox-redis -- redis-cli GET opensandbox:activity:3a81e698-c425-4450-a552-84771f459fd5
1796889178868

# Remaining TTL (activity_ttl_seconds: 1800)
$ kubectl -n addon-opensandbox exec deploy/opensandbox-redis -- redis-cli TTL opensandbox:activity:3a81e698-c425-4450-a552-84771f459fd5
1717
```

[Shell 4]는 Gateway를 경유한 접근 직후 Redis에 기록된 Activity를 나타내고 있다. Gateway는 중계에 성공할 때마다 `opensandbox:activity:<sandboxId>` Key에 마지막 활동 시각을 Epoch 밀리초로 기록하고 TTL을 갱신하며, Server의 Idle-Pause Sweeper는 이 Key를 참조하여 유휴 Sandbox를 Pause 대상으로 판단한다. TTL은 Server 설정의 `activity_ttl_seconds` 값인 1800초에서 줄어드는 값이다.

### 1.5. Egress 경계

{{< figure caption="[Figure 4] OpenSandbox Egress 집행 체인" src="images/opensandbox-egress.png" width="900px" >}}

[Figure 4]는 Sandbox에서 외부로 향하는 Egress Traffic의 집행 체인을 나타내고 있다. Sandbox 내부의 Code가 외부로 나가는 Egress Traffic은 Sandbox Pod에 주입되는 **Egress Sidecar**를 통해서 제어된다. Egress Sidecar는 Sandbox 생성 요청에 `networkPolicy`가 포함된 경우에만 주입되며, `[egress].mode` 설정에 따라서 세 가지 수준의 집행을 제공한다.

| Mode | 집행 방식 | 특징 |
|---|---|---|
| `dns` | DNS Proxy | Domain 단위 허용/거부. IP/CIDR Rule은 집행되지 않음 |
| `dns+nft` | DNS Proxy + nftables | Domain 단위에 더해 IP/CIDR 단위 차단 |
| `forward` | CONNECT Relay | 모든 Sandbox의 모든 TCP 연결을 지정된 Upstream Proxy로 강제 중계. `networkPolicy` 유무와 무관하게 모든 Sandbox에 Sidecar 주입 |

```shell {caption="[Shell 5] Domain 허용/거부 집행과 동적 allow Set"}
# Create a sandbox whose entrypoint loops curl to an allowed and a denied domain
$ curl -s -X POST http://127.0.0.1:18080/sandboxes -H "OPEN-SANDBOX-API-KEY: $API_KEY" -H "Content-Type: application/json" -d '{
    "image": {"uri": "curlimages/curl:latest"},
    "entrypoint": ["sh", "-c", "sleep 10; while true; do echo \"--- allowed pypi.org:\"; curl -sS -o /dev/null -w \"%{http_code}\\n\" -m 5 https://pypi.org/ 2>&1; echo \"--- denied example.com:\"; curl -sS -o /dev/null -w \"%{http_code}\\n\" -m 5 https://example.com/ 2>&1; sleep 30; done"],
    "timeout": 1800,
    "resourceLimits": {"cpu": "250m", "memory": "256Mi"},
    "networkPolicy": {"defaultAction": "deny", "egress": [{"action": "allow", "target": "pypi.org"}]}
  }' | python3 -m json.tool
{
    "id": "f1999826-766a-46bf-84b7-3bb60b4a4ceb",
    "status": {
        "state": "Running",
...

# stdout of the entrypoint: curl results for the allowed and denied domains
$ kubectl -n opensandbox logs f1999826-766a-46bf-84b7-3bb60b4a4ceb-0 -c sandbox --tail=6
000
--- allowed pypi.org:
200
--- denied example.com:
curl: (6) Could not resolve host: example.com
000

# Egress sidecar logs for the denied and allowed domains
$ kubectl -n opensandbox logs f1999826-766a-46bf-84b7-3bb60b4a4ceb-0 -c egress | grep -E 'question=\\"example.com\\"|egress outbound' | tail -3
{"level":"info","ts":"2026-12-10T07:37:42.879Z","logger":"opensandbox.egress","msg":"egress outbound","sandbox_id":"f1999826-766a-46bf-84b7-3bb60b4a4ceb","opensandbox.event":"egress.outbound","target.host":"pypi.org","target.ips":["2a04:4e42::223","2a04:4e42:600::223","2a04:4e42:400::223","2a04:4e42:200::223"]}
{"level":"warn","ts":"2026-12-10T07:37:43.000Z","logger":"opensandbox.egress","msg":"[dns] denied by policy (remote=10.210.109.11 question=\"example.com\")","sandbox_id":"f1999826-766a-46bf-84b7-3bb60b4a4ceb"}
{"level":"warn","ts":"2026-12-10T07:37:43.000Z","logger":"opensandbox.egress","msg":"[dns] denied by policy (remote=10.210.109.11 question=\"example.com\")","sandbox_id":"f1999826-766a-46bf-84b7-3bb60b4a4ceb"}

# Resolved IPs of the allowed domain in the dynamic allow set
$ kubectl -n opensandbox exec f1999826-766a-46bf-84b7-3bb60b4a4ceb-0 -c egress -- nft list set inet opensandbox dyn_allow_v4
table inet opensandbox {
	set dyn_allow_v4 {
		type ipv4_addr
		timeout 6m
		elements = { 151.101.0.223 timeout 1m30s expires 1m6s990ms, 151.101.64.223 timeout 1m30s expires 1m6s990ms,
			     151.101.128.223 timeout 1m30s expires 1m6s990ms, 151.101.192.223 timeout 1m30s expires 1m6s990ms }
	}
}
```

[Shell 5]는 `defaultAction`을 `deny`로 두고 `pypi.org`만 허용하는 `networkPolicy`와 함께, 허용 Domain과 거부 Domain에 반복해서 curl을 수행하는 Entrypoint로 Sandbox를 생성하고 집행 결과를 확인한 실측이다. Sandbox 내부에서 `pypi.org` 요청은 200으로 성공하지만, `example.com`은 DNS 해석 단계에서 차단되어 curl이 주소를 찾지 못한다. Sidecar 로그에서 거부된 질의는 `[dns] denied by policy` Warn 로그로, 허용된 질의는 해석된 IP 목록이 담긴 `egress outbound` Event로 남는다. Cluster DNS의 Search Domain이 붙은 중간 질의 (`pypi.org.opensandbox.svc.cluster.local` 등) 도 Policy에 매칭되지 않아 거부 로그로 남기 때문에, 허용 Domain의 질의에도 거부 로그가 섞여 나타난다. 허용 Domain의 해석 IP는 nftables의 `dyn_allow_v4` Set에 TTL과 함께 추가되어, Domain 단위 허용이 IP 단위의 nftables 집행으로 이어진다.

Egress 집행에서 주목할 부분은 **신뢰할 수 없는 Code를 전제로 한 Bootstrap 순서**이다. Kubernetes에서는 `egress-init` Init Container가 Workload Container가 시작되기 전에 Default-Deny nftables Fence를 먼저 설치하고, Egress Sidecar가 초기화를 완료하면 Fence를 실제 Policy로 원자적으로 교체한다. 이를 통해서 Sandbox Code가 Sidecar 초기화 이전의 시간 틈새를 이용하여 외부로 접근하는 것을 차단한다. 이는 협조적인 Workload를 전제로 하는 Service Mesh의 Sidecar 주입과 구별되는 지점이다.

Sandbox별 `networkPolicy`의 상세 Spec과 Volume, Snapshot을 포함한 BatchSandbox의 상세 동작은 [OpenSandbox BatchSandbox](../opensandbox-batch-sandbox/) 글에서 이어서 분석한다.

### 1.6. Node Agent

```text {caption="[Text 3] Node Agent의 기록 저장 구조"}
<cluster>/<namespace>/<sandbox_id>/<pod_uid>/<container>[.<generation>].log
```

[Text 3]은 Node Agent가 File 또는 Object Storage Sink에 기록을 적재하는 경로 구조를 나타내고 있다. Node Agent는 각 Node에서 Sandbox Container의 Log와 함께, Opt-In으로 eBPF 기반 Syscall 기록과 Fast Sandbox의 VM Console 출력을 수집하는 DaemonSet이다. Fluentd 같은 일반 Log Aggregator가 Pod를 기준으로 Log를 검색 백엔드에 전달하는 것과 달리, Node Agent는 종료된 Sandbox의 행위 증적을 `sandboxId`를 기준으로 아카이브한다. 신뢰할 수 없는 Code 실행 플랫폼에서 Abuse 조사나 Compliance 증적처럼 "이 Sandbox가 무엇을 출력하고 어떤 Syscall을 실행했는가"를 종료 후에 추적하는 용도이다.

```shell {caption="[Shell 6] Node Agent의 Sandbox 기록 적재 확인"}
# Storage layout keyed by sandbox_id
$ kubectl -n addon-opensandbox exec opensandbox-alpha-kr-dev-opensandbox-node-agent-5j2wt -- \
    find /var/lib/opensandbox/nodeagent-data/alpha-kr-dev/opensandbox/3a81e698-c425-4450-a552-84771f459fd5
/var/lib/opensandbox/nodeagent-data/alpha-kr-dev/opensandbox/3a81e698-c425-4450-a552-84771f459fd5
/var/lib/opensandbox/nodeagent-data/alpha-kr-dev/opensandbox/3a81e698-c425-4450-a552-84771f459fd5/4fbac278-c571-4d9e-a5c5-219028a0dc29
/var/lib/opensandbox/nodeagent-data/alpha-kr-dev/opensandbox/3a81e698-c425-4450-a552-84771f459fd5/4fbac278-c571-4d9e-a5c5-219028a0dc29/sandbox.log

# Exec records from [Shell 1]: the executed command itself and its lifecycle, queried by command_id
$ kubectl -n addon-opensandbox exec opensandbox-alpha-kr-dev-opensandbox-node-agent-5j2wt -- \
    grep 0f298014353642e1a7e4bee8aa3ec1d6 /var/lib/opensandbox/nodeagent-data/alpha-kr-dev/opensandbox/3a81e698-c425-4450-a552-84771f459fd5/4fbac278-c571-4d9e-a5c5-219028a0dc29/sandbox.log
2026-12-10T07:52:45.430967097Z stdout {"level":"info","ts":"2026-12-10T07:52:45.430Z","msg":"command: received python3 -c \"print(21 * 2)\"","command_id":"0f298014353642e1a7e4bee8aa3ec1d6"}
2026-12-10T07:52:45.431592277Z stdout {"level":"info","ts":"2026-12-10T07:52:45.431Z","msg":"sse: OnExecuteInit write type=init text=0f298014353642e1a7e4bee8aa3ec1d6","command_id":"0f298014353642e1a7e4bee8aa3ec1d6"}
2026-12-10T07:52:45.443630619Z stdout {"level":"info","ts":"2026-12-10T07:52:45.443Z","msg":"sse: OnExecuteComplete write type=execution_complete elapsed_ms=12","command_id":"0f298014353642e1a7e4bee8aa3ec1d6"}

# HTTP access log of the request relayed by the gateway in [Shell 2]
$ kubectl -n addon-opensandbox exec opensandbox-alpha-kr-dev-opensandbox-node-agent-5j2wt -- \
    grep " stderr " /var/lib/opensandbox/nodeagent-data/alpha-kr-dev/opensandbox/3a81e698-c425-4450-a552-84771f459fd5/4fbac278-c571-4d9e-a5c5-219028a0dc29/sandbox.log
2026-12-10T07:52:58.932112069Z stderr 10.210.74.112 - - [10/Dec/2026 07:52:58] "GET / HTTP/1.1" 200 -
```

[Shell 6]은 [Shell 1]의 Sandbox가 생성된 Node의 Node Agent Pod에서 적재 구조를 확인한 실측 결과이다. [Text 3]의 경로 구조대로 Cluster 이름, Namespace, `sandbox_id`, `pod_uid` 아래에 `sandbox` Container의 로그가 쌓이며, 첫 세대의 기록은 generation 접미사 없이 `sandbox.log`로 기록된다. 각 줄에는 수집 시각과 stdout/stderr 스트림 구분이 함께 붙는다.

적재된 파일에서 [Shell 1]의 Exec는 `command_id`로 조회할 수 있으며, 실행한 명령 자체 (`command: received`) 와 실행 Event가 execd의 로그로 남는다. 다만 명령의 stdout (`42`) 은 SSE Stream으로 Client에게만 전달되기 때문에 적재 파일에는 남지 않는다. [Shell 2]에서 Gateway (`10.210.74.112`) 가 중계한 요청은 HTTP Server의 접근 로그로 남는다. Node Agent 자체의 stdout은 기동 배너 외의 로그를 남기지 않기 때문에, 수집의 결과는 로그가 아니라 이 적재 경로에서 확인한다.

경로의 최상위가 Pod가 아니라 `sandbox_id`인 이유는 Sandbox와 Pod가 1:1이 아니기 때문이다. Pause/Resume은 Pod를 제거하고 재생성하는 방식이기 때문에 하나의 Sandbox가 수명 동안 여러 Pod를 거치며, 세대가 바뀐 Pod의 기록은 `pod_uid`와 `generation`으로 구분되어 같은 `sandbox_id` 아래에 모인다. Pool의 Pre-Warmed Pod는 생성 시점에는 소유 Sandbox가 정해지지 않기 때문에 할당 전까지 수집에서 제외되고, 할당된 이후부터 해당 Sandbox의 기록으로 수집된다. Fast Sandbox의 VM Console 출력은 Container Log가 아니기 때문에 Pod 기준 수집 체계로는 모을 수 없는 기록이다.

조회 관점에서도 기준은 `sandboxId`이다. API를 이용하는 Tenant에게 Pod 이름은 노출되지 않기 때문에 감사 질의는 sandboxId로 들어오며, Pod 기준으로 적재하면 조회 시점에 Sandbox와 Pod의 매핑을 역추적해야 하지만 그 매핑은 Pod 종료 후 Kubernetes에 남지 않는다. sandboxId 기준 적재는 이 조각 맞추기를 적재 시점에 미리 끝내두는 설계이다.

### 1.7. Telemetry

OpenSandbox의 Metric 경로는 Prometheus가 수집해가는 `/metrics` Endpoint가 아니라 **OpenTelemetry OTLP Push**를 기준으로 설계되어 있다. 각 Component가 설정된 OTLP Endpoint로 Metric을 직접 내보내며, Sandbox Pod 내부의 execd도 Server를 거치지 않고 직접 내보낸다. execd는 OTLP Endpoint가 설정되지 않은 경우 `HOST_IP` 환경변수, `/etc/hostinfo`, `sandbox.host.local` 순서로 Node 주소를 탐색하여 내보내기 때문에, Node마다 OpenTelemetry Collector를 두는 DaemonSet 구성을 전제로 한다. Controller가 내보내는 용량 Gauge도 controller-runtime의 `/metrics` Endpoint가 아니라 같은 OTLP 경로로만 노출된다.

실행과 용량 관점의 핵심 Metric은 다음과 같다.

* `execd.execution.duration` : Sandbox 내부 실행의 소요시간 Histogram이다. 실행 경로를 나타내는 `operation` Label은 `run_code`, `run_command`, `run_in_session` 값을 가지며, `result` Label은 `success`와 `failure`로 구분된다.
* `execd.system.*` : Sandbox의 Process 수, CPU, Memory, Network 사용량 Gauge와 OOM Kill Counter이다. Node나 Pod 외부에서 관측하는 값이 아니라 execd가 Sandbox의 cgroup을 직접 읽는 값이다.
* `controller.pool.pods` : Pool의 Pod 수를 `state` Label의 `total`, `allocated`, `available`, `updated`로 구분하는 Gauge이다. Sandbox에게 할당된 Pod와 할당 대기 중인 Pod가 구분되기 때문에 Pool의 포화도를 보여준다.
* `controller.batchsandbox.count` : BatchSandbox의 수를 Phase와 할당 방식 별로 구분하는 Gauge이다.

Metric에서 주목할 부분은 실행한 명령어 본문이 어떤 Label에도 포함되지 않는다는 점이다. 명령어는 무한에 가까운 Cardinality를 가지며 Secret이 포함될 수 있기 때문에, "무엇을 실행했는가"는 Metric이 아니라 [Shell 6]과 같이 Node Agent가 적재하는 execd의 `command: received` 로그로 추적하는 구조이다. `result` Label의 `failure`는 Platform 오류뿐만 아니라 사용자 Code가 0이 아닌 Exit Code로 종료한 경우도 포함하기 때문에, Platform 장애 신호가 아니라 사용량의 경향 지표에 가깝다.

모든 execd Metric에는 `sandbox_id` 속성이 붙는데, Sandbox는 수명이 짧기 때문에 Collector에서 집계하지 않으면 단명 시계열이 Sandbox 수만큼 쌓인다. 한편 execd는 Trace를 내보내지 않기 때문에, Client에서 Server와 Gateway를 거쳐 Sandbox에 도달하는 분산 Trace를 구성해도 실제 실행 구간은 Span 없이 비게 되며, 실행 시간은 `execd.execution.duration`의 집계로만 관측된다.

## 2. 참조

* OpenSandbox GitHub: [https://github.com/opensandbox-group/OpenSandbox](https://github.com/opensandbox-group/OpenSandbox)
* OpenSandbox Server Configuration: [https://github.com/opensandbox-group/OpenSandbox/blob/main/server/configuration.md](https://github.com/opensandbox-group/OpenSandbox/blob/main/server/configuration.md)
* OpenSandbox Manifests: [https://github.com/opensandbox-group/OpenSandbox/tree/main/manifests](https://github.com/opensandbox-group/OpenSandbox/tree/main/manifests)
* Kubernetes agent-sandbox: [https://github.com/kubernetes-sigs/agent-sandbox](https://github.com/kubernetes-sigs/agent-sandbox)
