# OpenSandbox Sandbox 로그 수집 방식 정리 (Promtail + Loki)

> 2026-11-29. OpenSandbox v1.2.1 소스 분석 기준.
> 목표: 종료된 Sandbox의 로그를 `sandboxId` 기준으로 조회하되, Loki 인덱스 폭발 없이.

## 공통 전제: Loki에서 sandboxId 조회 방법

Loki 쿼리는 항상 2단계로 실행된다.

```
{namespace="opensandbox"} | sandbox_id="abc123"
 └── ① 인덱스 조회 (Stream 선택)   └── ② Chunk 스캔 + 라인 필터
```

- **Stream Label**: Push 페이로드의 Label 슬롯. Loki가 무조건 인덱싱한다.
  sandboxId처럼 고카디널리티 값을 넣으면 Sandbox마다 Stream이 생겨 인덱스가 폭발한다. **금지.**
- **Structured Metadata**: 각 로그 라인에 붙는 Key-Value 슬롯. 인덱스에 들어가지 않고
  Chunk에 저장되며, 쿼리 시 스캔+필터로 걸러진다 (본질적으로 grep).
  스캔 범위 = (저카디널리티 Label로 좁힌 Stream) × (조회 시간 범위)라서
  Sandbox Namespace + 활동 시간대 수준으로 좁히면 실용적으로 충분하다.
- 어느 슬롯에 담을지는 **Loki가 아니라 Promtail이 결정**한다 (보내는 위치 자체가 다름).
- Loki 측 요구사항: **Loki 3.x + Schema v13(TSDB) + `allow_structured_metadata`**
  (3.x 기본 on). 적용 전 버전/스키마 확인 필요.

## 방식 1: Promtail이 Pod 로그 직접 수집 (kubernetes_sd)

Sandbox Pod의 예약 Label `opensandbox.io/id`를 relabel로 꺼낸 뒤,
pipeline에서 Structured Metadata로 옮기고 Label에서는 제거한다.

```yaml
scrape_configs:
  - job_name: sandbox-pods
    kubernetes_sd_configs:
      - role: pod
    relabel_configs:
      # ① scrape 시점: Pod Label 값을 꺼내 일단 label로 (아직 index행)
      - source_labels: ['__meta_kubernetes_pod_label_opensandbox_io_id']
        target_label: 'sandbox_id'
      # (namespace 제한 등 일반 relabel 생략)
    pipeline_stages:
      # ② 라인 처리 시점: structured metadata 슬롯으로 복사 + label 슬롯에서 제거
      - structured_metadata:
          sandbox_id:
      - labeldrop:
          - sandbox_id
```

조회:

```logql
{namespace="opensandbox"} | sandbox_id="abc123"
```

- 장점: 추가 Component 없음. 기존 Promtail 구성에 scrape job 하나 추가.
- 한계: Container stdout/stderr만 수집. Syscall, Fast Sandbox VM Console 불가.
- Pause/Resume으로 Pod가 바뀌어도 새 Pod가 같은 `opensandbox.io/id` Label을
  달고 나오므로 세대 묶기는 자동 해결.
- Pool(BatchSandbox Pool)의 Pre-Warmed Pod는 할당 전에는 Sandbox Label이 없어
  수집돼도 sandboxId가 비어 있음 (할당 후부터 유효).

## 방식 2: Node Agent File Sink → Promtail tail

Node Agent(DaemonSet)가 Sandbox 단위로 정리해 HostPath에 쓴 파일을 Promtail이 tail한다.
sandboxId가 **파일 경로에 인코딩**되어 있으므로 Kubernetes relabel이 아예 필요 없다.

Node Agent 저장 경로:

```
<cluster>/<namespace>/<sandbox_id>/<pod_uid>/<container>[.<generation>].log
```

```yaml
scrape_configs:
  - job_name: sandbox-evidence
    static_configs:
      - targets: [localhost]
        labels:
          job: sandbox-evidence
          __path__: /var/lib/nodeagent/**/*.log   # promtail에 hostPath mount 필요
    pipeline_stages:
      - regex:
          source: filename
          expression: "/(?P<ns>[^/]+)/(?P<sandbox_id>[^/]+)/(?P<pod_uid>[^/]+)/[^/]+$"
      - structured_metadata:
          sandbox_id:
          pod_uid:
```

- 장점: Container Log 외에 **eBPF Syscall 기록(NDJSON), Fast Sandbox VM Console**까지
  같은 경로로 수집 가능 → Loki에서 Syscall 감사 질의까지 가능.
  Node Agent가 적재 시점에 Sandbox 단위 정리를 끝내준다.
- 주의 1 — **중복 수집**: Promtail 기본 Pod scrape가 같은 로그를 이미 긁고 있으면
  두 번 들어간다. Sandbox Namespace를 기본 scrape에서 제외하거나 한쪽만 사용.
- 주의 2 — **File Sink 동작 실측 필요**: Append 스트리밍인지(실시간 tail 가능),
  Node Agent 자체 Retention 정리가 Promtail이 읽기 전에 파일을 지우지 않는지 PoC에서 확인.
- 배경: Node Agent의 Object Storage Sink는 **Alibaba OSS SDK 전용**이라 AWS S3 직송 불가.
  File Sink + Promtail + (Loki chunk 저장소가 S3)면 결과적으로 S3 안착을 우회 달성.

## 비교와 선택 기준

| | 방식 1 (Pod 직접) | 방식 2 (Node Agent File) |
|---|---|---|
| 추가 Component | 없음 | Node Agent DaemonSet |
| 수집 범위 | Container Log | + Syscall(eBPF), VM Console |
| sandboxId 부착 | relabel + structured_metadata stage | 파일 경로 regex + structured_metadata stage |
| 중복 수집 위험 | 없음 (기본 경로 그대로) | 기본 Pod scrape와 중복 주의 |
| 전달/정리 시맨틱 | Promtail best-effort | Node Agent checkpoint + 공백 Marker (tail 구간은 best-effort) |

- **PoC/일반 로그 조회**: 방식 1로 충분. node_agent 토글 off 가능.
- **Syscall 감사, fsb Console, 증적 수준 요구**: 방식 2 (또는 Node Agent OSS/File 원본 유지).
- Compliance급 증적(WORM 등)이 필요하면 Loki 경유 자체가 부적합 —
  Node Agent의 Object Storage Sink 직송이 필요하고, AWS에서는 S3 Sink upstream 기여가 전제.

## 관련 사실 (소스 확인)

- Sandbox Pod 예약 Label: `opensandbox.io/id`, `opensandbox.io/tenant`, `opensandbox.io/expires-at`
- Node Agent Source: `container-logs`(기본), `syscalls`(opt-in, kernel 5.11+/cgroup v2/BPF·PERFMON),
  `vm-console`(opt-in, Firecracker Guest Serial)
- Node Agent Sink: `file`(HostPath), `oss`(Alibaba OSS SDK 네이티브, Versioning/WORM 검사 포함)
- Node Agent는 Pool의 미할당 Pre-Warmed Pod를 수집에서 제외
