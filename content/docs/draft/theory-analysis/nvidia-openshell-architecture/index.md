---
title: NVIDIA OpenShell Architecture
draft: true
---

**OpenShell**은 NVIDIA가 공개한 AI Agent용 Sandbox Runtime이다. Agent를 정책이 지배하는 Sandbox 안에서 실행하면서 파일 접근, System Call, 네트워크 연결을 Kernel 수준에서 통제하고, 정책이 허용하지 않는 모든 동작을 거부한다. Rust로 작성된 Apache 2.0 오픈소스이며, 본 글은 0.1.13 Version을 기준으로 Kubernetes Runtime 위에서의 Architecture를 분석한다.

{{< figure caption="[Figure 1] OpenShell 전체 Architecture" src="images/overall-architecture.png" width="900px" >}}

OpenShell의 구성 요소는 [Figure 1]과 같이 신뢰 경계를 기준으로 나뉜다.

- **Gateway** : Control Plane에 해당한다. Sandbox의 생성과 삭제 같은 Lifecycle을 관리하고, 정책과 Provider 자격증명을 보관하여 Sandbox에 전달하며, 사용자 인증(mTLS, OIDC)과 Sandbox로의 접속(SSH 터널, Service Routing)을 담당한다. Sandbox를 실제로 만드는 방식은 Compute Driver로 추상화되어 있고 Docker, Podman, Kubernetes, MicroVM을 지원한다.
- **Supervisor** : 신뢰 경계의 신뢰 측에서 동작하는 정책 판정자다. Sandbox가 중계한 네트워크 요청을 정책과 대조하고, 승인된 요청만 실제 연결을 열어 대신 중계하며, 정책이 허용하는 목적지에만 실제 자격증명을 주입한다. Gateway와의 연결을 유지하면서 정책 갱신과 로그 전달도 담당한다.
- **Sandbox Runtime** : Workload 내부의 비신뢰 측에서 Agent를 자신의 Child Process로 실행한다. `/proc` 기반의 신뢰된 관찰로 요청을 보낸 프로그램을 식별하고, seccomp User Notification으로 TCP 연결과 DNS 조회를 가로채 Supervisor에게 넘긴다. 스스로는 어떤 정책 판정도 하지 않는다.
- **Policy** : Sandbox가 접근할 수 있는 파일(Landlock), 실행 사용자, Binary별 네트워크 목적지와 요청을 기술하는 YAML이다. 정의되지 않은 것은 모두 거부된다.
- **Policy Prover** : Gateway 안에서 동작하며, Agent가 제안한 정책 변경이 새로 허용하게 되는 위험한 접근(자격증명이 실리는 새 Host, 새 HTTP Method, Cloud Metadata Endpoint 등)을 형식 검증으로 찾아내 자동 승인을 차단한다.

## 1.1. Test 환경 구축

Kubernetes Runtime은 두 가지 사전 조건을 요구한다. Sandbox Pod 생성을 담당하는 kubernetes-sigs의 **Agent Sandbox** Controller와 CRD가 설치되어 있어야 하고, Sandbox Namespace에서 Ingress와 Egress NetworkPolicy를 모두 집행하는 CNI Plugin이 동작해야 한다. NetworkPolicy가 집행되지 않으면 Workload가 Supervisor를 우회하여 직접 네트워크에 도달할 수 있기 때문이다.

```yaml {caption="[File 1] Kind Cluster 구성 (kind-cluster.yaml)"}
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
name: openshell
networking:
  disableDefaultCNI: true
  podSubnet: 10.244.0.0/16
nodes:
  - role: control-plane
  - role: worker
  - role: worker
```

본 글의 Test 환경은 [File 1]과 같이 Worker Node 2대의 Kind Cluster로 구성한다. Kind의 기본 CNI Plugin인 kindnet은 NetworkPolicy를 집행하지 않으므로 `disableDefaultCNI`로 비활성화하고 Calico를 설치한다. Calico 적용시 IPPool CIDR(`CALICO_IPV4POOL_CIDR`)을 `podSubnet`과 동일하게 지정해야 하고, `podSubnet`은 Kind가 이용하는 Docker Network 대역과 겹치지 않아야 한다. Calico 설치 후 Agent Sandbox의 release manifest를 적용하고, OpenShell은 Helm Chart(`oci://quay.io/ai-openshell/charts/openshell`)로 설치한다.

```shell {caption="[Shell 1] Kind Cluster의 OpenShell 설치 상태"}
$ kubectl get nodes
NAME                     STATUS  ROLES          VERSION
openshell-control-plane  Ready   control-plane  v1.37.0
openshell-worker         Ready   <none>         v1.37.0
openshell-worker2        Ready   <none>         v1.37.0

$ kubectl -n openshell get pods,svc,sts,pvc
NAME              READY   STATUS    RESTARTS   AGE
pod/openshell-0   1/1     Running   0          55s

NAME                     TYPE        CLUSTER-IP      EXTERNAL-IP   PORT(S)             AGE
service/openshell        ClusterIP   10.96.175.170   <none>        8080/TCP,9090/TCP   55s
service/openshell-peer   ClusterIP   None            <none>        8080/TCP            55s

$ kubectl -n agent-sandbox-system get pods
NAME                                       READY   STATUS    RESTARTS   AGE
agent-sandbox-controller-6bb56b86c-sjt9z   1/1     Running   0          82s

$ kubectl get crd | grep agents.x-k8s.io
sandboxes.agents.x-k8s.io   Namespaced   v1beta1(storage)   2026-12-22T05:12:58Z
```

[Shell 1]과 같이 Helm Chart로 설치된 OpenShell Gateway가 StatefulSet으로 동작하고, Agent Sandbox Controller와 CRD가 함께 설치되어 있는 것을 확인할 수 있다. Gateway는 8080 Port로 gRPC API를, 9090 Port로 Metrics를 제공하며, Helm Chart가 설치 시점에 mTLS 인증서와 JWT Key를 자동 생성한다. Sandbox 상태 저장소로는 PVC 위의 sqlite를 이용한다.

```toml {caption="[File 2] Gateway 설정 파일 발췌 (gateway.toml)"}
[openshell.gateway]
compute_driver = "kubernetes"
policy_validation_failure_mode = "fail_closed"

[openshell.drivers.kubernetes]
namespace = "openshell"
default_image = "nvcr.io/nvidia/base/ubuntu:24.04"
supervisor_image = "quay.io/ai-openshell/supervisor:0.1.13"
sandbox_runtime = { boundary_port = 5500 }
workspace_mode = "shared"
```

[File 2]는 Helm Chart가 렌더링한 Gateway 설정에서 핵심 항목만 발췌한 것이다. `compute_driver`로 Kubernetes Driver를 선택하고, Sandbox가 생성될 Namespace와 Workload의 기본 이미지, Supervisor 이미지, Supervisor가 Workload에 접속하는 `boundary_port`를 지정한다. `policy_validation_failure_mode`가 `fail_closed`라서 정책 검증에 실패하면 Sandbox 실행 자체가 거부된다.

```shell {caption="[Shell 2] CLI의 Gateway 등록과 연결 확인"}
$ openshell gateway add https://127.0.0.1:18081 --local --name kind
✓ Gateway 'kind' added and set as active

$ openshell status
Server Status

  Gateway: kind
  Server: https://127.0.0.1:18081
  Status: Connected
  Authentication: Authenticated (mTLS transport)
  Version: 0.1.13
```

[Shell 2]와 같이 Gateway Service를 Port Forward한 뒤, Helm Chart가 생성한 Client TLS 번들(`openshell-client-tls` Secret)을 `~/.config/openshell/gateways/<name>/mtls/`에 복사하고 CLI에 Gateway를 등록하면 mTLS로 연결된다.

## 2. Kubernetes 위의 Sandbox

```shell {caption="[Shell 3] Sandbox 생성"}
$ openshell sandbox create --name demo --detach -- sleep 3600

Created sandbox: demo

  [0.0s] Requesting compute...
[5.0s] Sandbox allocated
[5.6s] Pulling image quay.io/ai-openshell/sandbox:0.1.13
[22.8s] Pulling image nvcr.io/nvidia/base/ubuntu:24.04
[30.3s] Image pulled
```

[Shell 3]과 같이 `sandbox create` 명령으로 Sandbox를 생성하면 두 개의 이미지를 받는다. 하나는 Agent가 동작할 Workload 이미지이고, 다른 하나는 Workload 안에 주입되는 Sandbox Runtime 이미지다. 마지막 인자로 전달한 명령이 Sandbox의 Main Process가 되며, Main Process가 종료되면 Sandbox는 `Completed` 상태로 전이한다.

```shell {caption="[Shell 4] Sandbox 생성시 만들어지는 Kubernetes Resource"}
$ kubectl -n openshell get sandboxes.agents.x-k8s.io,pods,svc,networkpolicy,pvc
NAME            READY   REASON              AGE
default--demo   True    DependenciesReady   8m1s

NAME                                                 READY  STATUS   NODE
default--demo                                        1/1    Running  openshell-worker2
os-supervisor-bda5c7bd-cc1d-4065-8703-4c00cc3e81b2   1/1    Running  openshell-worker2

NAME                                                         TYPE        CLUSTER-IP      PORT(S)
service/os-boundary-bda5c7bd-...                             ClusterIP   10.96.19.129    5500/TCP
service/os-supervisor-bda5c7bd-...                           ClusterIP   10.96.146.136   5500/TCP

NAME                                                                              POD-SELECTOR
networkpolicy.networking.k8s.io/openshell-sandbox-supervisors                     openshell.ai/boundary-role=supervisor
networkpolicy.networking.k8s.io/openshell-sandbox-workloads                       openshell.ai/boundary-role=workload
networkpolicy.networking.k8s.io/os-control-bda5c7bd-...                           openshell.ai/boundary-pair=bda5c7bd-...

NAME                                                      CAPACITY   STORAGECLASS
persistentvolumeclaim/workspace-default--demo             2Gi        standard
```

[Shell 4]는 Sandbox 하나가 만들어낸 Kubernetes Resource를 나타내고 있다. 지면 관계상 일부 열은 생략하였다. Gateway의 Kubernetes Driver는 Agent Sandbox CRD의 Sandbox Resource를 생성하고, Agent Sandbox Controller가 그 Resource로부터 Workload Pod(`default--demo`)를 만든다. Supervisor는 Workload와 분리된 별도 Pod로 생성되며, Workload의 `boundary_port`(5500)를 가리키는 Service와 Workspace 보존용 PVC가 함께 만들어진다. Sandbox 이름 앞의 `default--`는 Workspace 이름이다. Supervisor와 Workload 사이의 통신이 Service를 경유하므로 두 Pod는 서로 다른 Node에 배치될 수 있으며, 이번 실측에서는 둘 다 `openshell-worker2`에 배치되었다.

```shell {caption="[Shell 5] Workload Pod와 Supervisor Pod의 구성"}
===== workload pod =====
init: openshell-sandbox-bootstrap image=quay.io/ai-openshell/sandbox:0.1.13
init: workspace-init image=nvcr.io/nvidia/base/ubuntu:24.04
container: agent image=nvcr.io/nvidia/base/ubuntu:24.04 ports=[{"containerPort":5500,"name":"sandbox-control"}]
  securityContext={"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]},"runAsGroup":10001,"runAsNonRoot":true,"runAsUser":10001}

===== supervisor pod =====
container: supervisor image=quay.io/ai-openshell/supervisor:0.1.13
  securityContext={"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]},"readOnlyRootFilesystem":true,"runAsGroup":10001,"runAsNonRoot":true,"runAsUser":10001}
```

[Shell 5]와 같이 Workload Pod는 Init Container 두 개로 실행을 준비한다. `openshell-sandbox-bootstrap`이 Sandbox Runtime 바이너리를 Volume에 풀어 Workload 이미지 안에 주입하고, Agent Container는 Capability가 모두 제거된 비root 사용자(`10001`)로 실행된다. 사용자 이미지에 OpenShell 관련 내용을 포함할 필요가 없는 구조다.

{{< figure caption="[Figure 2] Sandbox 하나가 만들어내는 Kubernetes Resource 구성" src="images/kubernetes-resources.png" width="1000px" >}}

[Figure 2]는 지금까지 확인한 Kubernetes Resource들의 관계를 나타내고 있다. 각 Object의 역할은 다음과 같다.

- **StatefulSet** `openshell` : Gateway 본체다. Service `openshell`로 gRPC API(8080)와 Metrics(9090)를 노출하고, Headless Service `openshell-peer`가 Pod의 고정 DNS 이름을 제공한다. Gateway Pod는 설정 파일(gateway.toml)을 ConfigMap `openshell-config`로, mTLS 인증서와 JWT Key를 Secret(`openshell-server-tls`, `openshell-jwt-keys`, `openshell-client-tls`)으로 마운트하며, 상태는 PVC `openshell-data-openshell-0` 위의 sqlite에 저장한다. CLI는 이 중 `openshell-client-tls`의 Client 인증서를 복사해 이용한다.
- **Sandbox** `default--demo` : Gateway의 Kubernetes Driver가 생성하는 Agent Sandbox CRD의 인스턴스다. Workload Pod의 `podTemplate`과 Workspace PVC의 `volumeClaimTemplates`를 담고 있으며, Agent Sandbox Controller가 이를 감시하여 Workload Pod와 Workspace PVC를 생성한다.
- **Workload Pod** `default--demo` : Agent가 실행되는 비신뢰 측 Pod다. Init Container가 Sandbox Runtime을 주입하고, Secret `os-sandbox-<id>`로부터 Bootstrap 설정을 전달받는다.
- **Supervisor Pod** `os-supervisor-<id>` : 신뢰 측에서 정책 판정을 담당하는 Pod다. Workload와 Pod 수준에서 분리되어 있어 Agent가 Supervisor의 메모리와 설정에 접근할 수 없다. Agent Sandbox Controller가 아니라 Gateway가 직접 생성하며, `ownerReference`가 Sandbox를 가리키고 있어 Sandbox가 삭제되면 함께 정리된다.
- **Service** `os-boundary-<id>`, `os-supervisor-<id>` : 각각 Workload의 `boundary_port`(5500)와 Supervisor의 5500 Port를 가리키며, 두 Pod 사이의 중재 채널이 Node 배치와 무관하게 유지되도록 한다.
- **NetworkPolicy** `openshell-sandbox-workloads`, `os-control-<id>`, `openshell-sandbox-supervisors` : Workload의 Ingress와 Egress를 짝 Supervisor의 5500 Port로만 제한하고, Supervisor에는 전체 Egress를 허용한다. `openshell-sandbox-ssh`는 Gateway가 관리하는 Pod(`openshell.ai/managed-by=openshell`)를 대상으로 SSH 접속 경로를 허용한다.
- **PVC** `workspace-default--demo` : Sandbox의 Workspace(`/sandbox`)를 보존하는 저장소다.
- **Secret** `os-sandbox-<id>` : Sandbox Runtime의 Bootstrap 설정을 담아 Workload Pod에 Volume으로 전달한다.

NetworkPolicy는 신뢰 경계의 바깥 울타리(Outer Network Fence) 역할을 한다. Workload Pod는 Ingress로 Supervisor의 `boundary_port` 접속만 허용받고, Egress도 자신과 짝(`openshell.ai/boundary-pair`)인 Supervisor를 향한 5500 Port만 허용된다. 즉 Workload가 먼저 여는 연결은 Supervisor와의 중재 채널이 유일하고, 그 밖의 모든 Egress는 CNI Plugin 수준에서 차단된다. 반면 Supervisor Pod는 자유로운 Egress를 가지며, 승인된 요청의 실제 연결은 모두 Supervisor가 연다.

## 3. 네트워크 정책 집행 경로

```shell {caption="[Shell 6] 기본 정책에서의 네트워크 차단과 DNS 응답"}
$ openshell sandbox exec demo -- bash -c 'timeout 5 bash -c "echo > /dev/tcp/example.com/443" && echo TCP_OK || echo TCP_BLOCKED'
bash: connect: Permission denied
TCP_BLOCKED

$ openshell sandbox exec demo -- getent hosts example.com
198.18.0.2      example.com
```

[Shell 6]은 정책을 지정하지 않은 Sandbox의 기본 동작을 나타내고 있다. TCP 연결은 connect System Call 단계에서 `Permission denied`로 거부되는데, Sandbox Runtime이 seccomp User Notification으로 connect를 가로채 Supervisor에게 판정을 넘기고, 기본 정책에는 `network_policies`가 없으므로 모든 목적지가 거부되기 때문이다. 흥미로운 부분은 DNS 조회인데, 차단 대신 `198.18.0.2`라는 합성 IP가 돌아온다. Supervisor의 Policy DNS가 Hostname마다 Benchmark 대역(198.18.0.0/15)의 합성 IP를 발급해 두고, 이후 그 IP로 향하는 TCP 연결을 Hostname 기반 정책으로 판정하기 위해서다.

```shell {caption="[Shell 7] Sandbox에 주입되는 Supervisor CA 환경 변수"}
$ openshell sandbox exec demo -- env | sort | grep -i -E 'proxy|ssl|cert'
CURL_CA_BUNDLE=/run/openshell-supervisor-ca/material/ca-bundle.crt
NODE_EXTRA_CA_CERTS=/run/openshell-supervisor-ca/material/ca.crt
REQUESTS_CA_BUNDLE=/run/openshell-supervisor-ca/material/ca-bundle.crt
SSL_CERT_FILE=/run/openshell-supervisor-ca/material/ca-bundle.crt
```

[Shell 7]과 같이 Sandbox에는 Supervisor의 CA를 가리키는 표준 환경 변수들이 주입되어 있다. Supervisor가 TLS 연결을 중간에서 종단(Transparent MITM)하여 HTTP Method나 경로 같은 요청 수준까지 정책을 집행하고, 정책이 허용하는 Endpoint의 요청에만 실제 자격증명을 끼워 넣기 위한 장치다. Agent는 Placeholder 자격증명만 보게 되고 실제 값은 Supervisor만 다룬다.

```yaml {caption="[File 3] bash에 example.com만 허용하는 정책"}
version: 1
filesystem_policy:
  include_workdir: true
  read_only: [/bin, /usr, /lib, /proc, /dev/urandom, /etc, /var/log, /sys/fs/cgroup]
  read_write: [/tmp, /dev/null]
landlock:
  compatibility: best_effort
network_policies:
  allow_example:
    endpoints:
      - host: example.com
        port: 443
    binaries:
      - path: /usr/bin/bash
```

```shell {caption="[Shell 8] 정책 적용 이후의 허용과 차단"}
$ openshell policy set --policy policy-allow-example.yaml demo
✓ Policy version 2 submitted (hash: 5fc4a696f34f)

$ openshell sandbox exec demo -- bash -c 'timeout 5 bash -c "echo > /dev/tcp/example.com/443" && echo TCP_OK || echo TCP_BLOCKED'
TCP_OK

$ openshell sandbox exec demo -- bash -c 'timeout 5 bash -c "echo > /dev/tcp/google.com/443" && echo TCP_OK || echo TCP_BLOCKED'
bash: connect: Permission denied
TCP_BLOCKED
```

[File 3]은 `/usr/bin/bash` Binary에 한해 `example.com:443`만 허용하는 정책이고, [Shell 8]은 적용 결과를 나타내고 있다. 허용 목록에 있는 example.com으로의 연결은 성공하지만 같은 Binary라도 google.com은 여전히 거부된다. 네트워크 규칙이 목적지뿐 아니라 요청을 보내는 Binary 단위로 매칭되므로, 같은 Sandbox 안에서도 프로그램마다 다른 네트워크 권한을 줄 수 있다.

정책을 라이브로 바꿀때는 두 가지 제약을 염두에 두어야 한다. Filesystem 정책은 Sandbox 시작 시점에 Landlock으로 고정되므로 동작 중인 Sandbox에서 `read_only` 경로를 제거하는 변경은 거부된다. 그리고 Supervisor가 Gateway 설정을 Polling으로 감지하기 때문에, `policy set` 직후 수십 초에서 수 분 동안은 이전 정책으로 판정될 수 있다.

```text {caption="[Text 1] Supervisor의 OCSF 형식 감사 로그 발췌"}
OCSF NET:OPEN [MED] DENIED /usr/bin/bash(83) -> example.com:443 [policy:- engine:opa] [reason:transparent_tcp_policy_denied]
OCSF CONFIG:LOADED [INFO] Policy reloaded successfully [policy_hash:5fc4a696f34f...]
OCSF NET:OPEN [INFO] ALLOWED /usr/bin/bash(98) -> example.com:443 [policy:allow_example engine:opa]
OCSF NET:REFUSE [MED] DENIED google.com [reason:policy_dns_ineligible]
OCSF CONFIG:OBSERVATION [INFO] Policy DNS staged unapproved name google.com synthetic=198.18.0.4 for TCP policy review
OCSF NET:OPEN [MED] DENIED /usr/bin/bash(105) -> google.com:443 [policy:- engine:opa] [reason:transparent_tcp_policy_denied]
```

[Text 1]은 Supervisor Pod의 로그에서 발췌한 정책 판정 기록이다. 모든 허용과 거부가 OCSF 형식으로 남고, 요청 Binary, 목적지, 매칭된 정책 이름, 판정 엔진(`engine:opa`), 거부 사유 코드까지 포함된다. 네트워크 규칙의 실제 판정은 Supervisor 내부의 OPA 엔진이 수행하는 것을 확인할 수 있다.

{{< figure caption="[Figure 3] 네트워크 요청 중재 경로" src="images/mediation-path.png" width="900px" >}}

[Figure 3]은 네트워크 요청이 중재되는 전체 경로를 나타내고 있다. Agent가 TCP 연결을 열거나 DNS를 조회하면, Sandbox Runtime이 seccomp User Notification으로 이를 가로채고 `/proc` 관찰로 호출 Binary를 식별한다. 요청은 Supervisor와의 단일 중재 채널(TLS와 Sandbox JWT로 인증되는 HTTP/2 연결, Kubernetes에서는 boundary Service의 TCP)을 통해 전달되고, Supervisor가 OPA로 정책을 판정하여 승인된 경우에만 실제 연결을 열어 중계한다. Workload의 다른 모든 Egress는 NetworkPolicy가 막고 있으므로, Agent는 어떤 방법으로도 이 중재 경로를 우회할 수 없다. Supervisor와의 연결이 끊어지면 Agent는 동결(Freeze)되는 Fail-Closed 설계다.

```shell {caption="[Shell 9] Sandbox 간 연결과 자기 자신으로의 연결 시도"}
$ openshell sandbox exec sb-a -- bash -c 'timeout 5 bash -c "echo > /dev/tcp/10.244.145.79/5500" && echo TCP_OK || echo TCP_BLOCKED'
bash: connect: Permission denied
bash: line 1: /dev/tcp/10.244.145.79/5500: Permission denied
TCP_BLOCKED

$ openshell sandbox exec sb-a -- getent hosts os-boundary-71508ecb-....openshell.svc.cluster.local
198.18.0.2      os-boundary-71508ecb-....openshell.svc.cluster.local

$ openshell sandbox exec sb-c -- bash -c 'timeout 5 bash -c "echo > /dev/tcp/127.0.0.1/5500" && echo TCP_OK || echo TCP_BLOCKED'
bash: line 1: /dev/tcp/127.0.0.1/5500: Permission denied
TCP_BLOCKED
```

[Shell 9]는 Sandbox 사이의 연결과 Sandbox가 자기 자신으로 여는 연결을 시도한 결과다. Sandbox sb-a에서 다른 Sandbox sb-b의 Pod IP(`10.244.145.79`)로의 연결도, Sandbox sb-c에서 자기 Pod 안의 boundary Port(실제 Listener가 있는 `127.0.0.1:5500`)로의 연결도 모두 connect 단계에서 거부된다. 다른 Sandbox라서 막히는 것이 아니라, seccomp로 가로챈 connect는 합성 IP 대역이 아닌 모든 목적지가 거부되기 때문에 loopback과 자기 Pod IP도 예외가 아니다. Cluster 내부 Service 이름의 DNS 조회 역시 실제 ClusterIP 대신 합성 IP가 반환된다. 지면 관계상 Service 이름의 UUID는 축약하였다.

정책으로 허용해도 Sandbox 간 연결은 열리지 않는다. 정책 `endpoints`에 상대 Pod IP를 넣는 것은 합성 IP 경유 구조상 효과가 없고, 상대 boundary Service의 Hostname을 넣으면 Policy DNS가 승인과 매핑까지 수행하지만 Cluster 내부 대역으로 resolve되는 목적지는 Sandbox Runtime의 **Network Broker** 단계에서 거부되어 OPA 판정 로그조차 남지 않는다. 설령 중계가 열리더라도 상대 Workload의 NetworkPolicy가 Ingress를 짝 Supervisor의 5500 Port만 허용하므로 CNI 수준에서 다시 차단된다. Sandbox는 서로에게도, 자기 자신에게도 정책 밖의 연결을 열 수 없다.

## 4. 참조

* NVIDIA OpenShell GitHub : [https://github.com/NVIDIA/OpenShell](https://github.com/NVIDIA/OpenShell)
* OpenShell Architecture 문서 : [https://github.com/NVIDIA/OpenShell/blob/main/docs/about/architecture.mdx](https://github.com/NVIDIA/OpenShell/blob/main/docs/about/architecture.mdx)
* OpenShell Kubernetes Setup 문서 : [https://github.com/NVIDIA/OpenShell/blob/main/docs/kubernetes/setup.mdx](https://github.com/NVIDIA/OpenShell/blob/main/docs/kubernetes/setup.mdx)
* How NVIDIA OpenShell Reference Architecture Secures and Governs AI Agent Workloads at Scale - NVIDIA Blog : [https://developer.nvidia.com/blog/how-nvidia-openshell-reference-architecture-secures-and-governs-ai-agent-workloads-at-scale/](https://developer.nvidia.com/blog/how-nvidia-openshell-reference-architecture-secures-and-governs-ai-agent-workloads-at-scale/)
* Agent Sandbox - Kubernetes SIGs : [https://agent-sandbox.sigs.k8s.io](https://agent-sandbox.sigs.k8s.io)
* Install Calico on a Kind cluster - Calico Docs : [https://docs.tigera.io/calico/latest/getting-started/kubernetes/kind](https://docs.tigera.io/calico/latest/getting-started/kubernetes/kind)
