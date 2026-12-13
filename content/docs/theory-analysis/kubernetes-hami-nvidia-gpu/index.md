---
title: Kubernetes HAMi NVIDIA GPU
draft: true
---

## 1. Kubernetes HAMi NVIDIA GPU

**HAMi**는 하나의 NVIDIA GPU를 다수의 Pod이 공유할 수 있도록 지원한다. NVIDIA Device Plugin의 Time-slicing 기법도 하나의 GPU를 다수의 Pod에 할당할 수 있지만, 모든 Pod가 GPU의 Memory와 연산 자원을 제한 없이 함께 이용하기 때문에 하나의 Pod가 Memory를 모두 차지하거나 연산을 독점할 수 있다. 반면 HAMi는 GPU를 Pod에 나누어 할당하는 **vGPU**라는 단위를 이용하며, Node의 `operatingmode` 설정에 따라서 다음의 두 가지 방식으로 GPU를 나눈다.

* **HAMi-core Mode** : 하나의 GPU를 Time-slicing으로 공유하면서 Pod마다 Memory 크기와 연산 비율을 나누어 할당한다. 각 Pod에는 할당받은 크기를 넘어서 Memory를 할당할 수 없도록 하는 **Memory 크기 제한**과, GPU의 연산 장치인 SM (Streaming Multiprocessor) 의 사용률을 할당받은 비율 이하로 유지하는 **SM 사용률 제한**이 적용된다. 이 제한은 CUDA API 호출을 가로채는 방식으로 Software Level에서 이루어지기 때문에, Memory 크기와 SM 사용률을 임의의 값으로 지정할 수 있다.
* **MIG Mode** : MIG를 지원하는 GPU를 Hardware Level에서 독립된 Memory와 SM을 갖는 MIG Instance로 분할하여 Pod에 할당한다. 요청에 따라서 MIG Instance를 동적으로 생성하는 **Dynamic MIG** 기능을 이용하며, 격리가 확실한 대신 NVIDIA가 GPU 모델별로 정의한 Memory와 SM 조합인 **MIG Profile** 단위로만 나눌 수 있다.

{{< figure caption="[Figure 1] HAMi NVIDIA GPU Architecture" src="images/hami-nvidia-architecture.png" width="900px" >}}

[Figure 1]은 HAMi의 NVIDIA GPU 지원 구성을 나타내고 있다. Node A는 HAMi-core Mode로 Pod A와 Pod B가 GPU 하나를 Memory 크기와 SM 사용률을 나누어 공유하며, Node B는 MIG Mode로 Pod C와 Pod D가 각각 별도의 MIG Instance를 할당받는다. NVIDIA MPS 기반의 공유 기법은 두 Mode 모두 제공하지 않는다. NVIDIA GPU 지원은 다음의 세 가지 요소가 담당한다.

* **HAMi Scheduler** : Pod가 요청한 [Table 1]의 NVIDIA GPU Resource와 각 Node의 `hami.io/node-nvidia-register` Annotation에 기록된 GPU 정보를 비교하여 vGPU를 배치할 Node와 GPU를 선택한다. HAMi-core Mode Node에서는 남은 Memory 크기와 SM 사용률이 충분한 GPU를 선택하며, MIG Mode Node에서는 요청한 Memory 크기를 수용하는 MIG Profile과 생성할 위치까지 선택한다.
* **HAMi Device Plugin** : `hami-device-plugin` DaemonSet을 통해서 GPU Node에서 동작하며, 하나의 Pod 안에서 vGPU를 kubelet에 등록하고 GPU의 Health 상태를 확인하며 vGPU를 할당하는 `device-plugin` Container와, GPU와 vGPU의 사용량을 Metric으로 노출하는 `vgpu-monitor` Container가 함께 동작한다. MIG Mode Node에서는 MIG Instance의 생성과 회수도 담당한다.
* **HAMi-core** : HAMi-core Mode에서 Container 내부에 주입되는 `libvgpu.so` Library이며, CUDA Driver API 호출을 가로채서 vGPU의 Memory 크기 제한과 SM 사용률 제한을 수행한다.

{{< table caption="[Table 1] HAMi가 제공하는 vGPU Resource 종류" >}}
| Resource | 용도 | HAMi-core Mode | MIG Mode |
|---|---|---|---|
| `nvidia.com/gpu` | Container에 할당할 vGPU의 개수 | O | O |
| `nvidia.com/gpumem` | 각 vGPU에 할당할 Memory의 크기 (MiB 단위) | O | O |
| `nvidia.com/gpumem-percentage` | 물리 GPU Memory 대비 각 vGPU에 할당할 Memory의 비율 (%). 예를 들어 `50`을 지정하면 16GiB GPU에서는 8GiB, 80GiB GPU에서는 40GiB가 할당되어 GPU의 Memory 크기와 관계없이 같은 비율을 요청할 수 있다. `nvidia.com/gpumem`과 함께 지정하면 `nvidia.com/gpumem`이 우선한다 | O | O |
| `nvidia.com/gpucores` | 각 vGPU가 이용할 수 있는 SM 사용률 (%). 예를 들어 `30`을 지정하면 SM 사용률이 평균 30% 이하로 제한되며, `100`을 지정하면 물리 GPU 전체를 전용으로 할당받는다. 지정하지 않으면 SM 사용률을 제한하지 않는다 | O | X |
| `nvidia.com/priority` | 같은 GPU를 공유하는 vGPU Workload 사이의 우선순위로, `0`이 높고 `1`이 낮으며 기본값은 `1`이다 | O | X |
{{< /table >}}

[Table 1]은 HAMi가 제공하는 vGPU Resource의 종류를 나타내고 있으며, 두 Mode 모두 같은 Resource로 vGPU를 요청하지만, MIG Mode에서는 Memory 크기만으로 MIG Profile을 선택하고 HAMi-core가 주입되지 않기 때문에 `nvidia.com/gpucores`와 `nvidia.com/priority`를 이용하지 않는다. `nvidia.com/gpu`는 NVIDIA Device Plugin과 같은 이름의 Resource이지만, HAMi에서는 물리 GPU가 아닌 vGPU의 개수를 의미한다. `nvidia.com/gpumem`과 `nvidia.com/gpumem-percentage`를 모두 지정하지 않으면 물리 GPU의 Memory 전체를 요청한 것으로 처리되어, 해당 GPU를 다른 Pod와 공유하지 않는 전용 할당이 된다.

HAMi Scheduler는 vGPU를 배치할 물리 GPU를 선택할 때, 해당 GPU에 이미 할당된 Memory 크기와 SM 사용률에 Pod가 `nvidia.com/gpumem` 또는 `nvidia.com/gpumem-percentage`와 `nvidia.com/gpucores`로 요청한 값을 더해도 GPU의 전체 Memory 크기와 100%를 넘지 않는 GPU만 선택한다. 예를 들어 16GiB GPU에 이미 12GiB의 Memory가 할당되어 있으면, 8GiB의 Memory를 요청한 vGPU는 해당 GPU에 배치되지 않는다.

```yaml {caption="[File 1] vGPU를 요청하는 Pod 예제", linenos=table}
apiVersion: v1
kind: Pod
metadata:
  name: vgpu-pod
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 2        # number of vGPUs to allocate
        nvidia.com/gpumem: 3000  # memory size per vGPU (MiB)
        nvidia.com/gpucores: 30  # SM utilization per vGPU (%)
```

[File 1]은 3000MiB의 Memory와 30%의 SM 사용률을 갖는 vGPU 두 개를 요청하는 Pod의 예제를 나타내고 있다. `nvidia.com/gpu`를 2 이상으로 지정하면 하나의 Container가 다수의 vGPU를 할당받으며, `nvidia.com/gpumem`과 `nvidia.com/gpucores`는 Container 전체가 아니라 vGPU 하나에 적용되는 제한이기 때문에 각 vGPU가 3000MiB의 Memory와 30%의 SM 사용률을 갖는다.

### 1.1. vGPU 설정

{{< table caption="[Table 2] 주요 vGPU 설정" >}}
| 설정 | ConfigMap | 용도 (기본값) |
|---|---|---|
| `deviceSplitCount` | `hami-scheduler-device`, `hami-device-plugin` | 하나의 물리 GPU에 할당할 수 있는 vGPU의 최대 개수 (`10`) |
| `deviceMemoryScaling` | `hami-scheduler-device`, `hami-device-plugin` | 물리 Memory 크기 대비 할당 가능한 Memory의 비율 (`1`) |
| `deviceCoreScaling` | `hami-scheduler-device`, `hami-device-plugin` | 물리 SM 대비 할당 가능한 SM 사용률의 비율 (`1`) |
| `operatingmode` | `hami-device-plugin` | Node의 vGPU 동작 모드. `hami-core`, `mig`, `remote` 중 하나 (`hami-core`) |
{{< /table >}}

[Table 2]는 NVIDIA GPU의 주요 vGPU 설정을 나타내고 있다. Cluster 공통 설정은 `hami-scheduler-device` ConfigMap의 `nvidia` Section에 정의하며, Node 단위의 재정의는 `hami-device-plugin` ConfigMap의 `nodeconfig` 목록에 Node 이름이나 Node Label과 함께 정의한다. 두 ConfigMap에 모두 존재하는 설정은 선택된 Node에서 `nodeconfig`의 값이 우선 적용되어, `nvidia` Section의 `deviceSplitCount`가 10이어도 `nodeconfig`에서 2로 지정한 Node에서는 2가 적용된다. 같은 설정이라도 `nvidia` Section에서는 `deviceSplitCount`처럼 camelCase로, `nodeconfig`에서는 `devicesplitcount`처럼 소문자로 표기된다.

HAMi Device Plugin은 물리 GPU마다 `deviceSplitCount`개의 Device ID를 생성해 kubelet에 등록하기 때문에, NVIDIA GPU에서는 물리 GPU 개수 × `deviceSplitCount`개의 `nvidia.com/gpu`가 Node의 Allocatable에 등록된다. 물리 GPU에 배치된 vGPU 개수가 `deviceSplitCount`에 도달하면 Memory와 SM 사용률에 여유가 남아 있어도 해당 GPU에는 새로운 vGPU가 배치되지 않는다.

`operatingmode`는 Node가 HAMi-core Mode와 MIG Mode 중 어느 방식으로 GPU를 나눌지 결정하며, `remote`는 네트워크를 통해서 다른 Server의 GPU를 이용하는 Mode로 이 글에서는 다루지 않는다. `operatingmode`는 `nodeconfig`에서 Node 이름이나 `nodelabelselector`로 Node 단위로 지정하기 때문에 하나의 Cluster에서 Node마다 다른 Mode를 혼용할 수 있지만, 하나의 Node 안에서 GPU마다 다른 Mode를 지정할 수는 없다. 설정과 Node Label은 HAMi Device Plugin이 시작할 때 읽기 때문에, 변경 후에는 해당 Node의 HAMi Device Plugin을 재시작해야 한다.

`deviceMemoryScaling`을 1보다 크게 설정하면 물리 Memory보다 많은 Memory를 할당하는 초과 할당이 가능한데, vGPU별 Memory 제한은 유지되지만 모든 vGPU가 제한값까지 Memory를 이용하면 물리 GPU의 OOM이 발생할 수 있는 실험적인 기능이다. `deviceCoreScaling`도 1보다 크게 설정하면 물리 SM보다 많은 SM 사용률을 할당할 수 있다. 두 Scaling 설정은 MIG Mode에는 적용되지 않으며, MIG Mode에서는 `deviceSplitCount` 대신 GPU가 수용할 수 있는 MIG Instance의 개수가 공유할 수 있는 Container 수를 제한한다.

{{< table caption="[Table 3] Pod 요청을 보정하는 vGPU 설정" >}}
| 설정 | 적용 위치 | 동작 (기본값) |
|---|---|---|
| `defaultGPUNum` | Mutating Webhook | Container가 GPU Memory나 SM 사용률만 요청하고 GPU 개수를 요청하지 않으면 `nvidia.com/gpu`를 이 값으로 채운다 (`1`) |
| `defaultMemory` | HAMi Scheduler | Container가 GPU Memory를 요청하지 않았을 때 적용할 Memory 크기 (MiB). `0`이면 GPU Memory 전체를 요청한 것으로 처리한다 (`0`) |
| `defaultCores` | HAMi Scheduler | Container가 SM 사용률을 요청하지 않았을 때 적용할 SM 사용률 (`0`) |
| `overwriteEnv` | Mutating Webhook | `true`이면 GPU를 요청하지 않은 Container에 `NVIDIA_VISIBLE_DEVICES=none` 환경 변수를 넣어 GPU가 보이지 않도록 한다 (`false`) |
| `runtimeClassName` | Mutating Webhook | GPU를 요청하는 Pod에 RuntimeClass가 지정되지 않았으면 Pod의 `spec.runtimeClassName`에 이 값을 넣는다 (`""`) |
{{< /table >}}

[Table 3]은 Pod의 요청을 보정하는 vGPU 설정을 나타내고 있다. [Table 3]의 설정은 HAMi Device Plugin의 `Allocate()` 응답과는 관계없이, Pod 생성 시 Mutating Webhook이 Pod spec을 변경하거나 Scheduling 시 HAMi Scheduler가 요청량을 계산할 때 적용된다. `runtimeClassName`이 비어 있으면 Kubernetes의 Default RuntimeClass가 이용된다.

```yaml {caption="[File 2] vGPU 설정이 반영된 Node Annotation과 Allocatable", linenos=table}
apiVersion: v1
kind: Node
metadata:
  name: ip-10-210-73-17.ap-northeast-2.compute.internal
  annotations:
    hami.io/node-nvidia-register: '[{"id":"GPU-52223a4f-...","index":1,"count":10,"devmem":23034,"devcore":100,"type":"NVIDIA L4","mode":"hami-core","health":true},{"id":"GPU-d56f5ef1-...","index":2,"count":10,"devmem":23034,"devcore":100,"type":"NVIDIA L4","mode":"hami-core","health":true},{"id":"GPU-38aef058-...","index":3,"count":10,"devmem":23034,"devcore":100,"type":"NVIDIA L4","mode":"hami-core","health":true},{"id":"GPU-255b015d-...","count":10,"devmem":23034,"devcore":100,"type":"NVIDIA L4","mode":"hami-core","health":true}]'
status:
  allocatable:
    nvidia.com/gpu: "40"  # 4 GPUs x deviceSplitCount 10
```

{{< table caption="[Table 4] NVIDIA GPU의 Node Register Annotation 값" >}}
| 항목 | NVIDIA GPU에서 기록되는 값 |
|---|---|
| `id` | NVML로 조회한 GPU UUID |
| `index` | Node 안에서의 GPU 번호 |
| `count` | `deviceSplitCount` 값 |
| `devmem` | 물리 Memory 크기 (MiB) × `deviceMemoryScaling` |
| `devcore` | `100` × `deviceCoreScaling` (SM 사용률 %, MIG Mode는 `100`) |
| `type` | NVML로 조회한 GPU 모델 이름 (`NVIDIA` 접두사로 정규화) |
| `numa` | sysfs로 조회한 GPU의 NUMA Node |
| `mode` | `operatingmode` 값 (`hami-core`, `mig`, `remote`) |
| `health` | GPU Health Check 결과 |
{{< /table >}}

[File 2]는 HAMi Device Plugin이 GPU Node에 주기적으로 기록하는 `hami.io/node-nvidia-register` Annotation을 나타내고 있으며, 각 GPU 항목에는 [Table 4]와 같이 [Table 2]의 설정이 반영된 값이 기록된다. 마지막 GPU처럼 `index`와 `numa`가 `0`인 경우에는 JSON에서 생략된다. `devmem`은 Driver가 보고하는 물리 Memory 크기이기 때문에, 24GB L4에서 표기 용량보다 조금 작은 `23034` MiB가 기록된다.

Node의 Allocatable에는 vGPU 개수인 `nvidia.com/gpu`만 물리 GPU 4장 × `deviceSplitCount`인 `40`으로 등록된다. `nvidia.com/gpumem`과 `nvidia.com/gpucores`는 Allocatable에 등록되지 않으며, HAMi Scheduler가 `hami.io/node-nvidia-register` Annotation의 `devmem`과 `devcore` 값을 기반으로 가용량을 관리한다.

### 1.2. Library 전달

{{< figure caption="[Figure 2] HAMi NVIDIA GPU Library 전달" src="images/hami-nvidia-library-delivery.png" width="900px" >}}

vGPU를 할당받은 Container에서 CUDA App이 동작하려면 세 종류의 Library가 필요하며, [Figure 2]와 같이 종류마다 Container에 전달되는 방식이 다르다.

* **CUDA SDK** (`libcudart.so` 등) : Container Image에 미리 포함되어 있어야 하며, 별도로 전달되지 않는다.
* **NVIDIA Driver Library** (`libcuda.so`, `libnvidia-ml.so` 등) : **NVIDIA Container Toolkit**이 Host의 Library를 Container에 Mount한다. NVIDIA Device Plugin을 이용할 때와 동일한 방식이며, HAMi-core Mode와 MIG Mode 모두 같은 방식으로 전달받는다.
* **HAMi-core** (`libvgpu.so` 등) : HAMi Device Plugin이 Mount할 경로를 지정하면 Container Runtime이 Mount한다. HAMi에만 존재하는 방식이며, Library 기반 가상화를 수행하는 HAMi-core Mode에서만 전달된다.

NVIDIA Driver Library와 HAMi-core는 모두 최종적으로는 Bind Mount로 Container에 전달되며, Mount 항목을 Container 설정에 넣는 주체와 경로가 다르다. NVIDIA Driver Library는 HAMi Device Plugin이 직접 Mount를 지정하지 않고, 기본 설정인 `deviceListStrategy: envvar`에서는 `Allocate()` 응답의 `NVIDIA_VISIBLE_DEVICES` 환경 변수에 할당할 GPU만 담아 전달한다. Container가 생성될 때 NVIDIA Container Toolkit의 Runtime이 이 환경 변수를 읽어서 필요한 Library와 Device 목록을 CDI 명세로 즉석에서 생성하고 (`jit-cdi` Mode), 이를 Container 설정에 반영하여 Mount가 이루어진다.

HAMi-core는 NVIDIA Container Toolkit이 알지 못하는 파일이기 때문에 HAMi Device Plugin이 별도로 처리한다. Mount의 원본은 Host에 존재해야 하므로, HAMi Device Plugin은 시작할 때 `postStart` Hook의 `vgpu-init.sh`로 Image 안의 `libvgpu.so`를 Host의 `/usr/local/vgpu` (Helm `global.gpuHookPath` 기본값 기준) 로 복사하고 `ld.so.preload`를 생성한다. 이후 Pod가 생성되면 HAMi Device Plugin은 `Allocate()` 응답에 다음의 Mount 대상을 지정한다.

* `/usr/local/vgpu/libvgpu.so` : HAMi Device Plugin이 시작할 때 Host에 복사해 둔 HAMi-core Library가 Container의 같은 경로로 전달되는 경로이다. 격리를 수행하는 Library를 Container 안의 Code가 수정하지 못하도록 읽기 전용으로 Mount된다.
* `/etc/ld.so.preload` : Dynamic Linker가 먼저 Load할 Library 목록을 담는 파일의 경로이다. Host의 `/usr/local/vgpu/ld.so.preload`가 이 경로에 읽기 전용으로 Mount되며, 파일 안에는 `/usr/local/vgpu/libvgpu.so` 한 줄이 담겨 있어 위의 Mount로 Container의 같은 경로에 존재하는 HAMi-core를 가리킨다.
* `/usr/local/vgpu` : HAMi-core의 공유 Cache 파일이 위치하는 경로이다. 공유 Cache는 Container 안의 모든 CUDA Process가 Memory 사용량과 SM 사용률 집계를 공유하기 위한 파일이며, `vgpu-monitor`도 이 파일을 Host에서 읽어 사용량을 Metric으로 노출한다. Host의 `/usr/local/vgpu/containers/<Pod UID>_<Container 이름>` Directory가 Container마다 생성되어 Mount된다.
* `/tmp/vgpulock` : HAMi-core가 이용하는 Lock 파일이 위치하는 경로이다. Host의 같은 경로가 Node의 모든 vGPU Container에 Mount되기 때문에 서로 다른 Container의 HAMi-core가 같은 Lock을 바라보며, 자신의 Process를 NVML에서 식별하기 위한 Host PID 조회처럼 Node 수준의 직렬화가 필요한 작업의 상호 배제에 이용된다.

HAMi-core는 `LD_PRELOAD` 환경 변수가 아니라 `/etc/ld.so.preload` 파일로 주입된다. `LD_PRELOAD` 환경 변수는 물려받은 Process에만 적용되기 때문에 App이 자식 Process를 생성하면서 환경 변수를 정리하면 격리가 끊기지만, `/etc/ld.so.preload` 파일은 Dynamic Linker가 모든 Process의 시작 시점에 항상 읽기 때문에 Container 안의 모든 Process에 환경 변수와 무관하게 적용된다.

### 1.3. GPU Scheduling

HAMi Scheduler는 Pod가 요청한 Memory 크기와 SM 사용률을 수용할 수 있는 GPU 중에서 vGPU를 배치할 물리 GPU를 선택한다. HAMi는 이 선택에 개입할 수 있는 Annotation을 제공하며, A100 같은 특정 Type의 GPU만 할당받거나 vGPU를 한 GPU에 모을지 여러 GPU에 분산할지를 지정할 수 있다.

```yaml {caption="[File 3] GPU Type과 Scheduling 정책을 지정하는 Pod 예제", linenos=table}
apiVersion: v1
kind: Pod
metadata:
  name: vgpu-pod
  annotations:
    nvidia.com/use-gputype: "A100"           # allow allocation only on A100 GPUs
    hami.io/gpu-scheduler-policy: "binpack"  # pack vGPUs onto GPUs already in use
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 2
        nvidia.com/gpumem: 3000
```

[File 3]은 두 Annotation을 함께 지정하여 A100 Type의 GPU에서 `binpack` 정책으로 vGPU 두 개를 할당받는 Pod의 예제를 나타내고 있다. GPU Scheduling에 이용되는 Annotation의 역할은 다음과 같다.

* `nvidia.com/use-gputype` : Pod에 지정하며, 할당을 허용할 GPU Type 목록이다. 예를 들어 `A100,V100`을 지정하면 두 Type의 GPU에만 vGPU가 배치된다.
* `nvidia.com/nouse-gputype` : Pod에 지정하며, 할당에서 제외할 GPU Type 목록이다.
* `nvidia.com/use-gpuuuid`, `nvidia.com/nouse-gpuuuid` : Pod에 지정하며, 할당을 허용하거나 제외할 GPU의 UUID 목록이다.
* `hami.io/gpu-scheduler-policy` : Pod에 지정하며, vGPU를 배치할 GPU를 고르는 Device Scheduling 정책이다. 다음의 정책을 지원한다.
  * `binpack` : 이용 중인 GPU에 vGPU를 모아서 배치한다.
  * `spread` : vGPU를 서로 다른 GPU에 분산해서 배치하며, 기본값이다.
  * `mutex` : 이용 중인 GPU를 후보에서 제외하여, 아무도 이용하지 않는 GPU만 할당받는다.
  * `topology-aware` : NVLink로 연결된 GPU 집합을 우선적으로 선택한다.
* `hami.io/node-nvidia-score` : HAMi Device Plugin이 Node에 기록하며, NVML로 측정한 GPU 쌍 사이의 연결 방식 (NVLink, PCIe) 점수이다. Topology 기반 GPU 선택의 입력으로 이용된다.

`hami.io/gpu-scheduler-policy`에는 v2.10.0부터 쉼표로 구분한 다수의 정책을 지정할 수 있으며, 나열된 정책은 모두 함께 적용된다. `binpack`과 `spread`는 후보 GPU 중 어떤 GPU를 먼저 고를지 정하는 정렬 정책이라 서로 조합할 이유가 없고, `mutex`와 `topology-aware`는 후보를 거르거나 우선할 집합을 정하는 조건이기 때문에, `spread,topology-aware`처럼 정렬 정책과 조건을 함께 지정하는 것이 쉼표 조합의 용도이다. 이 중 `topology-aware`는 다수의 GPU를 요청하는 Workload의 GPU 간 통신 성능을 위해서 v2.7.0부터 제공되며, HAMi Device Plugin에 `ENABLE_TOPOLOGY_SCORE` 환경 변수를 활성화하여 `hami.io/node-nvidia-score`의 점수가 기록되는 상태여야 동작한다.

### 1.4. HAMi-core Mode

HAMi-core Mode는 `operatingmode`가 `hami-core`인 Node에서 동작하는 기본 Mode로, 하나의 GPU를 Time-slicing으로 공유하는 Container들에게 HAMi Device Plugin이 HAMi-core를 주입하여 vGPU의 Memory 크기 제한과 SM 사용률 제한을 수행한다.

#### 1.4.1. HAMi-core 주입

```yaml {caption="[File 4] hami-core-pod.yaml", linenos=table}
apiVersion: v1
kind: Pod
metadata:
  name: hami-core-pod
spec:
  containers:
  - name: cuda
    image: vllm/vllm-openai:latest
    command: ["sleep", "infinity"]
    env:
    - name: GPU_CORE_UTILIZATION_POLICY
      value: force               # always enforce the SM utilization limit
    resources:
      limits:
        nvidia.com/gpu: 2        # two vGPUs, one per physical GPU
        nvidia.com/gpumem: 2000  # memory limit per vGPU (MiB)
        nvidia.com/gpucores: 30  # SM utilization limit per vGPU (%)
```

```shell {caption="[Shell 1] Test Pod 생성과 vGPU 할당 확인"}
# Create the test pod requesting two vGPUs
$ kubectl apply -f hami-core-pod.yaml
pod/hami-core-pod created

# Allocation annotations recorded by the HAMi scheduler
$ kubectl get pod hami-core-pod -o yaml | grep 'hami.io/'
    hami.io/bind-phase: success
    hami.io/bind-time: "1797049186"
    hami.io/vgpu-devices-allocated: GPU-d56f5ef1-4d89-6e21-4c96-530c2395eb1b,NVIDIA,2000,30:GPU-52223a4f-dd08-9883-d754-313745143acd,NVIDIA,2000,30:;
    hami.io/vgpu-devices-to-allocate: ;;
    hami.io/vgpu-node: ip-10-210-73-17.ap-northeast-2.compute.internal
    hami.io/vgpu-time: "1797049186"

# Limit environment variables injected by the HAMi device plugin
$ kubectl exec hami-core-pod -- env | grep -E 'CUDA_DEVICE|GPU_CORE|NVIDIA_VISIBLE' | sort
CUDA_DEVICE_MEMORY_LIMIT_0=2000m
CUDA_DEVICE_MEMORY_LIMIT_1=2000m
CUDA_DEVICE_MEMORY_SHARED_CACHE=/usr/local/vgpu/usage.cache
CUDA_DEVICE_SM_LIMIT=30
GPU_CORE_UTILIZATION_POLICY=force
NVIDIA_VISIBLE_DEVICES=GPU-d56f5ef1-4d89-6e21-4c96-530c2395eb1b,GPU-52223a4f-dd08-9883-d754-313745143acd

# HAMi-core registered in the dynamic linker preload file
$ kubectl exec hami-core-pod -- cat /etc/ld.so.preload
/usr/local/vgpu/libvgpu.so

# GPUs visible inside the container (physical GPU UUIDs)
$ kubectl exec hami-core-pod -- nvidia-smi -L
GPU 0: NVIDIA L4 (UUID: GPU-52223a4f-dd08-9883-d754-313745143acd)
GPU 1: NVIDIA L4 (UUID: GPU-d56f5ef1-4d89-6e21-4c96-530c2395eb1b)
```

[File 4]는 2000MiB의 Memory와 30%의 SM 사용률로 제한된 vGPU 두 개를 요청하는 Test Pod이며, L4 GPU 4장이 장착된 Node에서 동작한다. `GPU_CORE_UTILIZATION_POLICY=force`는 같은 GPU를 이용하는 다른 Container가 없어도 SM 사용률 제한을 강제하며, 이미지는 CUDA PyTorch가 포함된 vLLM 공식 이미지를 재활용한다.

[Shell 1]은 Pod 생성 후 HAMi Scheduler가 기록한 Annotation과 HAMi Device Plugin이 주입한 환경 변수를 나타내고 있다. NVIDIA GPU는 Annotation 이름의 Accelerator 부분에 초기 구현의 이름인 `vgpu`를 이용하며, 기록된 Annotation의 의미는 다음과 같다.

* `hami.io/vgpu-devices-allocated` : HAMi Scheduler가 선택한 할당 내역이다. 요청한 vGPU 두 개가 `:` 구분자를 사이에 두고 `UUID,Type,Memory,Core` 형식으로 기록되어 있다.
* `hami.io/vgpu-devices-to-allocate` : 할당을 기다리는 vGPU 목록이다. 할당이 완료되었기 때문에 Container 구분자만 남아 있다.
* `hami.io/bind-phase`, `hami.io/bind-time` : Bind 단계의 상태와 시각이다. 할당이 완료되어 `success`이다.
* `hami.io/vgpu-node`, `hami.io/vgpu-time` : vGPU가 배치된 Node와 Node가 선택된 시각이다.

HAMi Device Plugin은 `Allocate()` 시점에 이 Annotation을 읽어서 할당할 GPU와 제한 값을 파악하고 다음의 환경 변수로 주입하며, `/etc/ld.so.preload`에는 `libvgpu.so`를 등록한다.

* `CUDA_DEVICE_MEMORY_LIMIT_<N>` : vGPU마다 하나씩 주입되는 Memory 크기 제한이다.
* `CUDA_DEVICE_SM_LIMIT` : 모든 vGPU에 공통으로 적용되는 SM 사용률 제한이다.
* `CUDA_DEVICE_MEMORY_SHARED_CACHE` : HAMi-core의 공유 Cache 파일 경로이다.
* `NVIDIA_VISIBLE_DEVICES` : Container에 보일 GPU 목록이며, 물리 GPU의 UUID가 그대로 담긴다.
* `GPU_CORE_UTILIZATION_POLICY` : 주입된 값이 아니라 [File 4]에서 직접 설정한 SM 사용률 제한 정책이다.

[Figure 2]의 방식으로 HAMi-core가 주입되어도 vGPU는 Container에 별도의 가상 장치로 보이지 않는다. 부풀려진 vGPU의 Device ID (`<UUID>-<n>`) 는 kubelet의 할당 관리에만 이용되고, [Shell 1]의 `NVIDIA_VISIBLE_DEVICES`와 `nvidia-smi -L`에는 물리 GPU의 UUID가 그대로 나타나기 때문에, Container가 인식하는 CUDA Device의 단위는 vGPU가 아니라 물리 GPU이며 HAMi-core는 이 Device의 사용량만 제한한다.

HAMi-core Mode에서는 같은 물리 GPU의 vGPU 두 개를 하나의 Container에 할당해도 같은 UUID의 Device 하나로 보일 뿐 구분할 수 없기 때문에, 하나의 Container는 하나의 물리 GPU에서 vGPU를 최대 하나만 할당받는다. [Shell 1]의 Annotation에 서로 다른 물리 GPU UUID 두 개가 기록된 것처럼 다수의 vGPU는 항상 서로 다른 물리 GPU에 하나씩 배치되며, `hami.io/gpu-scheduler-policy`에 지정하는 `binpack`이나 `spread` 같은 Scheduling 정책은 이 배치를 바꾸지 않고 어느 물리 GPU들을 선택할지만 결정한다.

다만 GPU를 통째로 할당받는 Container에는 HAMi-core가 주입되지 않는다. Container가 할당받은 모든 GPU의 Memory 전체를 요청하고 SM 사용률을 요청하지 않거나 `100`으로 요청하면, HAMi Device Plugin은 `/etc/ld.so.preload`를 Mount하는 대신 `CUDA_DISABLE_CONTROL=true` 환경 변수를 주입하여 HAMi-core의 제한을 끈다.

#### 1.4.2. Memory, SM 사용률 제한

{{< figure caption="[Figure 3] HAMi-core Isolation" src="images/hami-core-isolation.png" width="900px" >}}

vGPU의 Memory 크기 제한과 SM 사용률 제한은 Container 내부의 HAMi-core (`libvgpu.so`)가 수행한다. [Figure 3]은 HAMi-core의 제한 동작을 나타내고 있다. `libvgpu.so`는 CUDA Driver API와 같은 이름의 함수들을 정의한 Library이며, Dynamic Linker는 같은 이름의 함수가 여러 Library에 존재하면 먼저 Load된 Library의 함수에 호출을 연결하기 때문에, CUDA Library보다 먼저 Load되는 `libvgpu.so`의 함수가 App의 CUDA Driver API 호출을 대신 받는다. `libvgpu.so`는 전달받은 호출이 제한 조건을 만족하는지 검사한 후 실제 CUDA Library의 함수로 전달하기 때문에, App과 CUDA Library를 수정하지 않고 모든 호출에 개입할 수 있다. 가로채는 함수는 CUDA Driver API와 NVML API에 걸쳐 많지만, 제한이 실제로 개입하는 지점은 다음의 세 부류다.

* **Memory 할당, 해제** : `cuMemAlloc()`, `cuMemAllocAsync()`, `cuArrayCreate()` 같은 CUDA의 Memory 할당 함수와, 이에 대응하는 `cuMemFree()`, `cuMemFreeAsync()`, `cuArrayDestroy()` 같은 Memory 해제 함수이다. Container의 사용량을 가산, 감산하며 한도를 넘는 할당을 거부한다.
* **Memory 조회** : CUDA 함수인 `cuMemGetInfo()`와 NVML 함수인 `nvmlDeviceGetMemoryInfo()`이다. 물리 GPU 대신 vGPU의 Memory 크기를 반환하여, CUDA App뿐만 아니라 NVML을 이용하는 `nvidia-smi`도 vGPU 크기를 전체 Memory로 인식하게 만든다.
* **Kernel 실행** : `cuLaunchKernel()` 같은 CUDA의 Kernel 실행 함수이다. Token이 부족하면 실행을 지연시켜 SM 사용률을 제한한다.

Memory 크기 제한은 Memory 할당 API를 가로채서 수행된다. `libvgpu.so`는 `cuMemAlloc()` 같은 Memory 할당 함수가 호출될 때마다 Container의 GPU Memory 사용량을 추적하며, 사용량이 `CUDA_DEVICE_MEMORY_LIMIT` 환경 변수에 설정된 제한을 초과하면 CUDA의 OOM (Out of Memory) Error를 반환한다.

```shell {caption="[Shell 2] vGPU Memory 제한 확인"}
# Total memory seen inside the container (replaced with the vGPU size)
$ kubectl exec hami-core-pod -- nvidia-smi --query-gpu=memory.total --format=csv
memory.total [MiB]
2000 MiB
2000 MiB

# Allocate 1200MB within the 2000MiB limit
$ kubectl exec hami-core-pod -- python3 -c '
import torch
x = torch.empty(1_200_000_000, dtype=torch.uint8, device="cuda")
print(f"alloc OK, used {torch.cuda.memory_allocated()/2**20:.0f} MiB")'
alloc OK, used 1144 MiB

# Allocate 2500MB beyond the limit
$ kubectl exec hami-core-pod -- python3 -c '
import torch
try:
    x = torch.empty(2_500_000_000, dtype=torch.uint8, device="cuda")
except RuntimeError as e:
    print("OOM:", str(e).split(".")[0])'
[HAMI-core ERROR (pid:207 thread=140344642049856 allocator.c:40)]: Device 0 OOM 2696937472 / 2097152000
[W1212 04:53:15.612983280 CUDACachingAllocator.cpp:3934] memory allocation failed with OOM on device 0 while trying to allocate 2501902336 bytes (free: 1902116864, total: 2097152000).
[HAMI-core ERROR (pid:207 thread=140344642049856 allocator.c:40)]: Device 0 OOM 2696937472 / 2097152000
[W1212 04:53:15.613060573 CUDACachingAllocator.cpp:3934] memory allocation failed with OOM on device 0 while trying to allocate 2501902336 bytes (free: 1902116864, total: 2097152000).
OOM: CUDA out of memory
```

[Shell 2]는 Memory 제한이 적용되는 모습을 나타내고 있다. `nvidia-smi`는 Pod 안에서 두 vGPU의 전체 Memory를 각각 `2000 MiB`로 보고하여 HAMi-core가 `cuMemGetInfo()` 결과를 vGPU 크기로 치환한 것을 확인할 수 있다. 1200MB 할당은 제한 안이라 성공하지만, 2500MB 할당은 HAMi-core의 `Device 0 OOM 2696937472 / 2097152000` Log와 함께 거부되어 PyTorch는 `CUDA out of memory`를 반환한다. 로그의 `2097152000` Byte는 `2000 MiB`를 Byte로 환산한 값이며, 제한은 vGPU 단위이기 때문에 Device 0의 OOM과 무관하게 Device 1의 2000MiB는 그대로 이용할 수 있다.

SM 사용률 제한은 Kernel 실행 API를 가로채서 수행된다. `libvgpu.so`는 GPU의 사용률을 주기적으로 측정하면서 Token 기반으로 Kernel 실행 가능 여부를 관리하며, `cuLaunchKernel()` 같은 Kernel 실행 함수가 호출될 때 Token이 부족하면 Kernel 실행을 지연시켜 vGPU의 SM 사용률을 `CUDA_DEVICE_SM_LIMIT` 환경 변수에 설정된 제한 이하로 유지한다. 제한 동작은 `GPU_CORE_UTILIZATION_POLICY` 환경 변수로 다음과 같이 변경할 수 있다.

* `default` : 기본값이며, 같은 GPU를 이용하는 다른 Container가 없으면 제한을 해제한다.
* `force` : 같은 GPU를 이용하는 다른 Container의 유무와 무관하게 항상 제한을 강제한다.
* `disable` : SM 사용률 제한을 수행하지 않는다.

```shell {caption="[Shell 3] SM 사용률 제한 확인"}
# Run a continuous matmul load on vGPU 0
$ kubectl exec hami-core-pod -- python3 -c '
import torch, time
a = torch.randn(2048, 2048, device="cuda"); b = torch.randn(2048, 2048, device="cuda")
end = time.time() + 120
while time.time() < end:
    c = a @ b; torch.cuda.synchronize()' &

# Port-forward to the vgpu-monitor metrics port
$ kubectl -n addon-hami port-forward pod/hami-device-plugin-rbsr7 19394:9394 &

# Sample the per-vGPU utilization metric three times
$ for i in 1 2 3; do
    curl -s http://127.0.0.1:19394/metrics | grep -v "^#" | grep -i "utilization.*hami-core-pod" | head -4
    echo "---"; sleep 5
  done
hami_container_device_utilization_ratio{container="cuda",device_uuid="GPU-52223a4f-dd08-9883-d754-313745143acd",namespace="default",pod="hami-core-pod",vdevice_index="0",zone="vGPU"} 27
hami_container_device_utilization_ratio{container="cuda",device_uuid="GPU-d56f5ef1-4d89-6e21-4c96-530c2395eb1b",namespace="default",pod="hami-core-pod",vdevice_index="1",zone="vGPU"} 0
---
hami_container_device_utilization_ratio{container="cuda",device_uuid="GPU-52223a4f-dd08-9883-d754-313745143acd",namespace="default",pod="hami-core-pod",vdevice_index="0",zone="vGPU"} 31
hami_container_device_utilization_ratio{container="cuda",device_uuid="GPU-d56f5ef1-4d89-6e21-4c96-530c2395eb1b",namespace="default",pod="hami-core-pod",vdevice_index="1",zone="vGPU"} 0
---
hami_container_device_utilization_ratio{container="cuda",device_uuid="GPU-52223a4f-dd08-9883-d754-313745143acd",namespace="default",pod="hami-core-pod",vdevice_index="0",zone="vGPU"} 28
hami_container_device_utilization_ratio{container="cuda",device_uuid="GPU-d56f5ef1-4d89-6e21-4c96-530c2395eb1b",namespace="default",pod="hami-core-pod",vdevice_index="1",zone="vGPU"} 0
---
```

[Shell 3]은 Pod 안에서 matmul을 지속적으로 수행하는 동안, Node의 `vgpu-monitor`가 노출하는 Metric을 Port-forward로 직접 조회한 결과이다. `hami_container_device_utilization_ratio` Metric은 vGPU (`vdevice_index`) 단위로 노출되며, 부하를 받은 vGPU 0은 27~31로 요청한 30% 제한에 수렴하고 부하가 없는 vGPU 1은 0을 유지한다. HAMi-core가 Kernel 실행을 지연시켜 사용률을 조절하기 때문에, 순간 샘플은 제한값 위아래로 변동하지만 평균은 제한값에 맞춰진다.

vGPU를 할당받은 App Container의 사용량 정보는 HAMi-core가 **Shared Memory Region**에 기록한다. Memory 제한은 Process가 아니라 Container 단위로 적용되기 때문에 Container 안의 모든 CUDA Process가 하나의 사용량 집계를 공유해야 하는데, HAMi-core는 [Shell 1]의 `CUDA_DEVICE_MEMORY_SHARED_CACHE` 환경 변수가 가리키는 Cache 파일을 mmap하는 방식으로 Process 사이의 Shared Memory를 구성한다. 파일 안에는 Memory, SM 제한값과 Process Slot 배열이 저장되며, 최초 실행된 Process가 제한값을 초기화한 후 각 Process는 자신의 Slot에 Device별 Memory 사용량과 SM 사용률을 기록한다.

Cache 파일은 HAMi Device Plugin이 hostPath Volume으로 App Container에 Mount한 경로에 생성되기 때문에 Container 밖에서도 같은 파일을 읽을 수 있으며, `vgpu-monitor`는 Node에 존재하는 vGPU Container들의 Cache 파일을 주기적으로 읽어서 Container별 Memory 사용량과 SM 사용률을 Metric으로 노출한다. 한편 여러 Process의 Kernel을 동시에 실행하는 **NVIDIA MPS** (Multi-Process Service) 기반의 공유는 HAMi Device Plugin에 구현되어 있지 않다.

#### 1.4.3. 우선순위

HAMi-core Mode에서는 같은 GPU를 공유하는 Container 사이에 **우선순위**를 지정하여, 높은 우선순위의 Container가 GPU를 이용하는 동안 낮은 우선순위의 Container의 Kernel 실행을 멈출 수 있다. 우선순위는 Container의 `resources.limits`에 `nvidia.com/priority: 0`과 같이 Resource로 지정하며, 값이 작을수록 우선순위가 높다. Mutating Webhook은 이 값을 Container의 `CUDA_TASK_PRIORITY` 환경 변수로 변환하고, HAMi-core는 시작할 때 이 값을 Shared Memory Region에 기록한다. 우선순위를 지정하지 않은 Container는 `1`로 기록된다. 우선순위는 다음의 과정으로 적용된다.

1. HAMi-core는 Kernel 실행 함수가 호출될 때마다 Shared Memory Region에 최근 Kernel을 실행하였다는 표시를 남긴다.
2. `vgpu-monitor`는 5초 주기로 Node의 모든 vGPU Container의 Shared Memory Region을 읽어서, GPU별, 우선순위별로 최근 Kernel을 실행한 Container의 수를 집계한다.
3. `vgpu-monitor`는 같은 GPU에서 더 높은 우선순위의 Container가 Kernel을 실행 중이면, 낮은 우선순위의 Container의 Shared Memory Region에 Blocking 상태를 기록한다.
4. Blocking 상태가 기록된 Container의 HAMi-core는 Kernel 실행 함수가 호출되면 Blocking 상태가 해제될 때까지 1초 간격으로 대기하며, 높은 우선순위의 Container가 더 이상 Kernel을 실행하지 않으면 `vgpu-monitor`가 Blocking 상태를 해제한다.

`vgpu-monitor`는 같은 주기에 각 Container의 SM 사용률 제한 적용 여부도 결정한다. 같은 GPU에서 더 높은 우선순위의 Container나 같은 우선순위의 다른 Container가 Kernel을 실행 중이면 SM 사용률 제한을 적용하고, 그렇지 않으면 제한을 해제하여 GPU를 혼자 이용하는 Container가 제한을 초과하여 이용할 수 있도록 한다. 이것이 `GPU_CORE_UTILIZATION_POLICY`가 `default`일 때의 동작이다.

우선순위는 SM 사용률 제한이 `1`부터 `99` 사이인 Container에만 동작한다. HAMi-core는 `nvidia.com/gpucores`를 지정하지 않았거나 `100`으로 지정한 Container에서는 Kernel 실행 시 우선순위 처리를 건너뛰기 때문에, 이러한 Container는 다른 Container의 Kernel 실행을 멈추지 않으며 자신도 멈춰지지 않는다.

```yaml {caption="[File 5] hami-core-priority-high-pod.yaml, hami-core-priority-low-pod.yaml", linenos=table}
# hami-core-priority-high-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: hami-core-priority-high-pod
  annotations:
    hami.io/gpu-scheduler-policy: "binpack"  # gather the two pods onto the same GPU
spec:
  containers:
  - name: cuda
    image: vllm/vllm-openai:latest
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 1
        nvidia.com/gpumem: 2000
        nvidia.com/gpucores: 50
        nvidia.com/priority: 0   # high priority
  restartPolicy: Never
---
# hami-core-priority-low-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: hami-core-priority-low-pod
  annotations:
    hami.io/gpu-scheduler-policy: "binpack"  # gather the two pods onto the same GPU
spec:
  containers:
  - name: cuda
    image: vllm/vllm-openai:latest
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 1
        nvidia.com/gpumem: 2000
        nvidia.com/gpucores: 50
        nvidia.com/priority: 1   # low priority
  restartPolicy: Never
```

```python {caption="[File 6] matmul-rate.py", linenos=table}
import sys, time, torch
dur = float(sys.argv[1])
a = torch.randn(2048, 2048, device="cuda"); b = torch.randn(2048, 2048, device="cuda")
start = time.time(); last = start; n = 0
while time.time() - start < dur:
    c = a @ b; torch.cuda.synchronize(); n += 1
    now = time.time()
    if now - last >= 5:
        print(f"{time.strftime('%H:%M:%S')} {n / (now - last):.0f} matmul/s", flush=True)
        last = now; n = 0
```

```shell {caption="[Shell 4] 우선순위에 따른 Kernel 실행 Blocking 확인"}
# Create the low-priority pod first
$ kubectl apply -f hami-core-priority-low-pod.yaml
pod/hami-core-priority-low-pod created
# Create the high-priority pod after the low one is running
$ kubectl apply -f hami-core-priority-high-pod.yaml
pod/hami-core-priority-high-pod created

# Confirm that both pods share the same GPU through binpack
$ for p in high low; do echo "$p: $(kubectl get pod hami-core-priority-$p-pod -o jsonpath='{.metadata.annotations.hami\.io/vgpu-devices-allocated}')"; done
high: GPU-d56f5ef1-4d89-6e21-4c96-530c2395eb1b,NVIDIA,2000,50:;
low: GPU-d56f5ef1-4d89-6e21-4c96-530c2395eb1b,NVIDIA,2000,50:;

# Priority injected as CUDA_TASK_PRIORITY
$ for p in high low; do echo "$p: $(kubectl exec hami-core-priority-$p-pod -- env | grep -E 'CUDA_TASK_PRIORITY|CUDA_DEVICE_SM_LIMIT' | sort | tr '\n' ' ')"; done
high: CUDA_DEVICE_SM_LIMIT=50 CUDA_TASK_PRIORITY=0
low: CUDA_DEVICE_SM_LIMIT=50 CUDA_TASK_PRIORITY=1

# Copy the matmul script into both pods
$ for p in high low; do kubectl cp matmul-rate.py hami-core-priority-$p-pod:/tmp/matmul-rate.py; done

# Run low for 95 seconds, then high for 30 seconds starting 30 seconds later
$ kubectl exec hami-core-priority-low-pod -- python3 /tmp/matmul-rate.py 95 | sed 's/^/low  /' &
$ sleep 30; kubectl exec hami-core-priority-high-pod -- python3 /tmp/matmul-rate.py 30 | sed 's/^/high /'
low  04:59:25 679 matmul/s
low  04:59:30 697 matmul/s
low  04:59:35 695 matmul/s
low  04:59:40 693 matmul/s
low  04:59:45 692 matmul/s
low  04:59:50 690 matmul/s
high 04:59:55 686 matmul/s
high 05:00:00 689 matmul/s
high 05:00:05 688 matmul/s
high 05:00:10 687 matmul/s
high 05:00:15 685 matmul/s
low  05:00:30 2 matmul/s
low  05:00:35 688 matmul/s
low  05:00:40 684 matmul/s
low  05:00:45 683 matmul/s
low  05:00:50 681 matmul/s
```

[File 5]는 같은 GPU를 공유할 우선순위 `0`과 `1`의 Pod 두 개이며, 각각 50%의 SM 사용률을 요청한다. Test Node는 GPU 4장을 가지고 있어 기본 정책인 `spread`로는 두 Pod가 서로 다른 GPU에 분산되기 때문에, `binpack` 정책으로 같은 GPU에 모았다. 두 Pod를 동시에 생성하면 Scheduling 경합으로 서로 다른 GPU에 배치될 수 있어 낮은 우선순위의 Pod가 Running이 된 후에 높은 우선순위의 Pod를 생성하였다. [File 6]은 2048 × 2048 행렬 곱셈을 반복하면서 5초마다 초당 실행 횟수를 출력하는 Script이다.

[Shell 4]는 두 Pod의 `hami.io/vgpu-devices-allocated` Annotation이 같은 GPU UUID를 담아 한 GPU를 공유하는 것을 확인한 후, 낮은 우선순위의 Pod가 Script를 실행하는 도중에 높은 우선순위의 Pod가 30초 동안 Script를 실행한 결과이며, 두 명령어의 출력은 시각 순서로 정렬하였다. `CUDA_TASK_PRIORITY` 환경 변수에는 각 Pod의 우선순위가 주입되어 있다.

낮은 우선순위의 Pod는 혼자 GPU를 이용하는 동안 SM 사용률 제한이 50%임에도 초당 약 690회를 실행한다. [File 5]의 두 Pod는 `GPU_CORE_UTILIZATION_POLICY`를 설정하지 않아 기본값인 `default` 정책으로 동작하는데, `default` 정책에서는 `vgpu-monitor`가 5초 주기의 집계에서 같은 GPU에 Kernel을 실행 중인 다른 Container가 없다고 판단하는 동안 SM 사용률 제한을 해제하기 때문이다.

높은 우선순위의 Pod가 실행을 시작하면 낮은 우선순위의 Pod는 Blocking되어 약 40초 동안 출력이 없으며, 이 동안 높은 우선순위의 Pod는 같은 우선순위의 다른 Container가 없기 때문에 역시 제한 없이 초당 약 687회를 실행한다. 05:00:30의 `2 matmul/s`는 Blocking 전후를 포함한 구간의 평균값이며, 높은 우선순위의 Pod가 종료된 후 `vgpu-monitor`의 다음 주기에 Blocking이 해제되어 낮은 우선순위의 Pod는 다시 초당 약 685회를 실행한다.

### 1.5. MIG Mode

MIG Mode는 `operatingmode`가 `mig`인 Node에서 동작하며, vGPU 요청에 따라서 MIG Instance를 동적으로 생성하여 할당하는 **Dynamic MIG** 기능을 이용한다. HAMi-core의 Software Level 제한과 다르게 MIG는 GPU의 SM과 Memory를 Hardware Level에서 격리하기 때문에 더 높은 격리 수준을 제공하며, Pod는 HAMi-core Mode와 동일한 vGPU Resource로 MIG Instance를 요청한다. 또한 하나의 GPU에 여러 MIG Instance를 생성할 수 있기 때문에, HAMi-core Mode와 다르게 하나의 Container가 요청한 다수의 vGPU가 같은 GPU에 함께 배치될 수 있다.

#### 1.5.1. vs NVIDIA Device Plugin

NVIDIA Device Plugin은 시작할 때 이미 생성된 MIG Instance를 조회하여 kubelet에 Device로 등록하기 때문에, MIG 구성을 변경하면 Device Plugin을 재시작해야 변경된 Device 목록이 반영된다. 반면 HAMi Device Plugin은 MIG Mode에서도 부모 GPU를 기준으로 만든 vGPU를 kubelet에 등록하고 MIG Instance는 `Allocate()` 처리 중에 생성하여 그 UUID를 Container에 전달하기 때문에, MIG Instance가 생성되고 회수되어도 Device Plugin을 재시작할 필요가 없다.

다만 GPU의 MIG Mode가 꺼져 있으면 HAMi Device Plugin이 첫 할당 시점에 MIG Mode를 직접 켜는데, A100 같은 Ampere GPU는 MIG Mode 변경에 GPU Reset이나 VM 재부팅이 필요할 수 있어 이 경우 할당이 실패한다. 또한 HAMi가 MIG Instance의 생성과 제거를 단독으로 담당해야 하기 때문에, GPU Operator의 MIG Manager나 `mig-parted` 도구를 HAMi와 함께 운용할 수 없다.

#### 1.5.2. MIG Instance 요청

```yaml {caption="[File 7] MIG Mode를 지정하는 Pod 예제", linenos=table}
apiVersion: v1
kind: Pod
metadata:
  name: mig-pod
  annotations:
    nvidia.com/vgpu-mode: "mig"                   # fix the vGPU to MIG Mode nodes
    nvidia.com/mig-profile-preference: "3g.20gb"  # prefer this profile over smaller ones
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 2        # number of MIG instances to allocate
        nvidia.com/gpumem: 8000  # the smallest profile covering this size is selected (MiB)
```

[File 7]은 8000MiB의 Memory를 갖는 MIG Instance 두 개를 요청하는 Pod의 예제를 나타내고 있다. `nvidia.com/gpu`를 2 이상으로 지정하면 하나의 Container가 다수의 MIG Instance를 할당받으며, `nvidia.com/gpumem`은 Container 전체가 아니라 vGPU 하나에 적용되기 때문에 vGPU마다 요청한 Memory를 수용하는 MIG Profile이 하나씩 선택된다.

MIG Profile은 Memory 크기만으로 선택되기 때문에 `nvidia.com/gpucores` 요청은 이용되지 않으며, 할당 내역에는 요청 값 대신 선택된 Profile의 Memory 크기와 Core 값이 기록된다. [File 7]의 두 Annotation은 각각 다음의 역할을 담당한다.

* `nvidia.com/vgpu-mode` : vGPU가 할당될 Mode를 고정한다. 생략하면 HAMi Scheduler가 `mig` Node와 `hami-core` Node를 하나의 vGPU Pool로 취급하여 조건을 만족하는 Node를 자유롭게 선택한다.
* `nvidia.com/mig-profile-preference` : 선호하는 MIG Profile을 지정한다. `migProfileAllowlist`에 정의된 Profile 이름이나 `4g` 같은 Slice 접두사를 쓸 수 있으며, 지정한 Profile이 요청한 Memory 크기를 수용하면 더 작은 Profile보다 먼저 선택된다.

#### 1.5.3. MIG Instance Scheduling

{{< figure caption="[Figure 4] A100 40GB MIG Profile" src="images/mig-a100-profile.png" width="800px" >}}

HAMi Scheduler는 `migProfileAllowlist` 설정에 GPU 모델별로 정의된 MIG Profile 중에서, Pod가 `nvidia.com/gpumem` 또는 `nvidia.com/gpumem-percentage`로 요청한 Memory 크기를 수용하는 가장 작은 Profile을 선택한다. [Figure 4]는 A100 40GB GPU에 정의된 `1g.5gb`, `2g.10gb`, `3g.20gb`, `4g.20gb`, `7g.40gb` Profile로 구성할 수 있는 조합을 나타내고 있으며, 각 행이 하나의 유효한 조합이고 각 열이 Memory Slice 하나에 해당한다.

MIG Instance는 GPU의 Memory Slice 위에 생성되며, MIG Profile마다 생성할 수 있는 시작 위치가 정해져 있다. A100 40GB GPU는 8개의 Slice를 가지며, `1g.5gb`는 0부터 6까지, `2g.10gb`는 0, 2, 4, `3g.20gb`는 0, 4에서 시작할 수 있고, `4g.20gb`와 `7g.40gb`는 0에서만 시작할 수 있다. 조합표에서 `7g.40gb`는 GPU 전체를 차지하고 `4g.20gb`는 항상 왼쪽 절반에 위치하는 것처럼, 큰 Profile일수록 놓일 수 있는 자리가 적다. 또한 남은 Slice가 어떤 Profile의 시작 위치와도 맞지 않으면 N/A로 남아 이용할 수 없는데, 마지막 Slice 하나만 남은 경우 `1g.5gb`가 위치 7에서 시작할 수 없기 때문에 빈 Slice로 버려진다. 따라서 먼저 생성된 MIG Instance의 위치가 이후에 생성할 수 있는 MIG Profile과 GPU의 활용도를 함께 제한한다.

HAMi Scheduler는 HAMi Device Plugin이 NVML로 조회하여 등록한 위치 목록 중에서 큰 MIG Profile이 들어갈 자리를 최대한 보존하는 위치를 선택한다. 이를 위해서 Slice 전체를 앞쪽 영역과 뒤쪽 영역으로 나누어 관리하며, A100 40GB GPU에서는 위치 0부터 3까지가 앞쪽 영역, 4부터 7까지가 뒤쪽 영역이 된다. 위치 후보에는 다음의 기준이 순서대로 적용된다.

* **빈 영역 보존** : 완전히 비어 있는 영역이 더 많이 남는 위치를 우선하여, 이미 이용 중인 영역 안에 자리가 있으면 빈 영역을 새로 이용하지 않는다.
* **영역 용도 구분** : 영역 전체를 차지하는 크기의 Profile은 시작할 수 있는 위치가 더 적은 영역에 배치하고, 그보다 작은 Profile은 반대쪽 영역에 배치한다. A100 40GB GPU에서는 뒤쪽 영역이 `3g.20gb`를 위해 비워진다.
* **바깥쪽부터 채우기** : 같은 영역 안에서는 두 영역이 맞닿는 경계에서 먼 바깥쪽부터 채워서, 경계 주변에 연속된 빈 Slice를 남긴다.

예를 들어 빈 A100 40GB GPU에 `2g.10gb` 2개를 차례로 생성하면 두 Instance는 앞쪽 영역의 바깥쪽부터 위치 0과 2에 배치되고, 뒤쪽 영역이 통째로 비어 있기 때문에 이후에도 위치 4에 `3g.20gb`를 생성할 수 있다. 다만 이러한 보존은 위치 제약 안에서만 가능하기 때문에, 위치 0에서만 시작할 수 있는 `4g.20gb`는 작은 Profile이 위치 0을 차지하면 생성할 수 없다.

#### 1.5.4. MIG Instance 할당

{{< figure caption="[Figure 5] Dynamic MIG Allocation Process" src="images/hami-nvidia-dynamic-mig.png" width="900px" >}}

[Figure 5]는 Scheduling으로 선택된 MIG Instance가 Pod에 할당되기까지의 과정을 나타내고 있다. HAMi Scheduler와 HAMi Device Plugin은 직접 통신하지 않고 Pod의 Annotation을 매개로 예약 내역을 주고받으며, 전체 할당은 다음의 순서로 진행된다.

1. HAMi Scheduler는 선택한 MIG Profile과 생성할 물리 위치를 예약하여 Pod의 `hami.io/vgpu-mig-allocations` Annotation에 기록한다.
2. Pod가 Bind된 Node의 kubelet은 HAMi Device Plugin에게 `Allocate()` gRPC 요청을 전송한다.
3. HAMi Device Plugin은 Pod의 Annotation에서 예약된 Profile과 위치를 조회한다.
4. HAMi Device Plugin은 예약된 Profile의 GPU Instance와 Compute Instance를 NVML을 통해서 동적으로 생성하여 Container에 할당한다.

```yaml {caption="[File 8] mig-2g-a-pod.yaml, mig-2g-b-pod.yaml, mig-3g-pod.yaml", linenos=table}
# mig-2g-a-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: mig-2g-a
  annotations:
    nvidia.com/vgpu-mode: "mig"                   # fix the vGPU to MIG Mode nodes
    hami.io/gpu-scheduler-policy: "binpack"       # gather the three pods onto the same GPU
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 1
        nvidia.com/gpumem: 9000   # covered by 2g.10gb (10GB)
---
# mig-2g-b-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: mig-2g-b
  annotations:
    nvidia.com/vgpu-mode: "mig"
    hami.io/gpu-scheduler-policy: "binpack"
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 1
        nvidia.com/gpumem: 9000
---
# mig-3g-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: mig-3g
  annotations:
    nvidia.com/vgpu-mode: "mig"
    hami.io/gpu-scheduler-policy: "binpack"
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 1
        nvidia.com/gpumem: 19000  # covered by 3g.20gb (20GB)
```

MIG Mode의 실측은 A100-SXM4-40GB GPU 8장이 장착된 Node에서 수행하며, Node의 프로비저닝과 MIG Mode 활성화는 1.7에서 별도로 다룬다. [File 8]은 하나의 A100 위에 `2g.10gb` 2개와 `3g.20gb` 1개의 MIG Instance 조합을 구성하는 Pod를 나타내고 있다. 기본 Device Scheduling 정책인 `spread`는 vGPU를 서로 다른 GPU에 분산하기 때문에 `binpack` 정책으로 세 Pod의 vGPU를 같은 GPU에 모으며, MIG Instance Scheduling에 따라서 `2g.10gb`는 위치 0과 2에, `3g.20gb`는 위치 4에 생성된다. [Figure 6]은 이렇게 완성된 Config 8의 MIG Instance 배치를 나타내고 있다.

{{< figure caption="[Figure 6] Config 8 MIG Instance Placement" src="images/mig-config8-placement.png" width="800px" >}}

```shell {caption="[Shell 5] Config 8 구성 확인"}
# HAMi annotations recorded on mig-2g-a: 2g.10gb reserved at position 0
$ kubectl get pod mig-2g-a -o yaml | grep 'hami.io/'
    hami.io/bind-phase: success
    hami.io/bind-time: "1797137719"
    hami.io/gpu-scheduler-policy: binpack
    hami.io/vgpu-devices-allocated: GPU-a7e8ab2b-5a15-acc1-7d7f-6cb1cd99f4cf,NVIDIA,9984,29:;
    hami.io/vgpu-devices-to-allocate: ;;
    hami.io/vgpu-mig-allocations: '[{"containerIndex":0,"deviceIndex":0,"gpuUUID":"GPU-a7e8ab2b-5a15-acc1-7d7f-6cb1cd99f4cf","profile":"2g.10gb","placement":{"start":0,"size":2},"migUUID":"MIG-3cd522be-e9dd-54a1-ade5-ce6241526d32","gpuInstanceID":3,"computeInstanceID":0}]'
    hami.io/vgpu-node: ip-10-210-121-24.ap-northeast-2.compute.internal
    hami.io/vgpu-time: "1797137719"

# Env injected into mig-2g-a: only the MIG UUID, no CUDA/SM limit variables
$ kubectl exec mig-2g-a -- env | grep -E 'CUDA_DEVICE|GPU_CORE|NVIDIA_VISIBLE'
NVIDIA_VISIBLE_DEVICES=MIG-3cd522be-e9dd-54a1-ade5-ce6241526d32

# HAMi annotations recorded on mig-2g-b: 2g.10gb reserved at position 2
$ kubectl get pod mig-2g-b -o yaml | grep 'hami.io/'
    hami.io/bind-phase: success
    hami.io/bind-time: "1797137724"
    hami.io/gpu-scheduler-policy: binpack
    hami.io/vgpu-devices-allocated: GPU-a7e8ab2b-5a15-acc1-7d7f-6cb1cd99f4cf,NVIDIA,9984,29:;
    hami.io/vgpu-devices-to-allocate: ;;
    hami.io/vgpu-mig-allocations: '[{"containerIndex":0,"deviceIndex":0,"gpuUUID":"GPU-a7e8ab2b-5a15-acc1-7d7f-6cb1cd99f4cf","profile":"2g.10gb","placement":{"start":2,"size":2},"migUUID":"MIG-ef23c69e-e1ae-5533-a3d0-a91694382ff9","gpuInstanceID":4,"computeInstanceID":0}]'
    hami.io/vgpu-node: ip-10-210-121-24.ap-northeast-2.compute.internal
    hami.io/vgpu-time: "1797137724"

# Env injected into mig-2g-b: only the MIG UUID, no CUDA/SM limit variables
$ kubectl exec mig-2g-b -- env | grep -E 'CUDA_DEVICE|GPU_CORE|NVIDIA_VISIBLE'
NVIDIA_VISIBLE_DEVICES=MIG-ef23c69e-e1ae-5533-a3d0-a91694382ff9

# HAMi annotations recorded on mig-3g: 3g.20gb reserved at position 4
$ kubectl get pod mig-3g -o yaml | grep 'hami.io/'
    hami.io/bind-phase: success
    hami.io/bind-time: "1797137730"
    hami.io/gpu-scheduler-policy: binpack
    hami.io/vgpu-devices-allocated: GPU-a7e8ab2b-5a15-acc1-7d7f-6cb1cd99f4cf,NVIDIA,20224,43:;
    hami.io/vgpu-devices-to-allocate: ;;
    hami.io/vgpu-mig-allocations: '[{"containerIndex":0,"deviceIndex":0,"gpuUUID":"GPU-a7e8ab2b-5a15-acc1-7d7f-6cb1cd99f4cf","profile":"3g.20gb","placement":{"start":4,"size":4},"migUUID":"MIG-dd8d3393-51c7-51a1-b99a-1124bf7200a9","gpuInstanceID":2,"computeInstanceID":0}]'
    hami.io/vgpu-node: ip-10-210-121-24.ap-northeast-2.compute.internal
    hami.io/vgpu-time: "1797137730"

# Env injected into mig-3g: only the MIG UUID, no CUDA/SM limit variables
$ kubectl exec mig-3g -- env | grep -E 'CUDA_DEVICE|GPU_CORE|NVIDIA_VISIBLE'
NVIDIA_VISIBLE_DEVICES=MIG-dd8d3393-51c7-51a1-b99a-1124bf7200a9

# MIG device visible inside the mig-2g-b pod
$ kubectl exec mig-2g-b -- nvidia-smi -L
GPU 0: NVIDIA A100-SXM4-40GB (UUID: GPU-a7e8ab2b-5a15-acc1-7d7f-6cb1cd99f4cf)
  MIG 2g.10gb     Device  0: (UUID: MIG-ef23c69e-e1ae-5533-a3d0-a91694382ff9)
```

[Shell 5]는 Config 8 구성이 완성된 모습을 Pod별로 나타내고 있다. Annotation에는 HAMi-core Mode와 동일한 공통 Annotation이 기록되고, 그 위에 MIG 예약 내역을 담는 `hami.io/vgpu-mig-allocations`가 추가된다. 세 Pod의 `hami.io/vgpu-mig-allocations` Annotation은 모두 같은 `gpuUUID`를 담고 있어 `binpack` 정책으로 같은 GPU에 모인 것을 확인할 수 있고, `placement`의 `start`는 예상대로 `2g.10gb`가 `0`과 `2`, `3g.20gb`가 `4`이다. `hami.io/vgpu-devices-allocated` Annotation에는 요청한 `9000`과 `19000` 대신 선택된 Profile의 Memory 크기인 `9984`와 `20224`, Core 값인 `29`와 `43`이 기록되어 있다.

HAMi Device Plugin이 Container에 주입하는 환경 변수는 `NVIDIA_VISIBLE_DEVICES` 하나이며, 예약된 MIG Instance의 UUID가 담겨 Container가 해당 MIG Device만 바라보게 한다. env 조회에 HAMi-core Mode에서 주입되던 `CUDA_DEVICE`, `GPU_CORE` 변수들을 포함했지만 `NVIDIA_VISIBLE_DEVICES`만 출력되어, `CUDA_DEVICE_MEMORY_LIMIT` 같은 제한 환경 변수가 주입되지 않는 것을 확인할 수 있다. MIG Mode에서는 제한이 Library가 아니라 MIG Instance의 Hardware 격리로 이루어지기 때문에 HAMi-core Library와 제한 환경 변수가 모두 필요 없다. Pod 안의 `nvidia-smi -L`도 환경 변수의 UUID와 일치하는 MIG Device 하나만 보여준다.

#### 1.5.5. MIG Instance 재할당

Pod가 종료되어도 MIG Instance는 바로 제거되지 않고 Idle 상태로 남으며, 같은 위치에 같은 크기의 MIG Instance가 다시 예약되면 HAMi Device Plugin은 새로 생성하지 않고 Idle 상태의 MIG Instance를 재사용한다. 같은 Profile이 다시 요청될 때 MIG Instance를 제거하고 다시 생성하는 Overhead를 줄이기 위해서이며, 재사용되는 MIG Instance는 MIG UUID도 그대로 유지된다. HAMi Device Plugin은 5초 주기로 실행 중인 Pod의 `hami.io/vgpu-mig-allocations` Annotation과 자신이 관리하는 MIG Instance를 비교하여, 이용하는 Pod가 없는 MIG Instance를 Idle 상태로 전환한다.

반면 HAMi Scheduler는 종료되지 않은 Pod의 Annotation만으로 MIG Instance의 위치를 계산하기 때문에 Idle 상태의 MIG Instance가 차지한 위치를 빈 공간으로 간주한다. 따라서 새로 예약된 위치가 Idle 상태의 MIG Instance와 겹칠 수 있으며, 이 경우 HAMi Device Plugin은 겹치는 MIG Instance를 오래 이용되지 않은 순서대로 제거한 후 새로운 MIG Instance를 생성한다.

```yaml {caption="[File 9] mig-2g-c-pod.yaml, mig-1g-a-pod.yaml, mig-1g-b-pod.yaml", linenos=table}
# mig-2g-c-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: mig-2g-c
  annotations:
    nvidia.com/vgpu-mode: "mig"
    hami.io/gpu-scheduler-policy: "binpack"
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 1
        nvidia.com/gpumem: 9000   # covered by 2g.10gb (10GB)
---
# mig-1g-a-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: mig-1g-a
  annotations:
    nvidia.com/vgpu-mode: "mig"
    hami.io/gpu-scheduler-policy: "binpack"
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 1
        nvidia.com/gpumem: 4500   # covered by 1g.5gb (5GB)
---
# mig-1g-b-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: mig-1g-b
  annotations:
    nvidia.com/vgpu-mode: "mig"
    hami.io/gpu-scheduler-policy: "binpack"
spec:
  containers:
  - name: cuda
    image: nvidia/cuda:12.4.0-base-ubuntu22.04
    command: ["sleep", "infinity"]
    resources:
      limits:
        nvidia.com/gpu: 1
        nvidia.com/gpumem: 4500
```

[File 9]는 `mig-2g-a`와 `mig-2g-b` Pod를 삭제한 후 적용하는 `2g.10gb` Pod 1개와 `1g.5gb` Pod 2개를 나타내고 있다. 삭제된 두 Pod의 `2g.10gb` Instance는 위치 0과 2에 Idle 상태로 남는다. 먼저 생성하는 `mig-2g-c`는 위치 0에 예약되어 같은 위치에 같은 크기로 남아 있는 Idle Instance를 재사용하는 경우를 확인하고, 이어서 생성하는 `1g.5gb` Pod 2개는 위치 2의 Idle Instance와 겹쳐 회수한 후 새로 생성하는 경우를 확인한다. [Figure 7]은 이 과정에서 단계별로 변화하는 MIG Instance 배치를 나타내고 있다.

{{< figure caption="[Figure 7] MIG Instance Placement with Idle Reuse and Reclaim" src="images/mig-realloc-placement.png" width="800px" >}}

```shell {caption="[Shell 6] Idle MIG Instance 재사용과 회수"}
# Replace both 2g.10gb pods with one 2g.10gb pod and two 1g.5gb pods
$ kubectl delete pod mig-2g-a mig-2g-b
$ kubectl apply -f mig-2g-c-pod.yaml
$ kubectl apply -f mig-1g-a-pod.yaml -f mig-1g-b-pod.yaml

# mig-2g-c reuses mig-2g-a's instance at position 0; the 1g.5gb pods get new instances at positions 2 and 3
$ kubectl get pod mig-2g-c mig-1g-a mig-1g-b mig-3g -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.metadata.annotations.hami\.io/vgpu-mig-allocations}{"\n"}{end}'
mig-2g-c	[{..."profile":"2g.10gb","placement":{"start":0,"size":2},"migUUID":"MIG-3cd522be-e9dd-54a1-ade5-ce6241526d32"...}]
mig-1g-a	[{..."profile":"1g.5gb","placement":{"start":2,"size":1},"migUUID":"MIG-ad1e32e6-5873-54cb-909b-430def758b3c"...}]
mig-1g-b	[{..."profile":"1g.5gb","placement":{"start":3,"size":1},"migUUID":"MIG-3404e76c-fc91-58ed-9149-df781e90f996"...}]
mig-3g	[{..."profile":"3g.20gb","placement":{"start":4,"size":4},"migUUID":"MIG-dd8d3393-51c7-51a1-b99a-1124bf7200a9"...}]

# MIG instance lifecycle: created -> cached as idle -> reused or reclaimed
$ kubectl logs -n addon-hami ds/hami-device-plugin -c device-plugin | grep -E 'migmgr.go:(576|664|739|907)'
... "created scheduler-reserved MIG allocation" uuid="MIG-3cd522be...d32" gpu=5 profile="2g.10gb" start=0
... "created scheduler-reserved MIG allocation" uuid="MIG-ef23c69e...ff9" gpu=5 profile="2g.10gb" start=2
... "created scheduler-reserved MIG allocation" uuid="MIG-dd8d3393...0a9" gpu=5 profile="3g.20gb" start=4
... "cached released MIG allocation" uuid="MIG-3cd522be...d32" gpu=5 profile="2g.10gb" start=0
... "cached released MIG allocation" uuid="MIG-ef23c69e...ff9" gpu=5 profile="2g.10gb" start=2
... "reused idle MIG allocation" uuid="MIG-3cd522be...d32" gpu=5 profile="2g.10gb" start=0
... "reclaimed idle MIG allocation under placement pressure" uuid="MIG-ef23c69e...ff9" gpu=5 profile="2g.10gb" start=2
... "created scheduler-reserved MIG allocation" uuid="MIG-ad1e32e6...b3c" gpu=5 profile="1g.5gb" start=2
... "created scheduler-reserved MIG allocation" uuid="MIG-3404e76c...996" gpu=5 profile="1g.5gb" start=3
```

[Shell 6]은 두 `2g.10gb` Pod를 `mig-2g-c`와 `1g.5gb` Pod 2개로 교체한 결과를 나타내고 있다. `mig-2g-c`의 `migUUID`는 Config 8에서 `mig-2g-a`가 쓰던 값과 동일하여 위치 0의 Idle Instance가 재생성 없이 재사용된 것을 확인할 수 있고, `1g.5gb` 2개는 새로운 UUID로 위치 2와 3에 생성되었다. 동작 중이던 `mig-3g`의 MIG Instance는 전환 동안 그대로 유지된다.

HAMi Device Plugin의 Log는 이 과정을 네 종류의 Record로 보여준다. 두 Pod가 삭제되자 `2g.10gb` Instance 2개는 즉시 제거되지 않고 `cached released MIG allocation`으로 Idle 상태가 되며, `mig-2g-c`의 예약은 위치 0의 Idle Instance와 크기가 일치하여 `reused idle MIG allocation`으로 재사용된다. 반면 위치 2의 Idle Instance는 `1g.5gb` 예약과 겹쳐 `reclaimed idle MIG allocation under placement pressure`로 제거되고, `created scheduler-reserved MIG allocation`으로 `1g.5gb` 2개가 생성된다. 이처럼 Dynamic MIG는 Node를 Cordon하거나 GPU 전체의 MIG 구성을 다시 만들지 않고, 비워진 Slice 위치에서만 MIG Instance를 Workload 단위로 교체한다.

### 1.6. GPU Health Check

```yaml {caption="[File 10] 장애 GPU가 반영된 Node Annotation과 Allocatable 예제 (health 외 필드는 생략)", linenos=table}
apiVersion: v1
kind: Node
metadata:
  annotations:
    hami.io/node-nvidia-register: '[{"id":"GPU-52223a4f-...","health":true},{"id":"GPU-d56f5ef1-...","health":false},{"id":"GPU-38aef058-...","health":true},{"id":"GPU-255b015d-...","health":true}]'
status:
  allocatable:
    nvidia.com/gpu: "30"  # vGPUs of the unhealthy GPU are excluded (40 -> 30)
```

GPU Health Check의 결과는 두 곳에 반영된다. 정상 상태의 Node는 [File 2]와 같이 모든 GPU의 `health`가 `true`이고 Allocatable의 `nvidia.com/gpu`가 `40`이지만, GPU 1장이 장애로 판정되면 [File 10]과 같이 바뀐다. GPU별 상태는 `hami.io/node-nvidia-register` Annotation에 GPU 단위의 `health` 필드로 기록되어 장애 GPU만 `false`로 바뀌며, HAMi Scheduler는 이 필드를 읽어 해당 GPU를 선택에서 제외한다.

kubelet에는 장애 GPU로 만든 vGPU들이 Unhealthy Device로 보고되어 Node의 Allocatable에서 제외된다. Device 단위의 상태는 밖에서 조회할 수 없기 때문에, Allocatable에서는 `nvidia.com/gpu`가 `40`에서 `30`으로 줄어든 수치로만 나타난다.

#### 1.6.1. Unhealthy 판정

HAMi Device Plugin은 NVIDIA Device Plugin의 Health Check 구현을 이어받아 GPU의 장애를 감지한다. 감지의 기준이 되는 **Xid**는 NVIDIA Driver가 GPU에서 오류를 감지했을 때 남기는 오류 번호이며, 잘못된 Memory 접근이나 GPU 통신 두절처럼 번호마다 오류의 원인이 정의되어 있다. HAMi Device Plugin은 NVML Event를 구독하여 Xid 발생을 전달받고, GPU 장애를 뜻하는 Critical Error Event가 발생하면 해당 GPU를 `Unhealthy`로 표시하여 새로운 할당을 막는다. ECC Event도 함께 구독하지만 `Unhealthy` 판정에는 이용하지 않는다.

Event 구독이 실패하는 경우에는 보수적으로 동작한다. NVML Event 등록에 실패한 GPU는 장애가 발생해도 감지할 방법이 없기 때문에 처음부터 `Unhealthy`로 표시된다. Event 대기는 Node의 모든 GPU가 공유하는 하나의 Event Set에서 이루어지기 때문에, 대기 자체가 실패하면 어느 GPU의 장애도 감지할 수 없는 상태가 되어 Node의 모든 GPU가 `Unhealthy`로 표시된다.

모든 Xid가 GPU 자체의 장애를 뜻하지는 않는다. App이 허용되지 않은 Memory 주소에 접근하는 경우처럼 App의 잘못으로 발생하는 번호도 있기 때문에, Xid `13` (Graphics Engine Exception), `31` (GPU Memory Page Fault), `43` (GPU Stopped Processing), `45` (Preemptive Cleanup), `68` (Video Processor Exception), `109` (Context Switch Timeout) 는 Application 오류로 간주되어 기본적으로 무시된다. App의 버그 때문에 정상적인 GPU가 `Unhealthy`로 표시되는 것을 막기 위해서다.

무시할 Xid는 환경 변수로 조정할 수 있다. `DP_DISABLE_HEALTHCHECKS` 환경 변수는 추가로 무시할 Xid 목록을 지정하거나 `all`로 Health Check 전체를 비활성화하며, `DP_ENABLE_HEALTHCHECKS` 환경 변수는 무시되는 Xid를 다시 활성화한다. 두 환경 변수는 Helm의 `devicePlugin.extraEnvs`로 지정할 수 있다.

#### 1.6.2. Unhealthy 복구

`Unhealthy`로 표시된 GPU를 다시 `Healthy`로 되돌리는 경로는 구현되어 있지 않다. 따라서 GPU가 복구되어도 HAMi Device Plugin Pod를 재시작해야 해당 GPU를 다시 이용할 수 있다. 또한 Health Check는 GPU의 새로운 할당만 막을 뿐, 이미 해당 GPU를 이용 중인 Pod를 종료하거나 다른 Node로 옮기지는 않는다.

### 1.7. EKS Karpenter 환경 구성

Karpenter는 Pending Pod의 Resource 요청을 Instance Type의 capacity와 비교하여 Node를 프로비저닝하는데, `nvidia.com/gpumem` 같은 HAMi의 확장 Resource는 Karpenter가 모르는 Resource이기 때문에 이를 요청하는 Pod만으로는 Node 생성이 시작되지 않는다.

```yaml {caption="[File 11] vGPU Resource 프로비저닝을 위한 Karpenter NodeOverlay", linenos=table}
apiVersion: karpenter.sh/v1alpha1
kind: NodeOverlay
metadata:
  name: gpu-a100-hami-capacity
spec:
  capacity:
    nvidia.com/gpumem: "327680"  # 40960 MiB x 8 GPUs, used only for scheduling simulation
  requirements:
  - key: node.kubernetes.io/instance-type
    operator: In
    values:
    - p4d.24xlarge
```

Karpenter의 **NodeOverlay**는 Scheduling Simulation에 이용하는 Instance Type 정보에 가격이나 Resource capacity 같은 속성을 덧씌우는 기능이며, [File 11]은 이를 이용하여 문제를 해결하는 예시를 나타내고 있다. p4d.24xlarge Instance Type의 capacity에 A100 40GB 8장 분량의 `nvidia.com/gpumem` (40960 × 8 = `327680`) 을 주입하여, Scheduling Simulation이 vGPU Resource 요청을 수용하고 Node를 프로비저닝하도록 한다. 덧씌운 capacity는 Scheduling Simulation에만 쓰이고 실제 Node의 Allocatable과는 무관하다.

Karpenter는 Pending Pod를 발견하면 먼저 Pod의 요청과 기존 Node의 Allocatable을 비교하여 기존 Node에 들어갈 수 있는지 확인하고, 들어갈 수 없을 때만 신규 Node를 프로비저닝한다. 그런데 실제 HAMi Node의 Allocatable에는 vGPU 개수인 `nvidia.com/gpu`만 등록되고 `nvidia.com/gpumem`과 `nvidia.com/gpucores`는 등록되지 않기 때문에, `nvidia.com/gpumem`을 요청하는 Pod는 Karpenter의 눈에 어떤 기존 Node에도 들어갈 수 없는 Pod로 보인다. 따라서 이런 Pod가 Pending이 되면 Karpenter는 항상 신규 Node를 프로비저닝하는 쪽으로 동작한다.

이 동작 덕분에 HAMi Scheduler가 MIG Profile 조합 제약처럼 Karpenter가 알지 못하는 이유로 배치를 거부해도 신규 Node가 추가되어 Pod가 Pending으로 고착되지는 않지만, 기존 Node에 실제로는 자리가 있는 경우에도 필요 이상의 Node가 추가될 수 있다. 반대로 Allocatable에 보이는 `nvidia.com/gpu`만 요청하는 Pod는 HAMi Scheduler가 배치를 거부해도 Karpenter의 눈에는 기존 Node에 vGPU 자리가 남아 있는 것으로 보이기 때문에, 신규 Node가 프로비저닝되지 않고 Pod가 Pending 상태로 남을 수 있다.

#### 1.7.1. MIG Mode 사전 활성화

A100 같은 Ampere GPU는 MIG Mode 전환에 GPU Reset이 필요하기 때문에, MIG Mode가 꺼진 채 부팅된 Node에서는 HAMi Device Plugin이 할당 시점에 MIG Mode를 켜지 못해 MIG Instance 할당이 실패한다. 따라서 Node Group의 userData나 AMI에 포함한 부팅 Script가 GPU를 이용하는 Process가 없는 부팅 시점에 `nvidia-smi -mig 1`로 MIG Mode를 켜고 Node를 한 번 재부팅하여, Node가 처음부터 MIG Mode가 켜진 상태로 준비되도록 한다. Hopper 세대부터는 GPU Reset 없이 MIG Mode를 전환할 수 있기 때문에 이러한 사전 활성화는 Ampere 세대에만 필요하다.

## 2. 참조

* HAMi GitHub : [https://github.com/Project-HAMi/HAMi](https://github.com/Project-HAMi/HAMi)
* HAMi-core GitHub : [https://github.com/Project-HAMi/HAMi-core](https://github.com/Project-HAMi/HAMi-core)
* HAMi Dynamic MIG 가이드 : [https://project-hami.io/docs/userguide/nvidia-device/dynamic-mig-support](https://project-hami.io/docs/userguide/nvidia-device/dynamic-mig-support)
* HAMi Scheduling 정책 : [https://project-hami.io/docs/userguide/nvidia-device/scheduling-policy](https://project-hami.io/docs/userguide/nvidia-device/scheduling-policy)
* HAMi GPU Topology Scheduling : [https://project-hami.io/docs/developers/gpu-topology-scheduling](https://project-hami.io/docs/developers/gpu-topology-scheduling)
* HAMi 설정 가이드 : [https://project-hami.io/docs/userguide/configure](https://project-hami.io/docs/userguide/configure)
* Kubernetes NVIDIA Device Plugin : [https://ssup2.github.io/blog-software/docs/theory-analysis/kubernetes-nvidia-device-plugin/](https://ssup2.github.io/blog-software/docs/theory-analysis/kubernetes-nvidia-device-plugin/)
* Kubernetes HAMi 설치 및 vLLM 모델 서빙 : [https://ssup2.github.io/blog-software/docs/record/kubernetes-hami-vllm-gpu-ubuntu-26.04/](https://ssup2.github.io/blog-software/docs/record/kubernetes-hami-vllm-gpu-ubuntu-26.04/)
