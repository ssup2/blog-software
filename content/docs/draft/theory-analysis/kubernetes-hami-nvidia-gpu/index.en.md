---
title: Kubernetes HAMi NVIDIA GPU
draft: true
---

## 1. Kubernetes HAMi NVIDIA GPU

**HAMi** supports sharing one NVIDIA GPU among multiple Pods. The Time-slicing technique of NVIDIA Device Plugin can also allocate one GPU to multiple Pods, but since all Pods use the GPU's Memory and compute resources together without limits, one Pod can occupy all Memory or monopolize computation. In contrast, HAMi uses a unit called **vGPU** that divides a GPU and allocates it to Pods, and divides the GPU in the following two ways depending on the Node's `operatingmode` setting.

* **HAMi-core Mode** : Shares one GPU through Time-slicing while dividing Memory size and compute ratio for each Pod. Each Pod is subject to the **Memory Size Limit**, which prevents allocating Memory beyond the allocated size, and the **SM Utilization Limit**, which keeps the utilization of SM (Streaming Multiprocessor), the compute unit of the GPU, at or below the allocated ratio. Since these limits are applied at the Software Level by intercepting CUDA API calls, Memory size and SM utilization can be specified as arbitrary values.
* **MIG Mode** : Partitions a MIG-capable GPU at the Hardware Level into MIG Instances with independent Memory and SMs and allocates them to Pods. It uses the **Dynamic MIG** feature that creates MIG Instances dynamically on request, and while the isolation is reliable, the GPU can only be divided in units of **MIG Profile**, the Memory and SM combinations NVIDIA defines for each GPU model.

{{< figure caption="[Figure 1] HAMi NVIDIA GPU Architecture" src="images/hami-nvidia-architecture.png" width="900px" >}}

[Figure 1] shows HAMi's NVIDIA GPU support configuration. Node A is in HAMi-core Mode, where Pod A and Pod B share one GPU by dividing Memory size and SM utilization, and Node B is in MIG Mode, where Pod C and Pod D are each allocated a separate MIG Instance. Neither Mode provides sharing based on NVIDIA MPS. NVIDIA GPU support is handled by the following three elements.

* **HAMi Scheduler** : Compares the NVIDIA GPU Resources in [Table 1] requested by a Pod with the GPU information recorded in each Node's `hami.io/node-nvidia-register` Annotation to select the Node and GPU on which to place the vGPU. On HAMi-core Mode Nodes, it selects a GPU with enough remaining Memory size and SM utilization, and on MIG Mode Nodes, it also selects the MIG Profile that covers the requested Memory size and the position at which to create it.
* **HAMi Device Plugin** : Runs on GPU Nodes through the `hami-device-plugin` DaemonSet, and in one Pod, the `device-plugin` Container, which registers vGPUs with kubelet, checks the Health state of GPUs, and allocates vGPUs, runs together with the `vgpu-monitor` Container, which exposes GPU and vGPU usage as Metrics. On MIG Mode Nodes, it also creates and reclaims MIG Instances.
* **HAMi-core** : The `libvgpu.so` Library injected into Containers in HAMi-core Mode, which intercepts CUDA Driver API calls to enforce the vGPU's Memory Size Limit and SM Utilization Limit.

{{< table caption="[Table 1] vGPU Resources provided by HAMi" >}}
| Resource | Purpose | HAMi-core Mode | MIG Mode |
|---|---|---|---|
| `nvidia.com/gpu` | Number of vGPUs to allocate to the Container | O | O |
| `nvidia.com/gpumem` | Memory size to allocate to each vGPU (in MiB) | O | O |
| `nvidia.com/gpumem-percentage` | Ratio of Memory to allocate to each vGPU relative to the physical GPU Memory (%). For example, specifying `50` allocates 8GiB on a 16GiB GPU and 40GiB on an 80GiB GPU, so the same ratio can be requested regardless of the GPU's Memory size. If specified together with `nvidia.com/gpumem`, `nvidia.com/gpumem` takes precedence | O | O |
| `nvidia.com/gpucores` | SM utilization each vGPU can use (%). For example, specifying `30` limits SM utilization to 30% or less on average, and specifying `100` allocates the entire physical GPU exclusively. If not specified, SM utilization is not limited | O | X |
| `nvidia.com/priority` | Priority between vGPU Workloads sharing the same GPU, where `0` is high, `1` is low, and the default is `1` | O | X |
{{< /table >}}

[Table 1] shows the vGPU Resources provided by HAMi. Both Modes request vGPUs with the same Resources, but MIG Mode does not use `nvidia.com/gpucores` and `nvidia.com/priority` because it selects the MIG Profile by Memory size only and HAMi-core is not injected. `nvidia.com/gpu` is a Resource with the same name as in NVIDIA Device Plugin, but in HAMi it means the number of vGPUs, not physical GPUs. If neither `nvidia.com/gpumem` nor `nvidia.com/gpumem-percentage` is specified, the request is treated as the entire Memory of the physical GPU, resulting in an exclusive allocation that does not share the GPU with other Pods.

When selecting the physical GPU on which to place a vGPU, HAMi Scheduler selects only GPUs where adding the values the Pod requested with `nvidia.com/gpumem` or `nvidia.com/gpumem-percentage` and `nvidia.com/gpucores` to the Memory size and SM utilization already allocated on that GPU does not exceed the GPU's total Memory size and 100%. For example, if 12GiB of Memory is already allocated on a 16GiB GPU, a vGPU requesting 8GiB of Memory is not placed on that GPU.

```yaml {caption="[File 1] Example Pod requesting a vGPU", linenos=table}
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

[File 1] shows an example Pod requesting two vGPUs, each with 3000MiB of Memory and 30% SM utilization. Setting `nvidia.com/gpu` to 2 or more lets one Container receive multiple vGPUs, and since `nvidia.com/gpumem` and `nvidia.com/gpucores` are limits applied to each single vGPU rather than to the Container as a whole, each vGPU gets 3000MiB of Memory and 30% of SM utilization.

### 1.1. vGPU Settings

{{< table caption="[Table 2] Major vGPU settings" >}}
| Setting | ConfigMap | Purpose (Default) |
|---|---|---|
| `deviceSplitCount` | `hami-scheduler-device`, `hami-device-plugin` | Maximum number of vGPUs that can be allocated on one physical GPU (`10`) |
| `deviceMemoryScaling` | `hami-scheduler-device`, `hami-device-plugin` | Ratio of allocatable Memory to physical Memory size (`1`) |
| `deviceCoreScaling` | `hami-scheduler-device`, `hami-device-plugin` | Ratio of allocatable SM utilization to physical SMs (`1`) |
| `operatingmode` | `hami-device-plugin` | vGPU operating Mode of the Node. One of `hami-core`, `mig`, `remote` (`hami-core`) |
{{< /table >}}

[Table 2] shows the major vGPU settings of NVIDIA GPU. Cluster-wide settings are defined in the `nvidia` Section of the `hami-scheduler-device` ConfigMap, and per-Node overrides are defined with the Node name or Node Label in the `nodeconfig` list of the `hami-device-plugin` ConfigMap. For settings that exist in both ConfigMaps, the `nodeconfig` value takes precedence on the selected Nodes, so even if `deviceSplitCount` in the `nvidia` Section is 10, a Node where `nodeconfig` specifies 2 applies 2. Even for the same setting, the `nvidia` Section uses camelCase such as `deviceSplitCount`, while `nodeconfig` uses lowercase such as `devicesplitcount`.

Since HAMi Device Plugin creates `deviceSplitCount` Device IDs per physical GPU and registers them with kubelet, for NVIDIA GPU, the number of physical GPUs × `deviceSplitCount` of `nvidia.com/gpu` is registered in the Node's Allocatable. Once the number of vGPUs placed on a physical GPU reaches `deviceSplitCount`, no new vGPU is placed on that GPU even if its Memory and SM utilization still have headroom.

`operatingmode` decides whether the Node divides GPUs in HAMi-core Mode or MIG Mode, and `remote` is a Mode that uses GPUs of other Servers over the network, which this post does not cover. Since `operatingmode` is specified per Node in `nodeconfig` by Node name or `nodelabelselector`, different Nodes in one Cluster can use different Modes, but different Modes cannot be specified for GPUs within one Node. Since HAMi Device Plugin reads the settings and Node Labels when it starts, the HAMi Device Plugin on the Node must be restarted after changing them.

Setting `deviceMemoryScaling` above 1 enables over-allocation, allocating more Memory than the physical Memory. The per-vGPU Memory limit is maintained, but it is an experimental feature that can cause physical GPU OOM if all vGPUs use Memory up to their limits. Setting `deviceCoreScaling` above 1 also allows allocating more SM utilization than the physical SMs. The two Scaling settings do not apply to MIG Mode, and in MIG Mode, the number of MIG Instances a GPU can hold limits the number of Containers that can share it instead of `deviceSplitCount`.

{{< table caption="[Table 3] vGPU settings that adjust Pod requests" >}}
| Setting | Applied At | Behavior (Default) |
|---|---|---|
| `defaultGPUNum` | Mutating Webhook | If a Container requests only GPU Memory or SM utilization without requesting the number of GPUs, fills `nvidia.com/gpu` with this value (`1`) |
| `defaultMemory` | HAMi Scheduler | Memory size (MiB) applied when a Container does not request GPU Memory. `0` treats the request as the entire GPU Memory (`0`) |
| `defaultCores` | HAMi Scheduler | SM utilization applied when a Container does not request SM utilization (`0`) |
| `overwriteEnv` | Mutating Webhook | If `true`, adds the `NVIDIA_VISIBLE_DEVICES=none` environment variable to Containers that do not request GPUs so that GPUs are not visible (`false`) |
| `runtimeClassName` | Mutating Webhook | If no RuntimeClass is specified for a Pod requesting GPUs, sets this value in the Pod's `spec.runtimeClassName` (`""`) |
{{< /table >}}

[Table 3] shows the vGPU settings that adjust Pod requests. The settings in [Table 3] are unrelated to the `Allocate()` response of HAMi Device Plugin and are applied when the Mutating Webhook changes the Pod spec at Pod creation or when HAMi Scheduler calculates the requested amount during Scheduling. If `runtimeClassName` is empty, Kubernetes' Default RuntimeClass is used.

```yaml {caption="[File 2] Node Annotation and Allocatable reflecting the vGPU settings", linenos=table}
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

{{< table caption="[Table 4] Node Register Annotation values for NVIDIA GPU" >}}
| Item | Value recorded for NVIDIA GPU |
|---|---|
| `id` | GPU UUID queried through NVML |
| `index` | GPU number within the Node |
| `count` | Value of `deviceSplitCount` |
| `devmem` | Physical Memory size (MiB) × `deviceMemoryScaling` |
| `devcore` | `100` × `deviceCoreScaling` (SM utilization %, `100` in MIG Mode) |
| `type` | GPU model name queried through NVML (normalized with the `NVIDIA` prefix) |
| `numa` | NUMA Node of the GPU queried through sysfs |
| `mode` | Value of `operatingmode` (`hami-core`, `mig`, `remote`) |
| `health` | GPU Health Check result |
{{< /table >}}

[File 2] shows the `hami.io/node-nvidia-register` Annotation that HAMi Device Plugin periodically records on GPU Nodes, and each GPU entry records values reflecting the settings in [Table 2] as shown in [Table 4]. As with the last GPU, `index` and `numa` are omitted from the JSON when they are `0`. Since `devmem` is the physical Memory size reported by the Driver, `23034` MiB, slightly smaller than the labeled capacity, is recorded for the 24GB L4.

The Node's Allocatable registers only `nvidia.com/gpu`, the number of vGPUs, as `40`, four physical GPUs × `deviceSplitCount`. `nvidia.com/gpumem` and `nvidia.com/gpucores` are not registered in the Allocatable, and HAMi Scheduler manages their available capacity based on the `devmem` and `devcore` values of the `hami.io/node-nvidia-register` Annotation.

### 1.2. Library Delivery

{{< figure caption="[Figure 2] HAMi NVIDIA GPU Library Delivery" src="images/hami-nvidia-library-delivery.png" width="900px" >}}

For a CUDA App to run in a Container allocated vGPUs, three kinds of Libraries are needed, and as shown in [Figure 2], each kind is delivered into the Container differently.

* **CUDA SDK** (`libcudart.so`, etc.) : Must be included in the Container Image in advance and is not delivered separately.
* **NVIDIA Driver Library** (`libcuda.so`, `libnvidia-ml.so`, etc.) : **NVIDIA Container Toolkit** mounts the Host's Libraries into the Container. This is the same as when using NVIDIA Device Plugin, and both HAMi-core Mode and MIG Mode receive them in the same way.
* **HAMi-core** (`libvgpu.so`, etc.) : When HAMi Device Plugin specifies the paths to mount, the Container Runtime mounts them. This method exists only in HAMi, and the delivery happens only in HAMi-core Mode, which performs Library-based virtualization.

Both the NVIDIA Driver Library and HAMi-core are ultimately delivered into the Container as Bind Mounts, and they differ in who puts the Mount entries into the Container configuration and through which path. For the NVIDIA Driver Library, HAMi Device Plugin does not specify the Mount directly, and with the default setting `deviceListStrategy: envvar`, it only puts the GPUs to allocate in the `NVIDIA_VISIBLE_DEVICES` environment variable of the `Allocate()` response. When the Container is created, the NVIDIA Container Toolkit Runtime reads this environment variable, generates a CDI specification of the required Libraries and Devices on the fly (`jit-cdi` Mode), and applies it to the Container configuration so that the mounts take place.

Since HAMi-core is a file that NVIDIA Container Toolkit does not know about, HAMi Device Plugin handles it separately. Since the mount source must exist on the Host, HAMi Device Plugin copies `libvgpu.so` in the Image to the Host's `/usr/local/vgpu` (based on the Helm `global.gpuHookPath` default) with `vgpu-init.sh` in the `postStart` Hook when it starts, and creates `ld.so.preload`. Later, when a Pod is created, HAMi Device Plugin specifies the following mount targets in the `Allocate()` response.

* `/usr/local/vgpu/libvgpu.so` : The path where the HAMi-core Library that HAMi Device Plugin copied to the Host at startup is delivered to the same path in the Container. It is mounted read-only so that the Code inside the Container cannot modify the Library that performs the isolation.
* `/etc/ld.so.preload` : The path of the file holding the list of Libraries the dynamic linker loads first. The Host's `/usr/local/vgpu/ld.so.preload` is mounted read-only at this path, and the file contains a single line, `/usr/local/vgpu/libvgpu.so`, pointing to the HAMi-core that exists at the same path in the Container through the mount above.
* `/usr/local/vgpu` : The path where HAMi-core's shared Cache file is located. The shared Cache is a file through which all CUDA Processes in the Container share the aggregated Memory usage and SM utilization, and `vgpu-monitor` also reads this file from the Host to expose the usage as Metrics. The Host's `/usr/local/vgpu/containers/<Pod UID>_<Container name>` Directory is created for each Container and mounted.
* `/tmp/vgpulock` : The path where the Lock files used by HAMi-core are located. Since the same Host path is mounted into every vGPU Container on the Node, HAMi-core in different Containers sees the same Lock, and it is used for mutual exclusion of work that requires Node-level serialization, such as the Host PID lookup for identifying its own Processes in NVML.

HAMi-core is injected through the `/etc/ld.so.preload` file, not the `LD_PRELOAD` environment variable. The `LD_PRELOAD` environment variable applies only to Processes that inherit it, so isolation breaks if the App clears environment variables when creating child Processes, whereas the `/etc/ld.so.preload` file is always read by the dynamic linker at the start of every Process, so it applies to all Processes in the Container regardless of environment variables.

### 1.3. GPU Scheduling

HAMi Scheduler selects the physical GPU on which to place vGPUs among the GPUs that can accommodate the Memory size and SM utilization requested by the Pod. HAMi provides Annotations for intervening in this selection, such as receiving only GPUs of a specific Type like A100, or specifying whether to pack vGPUs onto one GPU or spread them across multiple GPUs.

```yaml {caption="[File 3] Example Pod specifying the GPU Type and Scheduling policy", linenos=table}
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

[File 3] shows an example Pod that specifies the two Annotations together to be allocated two vGPUs on GPUs of the A100 Type with the `binpack` policy. The roles of the Annotations used for GPU Scheduling are as follows.

* `nvidia.com/use-gputype` : Specified on a Pod; the list of GPU Types allowed for allocation. For example, specifying `A100,V100` places vGPUs only on GPUs of those two Types.
* `nvidia.com/nouse-gputype` : Specified on a Pod; the list of GPU Types excluded from allocation.
* `nvidia.com/use-gpuuuid`, `nvidia.com/nouse-gpuuuid` : Specified on a Pod; the lists of GPU UUIDs allowed for or excluded from allocation.
* `hami.io/gpu-scheduler-policy` : Specified on a Pod; the Device Scheduling policy that picks the GPU on which to place vGPUs. The following policies are supported.
  * `binpack` : Packs vGPUs onto GPUs already in use.
  * `spread` : Spreads vGPUs across different GPUs, and is the default.
  * `mutex` : Excludes GPUs in use from the candidates, receiving only GPUs that no one is using.
  * `topology-aware` : Preferentially selects sets of GPUs connected through NVLink.
* `hami.io/node-nvidia-score` : Recorded on a Node by HAMi Device Plugin; the scores of the connection types (NVLink, PCIe) between GPU pairs measured through NVML. It is used as the input for Topology-based GPU selection.

Since v2.10.0, multiple policies separated by commas can be specified in `hami.io/gpu-scheduler-policy`, and all listed policies apply together. Since `binpack` and `spread` are sorting policies that decide which candidate GPU to pick first and there is no reason to combine them with each other, while `mutex` and `topology-aware` are conditions that filter the candidates or decide the set to prefer, the purpose of the comma combination is to specify a sorting policy and a condition together, such as `spread,topology-aware`. Among them, `topology-aware` is provided since v2.7.0 for the inter-GPU communication performance of Workloads requesting multiple GPUs, and it works only when the scores of `hami.io/node-nvidia-score` are being recorded by enabling the `ENABLE_TOPOLOGY_SCORE` environment variable in HAMi Device Plugin.

### 1.4. HAMi-core Mode

HAMi-core Mode is the default Mode that operates on Nodes whose `operatingmode` is `hami-core`, where HAMi Device Plugin injects HAMi-core into the Containers sharing one GPU through Time-slicing to enforce the vGPU's Memory Size Limit and SM Utilization Limit.

#### 1.4.1. HAMi-core Injection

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

```shell {caption="[Shell 1] Creating the Test Pod and checking the vGPU allocation"}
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

[File 4] is a Test Pod requesting two vGPUs, each limited to 2000MiB of Memory and 30% SM utilization, and it runs on a Node with four L4 GPUs. `GPU_CORE_UTILIZATION_POLICY=force` enforces the SM Utilization Limit even when no other Container uses the same GPU, and the official vLLM image containing CUDA PyTorch is reused as the image.

[Shell 1] shows the Annotations recorded by HAMi Scheduler and the environment variables injected by HAMi Device Plugin after the Pod is created. NVIDIA GPU uses `vgpu`, the name of the initial implementation, in the Accelerator part of Annotation names, and the recorded Annotations mean the following.

* `hami.io/vgpu-devices-allocated` : The allocation decided by HAMi Scheduler. The two requested vGPUs are recorded in the `UUID,Type,Memory,Core` format with the `:` delimiter between them.
* `hami.io/vgpu-devices-to-allocate` : The list of vGPUs waiting for allocation. Only the Container delimiters remain because the allocation has completed.
* `hami.io/bind-phase`, `hami.io/bind-time` : The state and time of the Bind step. It is `success` because the allocation has completed.
* `hami.io/vgpu-node`, `hami.io/vgpu-time` : The Node where the vGPUs are placed and the time the Node was selected.

HAMi Device Plugin reads these Annotations at `Allocate()` time to determine the GPUs to allocate and the limit values, injects them as the following environment variables, and registers `libvgpu.so` in `/etc/ld.so.preload`.

* `CUDA_DEVICE_MEMORY_LIMIT_<N>` : The Memory size limit injected once per vGPU.
* `CUDA_DEVICE_SM_LIMIT` : The SM utilization limit applied to all vGPUs in common.
* `CUDA_DEVICE_MEMORY_SHARED_CACHE` : The path of HAMi-core's shared Cache file.
* `NVIDIA_VISIBLE_DEVICES` : The list of GPUs visible to the Container, carrying the UUIDs of the physical GPUs as they are.
* `GPU_CORE_UTILIZATION_POLICY` : Not an injected value but the SM utilization limit policy set directly in [File 4].

Even with HAMi-core injected in the way shown in [Figure 2], a vGPU does not appear to the Container as a separate virtual device. The inflated vGPU Device IDs (`<UUID>-<n>`) are used only for kubelet's allocation management, and `NVIDIA_VISIBLE_DEVICES` and `nvidia-smi -L` in [Shell 1] show the UUIDs of the physical GPUs as they are, so the unit of the CUDA Device that the Container recognizes is the physical GPU, not the vGPU, and HAMi-core only limits the usage of this Device.

In HAMi-core Mode, even if two vGPUs of the same physical GPU were allocated to one Container, they would appear as one Device with the same UUID and could not be distinguished, so one Container receives at most one vGPU per physical GPU. As the two different physical GPU UUIDs recorded in the Annotation of [Shell 1] show, multiple vGPUs are always placed one on each of different physical GPUs, and Scheduling policies such as `binpack` and `spread` specified in `hami.io/gpu-scheduler-policy` do not change this placement and only decide which physical GPUs are selected.

However, HAMi-core is not injected into Containers that are allocated whole GPUs. If a Container requests the entire Memory of all allocated GPUs and requests no SM utilization or `100`, HAMi Device Plugin injects the `CUDA_DISABLE_CONTROL=true` environment variable instead of mounting `/etc/ld.so.preload`, turning off HAMi-core's limits.

#### 1.4.2. Memory, SM Utilization Limits

{{< figure caption="[Figure 3] HAMi-core Isolation" src="images/hami-core-isolation.png" width="900px" >}}

The vGPU's Memory Size Limit and SM Utilization Limit are enforced by HAMi-core (`libvgpu.so`) inside the Container. [Figure 3] shows how HAMi-core enforces the limits. `libvgpu.so` is a Library that defines functions with the same names as the CUDA Driver API, and since the dynamic linker binds a call to the function of the Library loaded first when a function with the same name exists in multiple Libraries, the functions of `libvgpu.so`, which is loaded before the CUDA Library, receive the App's CUDA Driver API calls instead. `libvgpu.so` checks whether a received call satisfies the limit conditions and then passes it to the function of the actual CUDA Library, so it can intervene in every call without modifying the App or the CUDA Library. There are many intercepted functions across the CUDA Driver API and the NVML API, but the points where the limits actually intervene fall into the following three kinds.

* **Memory allocation and free** : CUDA Memory allocation functions such as `cuMemAlloc()`, `cuMemAllocAsync()`, and `cuArrayCreate()`, and the corresponding Memory free functions such as `cuMemFree()`, `cuMemFreeAsync()`, and `cuArrayDestroy()`. They add and subtract the Container's usage and reject allocations beyond the limit.
* **Memory query** : The CUDA function `cuMemGetInfo()` and the NVML function `nvmlDeviceGetMemoryInfo()`. They return the vGPU's Memory size instead of the physical GPU's, making not only CUDA Apps but also `nvidia-smi`, which uses NVML, recognize the vGPU size as the total Memory.
* **Kernel launch** : CUDA Kernel launch functions such as `cuLaunchKernel()`. When Tokens are insufficient, they delay the launch to limit SM utilization.

The Memory Size Limit is enforced by intercepting Memory allocation APIs. `libvgpu.so` tracks the Container's GPU Memory usage whenever a Memory allocation function such as `cuMemAlloc()` is called, and returns CUDA's OOM (Out of Memory) Error when the usage exceeds the limit set in the `CUDA_DEVICE_MEMORY_LIMIT` environment variable.

```shell {caption="[Shell 2] Checking the vGPU Memory limit"}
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

[Shell 2] shows the Memory limit being applied. `nvidia-smi` reports the total Memory of each of the two vGPUs as `2000 MiB` inside the Pod, showing that HAMi-core replaced the `cuMemGetInfo()` result with the vGPU size. The 1200MB allocation succeeds because it is within the limit, but the 2500MB allocation is rejected with HAMi-core's `Device 0 OOM 2696937472 / 2097152000` Log, and PyTorch returns `CUDA out of memory`. The `2097152000` Bytes in the log is `2000 MiB` converted to Bytes, and since the limit is per vGPU, the 2000MiB of Device 1 remains usable regardless of the OOM on Device 0.

The SM Utilization Limit is enforced by intercepting kernel launch APIs. `libvgpu.so` manages whether kernels can be launched based on Tokens while periodically measuring the GPU's utilization, and when a kernel launch function such as `cuLaunchKernel()` is called and Tokens are insufficient, it delays the kernel launch to keep the vGPU's SM utilization at or below the limit set in the `CUDA_DEVICE_SM_LIMIT` environment variable. The limiting behavior can be changed with the `GPU_CORE_UTILIZATION_POLICY` environment variable as follows.

* `default` : The default, which releases the limit when no other Container uses the same GPU.
* `force` : Always enforces the limit regardless of whether other Containers use the same GPU.
* `disable` : Does not enforce the SM Utilization Limit.

```shell {caption="[Shell 3] Checking the SM utilization limit"}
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

[Shell 3] shows the Metrics exposed by the Node's `vgpu-monitor`, queried directly through port-forward while matmul runs continuously in the Pod. The `hami_container_device_utilization_ratio` Metric is exposed per vGPU (`vdevice_index`); vGPU 0 under load converges to the requested 30% limit at 27~31, while vGPU 1 with no load stays at 0. Since HAMi-core adjusts utilization by delaying kernel launches, instantaneous samples fluctuate above and below the limit, but the average matches the limit.

The usage information of App Containers allocated vGPUs is recorded by HAMi-core in the **Shared Memory Region**. Since the Memory limit applies per Container rather than per Process, all CUDA Processes in a Container must share one usage aggregate, and HAMi-core forms Shared Memory between Processes by mmapping the Cache file pointed to by the `CUDA_DEVICE_MEMORY_SHARED_CACHE` environment variable in [Shell 1]. The file stores the Memory and SM limit values and an array of Process Slots, and after the first Process initializes the limit values, each Process records its per-Device Memory usage and SM utilization in its own Slot.

Since the Cache file is created in the path that HAMi Device Plugin mounts into the App Container as a hostPath Volume, the same file can also be read outside the Container, and `vgpu-monitor` periodically reads the Cache files of the vGPU Containers on the Node and exposes per-Container Memory usage and SM utilization as Metrics. Meanwhile, sharing based on **NVIDIA MPS** (Multi-Process Service), which runs kernels of multiple Processes concurrently, is not implemented in HAMi Device Plugin.

#### 1.4.3. Priority

In HAMi-core Mode, **Priority** can be specified between Containers sharing the same GPU so that kernel launches of lower-priority Containers are paused while a higher-priority Container uses the GPU. Priority is specified as a Resource in the Container's `resources.limits`, such as `nvidia.com/priority: 0`, and a smaller value means a higher priority. The Mutating Webhook converts this value into the Container's `CUDA_TASK_PRIORITY` environment variable, and HAMi-core records this value in the Shared Memory Region when it starts. Containers without a specified priority are recorded as `1`. Priority is applied through the following process.

1. HAMi-core leaves a mark in the Shared Memory Region indicating a recent kernel launch whenever a kernel launch function is called.
2. Every 5 seconds, `vgpu-monitor` reads the Shared Memory Regions of all vGPU Containers on the Node and counts, per GPU and per priority, the Containers that recently launched kernels.
3. If a higher-priority Container is launching kernels on the same GPU, `vgpu-monitor` records the Blocking state in the Shared Memory Region of the lower-priority Containers.
4. When a kernel launch function is called, HAMi-core of a Container with the Blocking state waits in 1-second intervals until the Blocking state is released, and `vgpu-monitor` releases the Blocking state once the higher-priority Container no longer launches kernels.

In the same cycle, `vgpu-monitor` also decides whether the SM Utilization Limit applies to each Container. If a higher-priority Container or another Container with the same priority is launching kernels on the same GPU, it applies the SM Utilization Limit, and otherwise it releases the limit so that a Container using the GPU alone can use it beyond the limit. This is the behavior when `GPU_CORE_UTILIZATION_POLICY` is `default`.

Priority works only for Containers whose SM Utilization Limit is between `1` and `99`. Since HAMi-core skips priority handling at kernel launch for Containers that do not specify `nvidia.com/gpucores` or specify it as `100`, such Containers do not pause kernel launches of other Containers and are not paused themselves.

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

```shell {caption="[Shell 4] Checking kernel launch Blocking by priority"}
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

[File 5] is the two Pods with priorities `0` and `1` that will share the same GPU, each requesting 50% SM utilization. Since the Test Node has four GPUs and the default `spread` policy would distribute the two Pods across different GPUs, the `binpack` policy gathers them onto the same GPU. Creating the two Pods at the same time can place them on different GPUs due to a Scheduling race, so the higher-priority Pod was created after the lower-priority Pod became Running. [File 5] is a Script that repeats 2048 × 2048 matrix multiplications and prints the executions per second every 5 seconds.

[Shell 4] first confirms that the `hami.io/vgpu-devices-allocated` Annotations of the two Pods carry the same GPU UUID and share one GPU, and then shows the result of the higher-priority Pod running the Script for 30 seconds while the lower-priority Pod is running it, with the outputs of the two commands sorted by time. The `CUDA_TASK_PRIORITY` environment variable carries the priority of each Pod.

While the lower-priority Pod uses the GPU alone, it executes about 690 per second even though its SM Utilization Limit is 50%. The two Pods in [File 5] do not set `GPU_CORE_UTILIZATION_POLICY` and therefore run under the default `default` policy, and under this policy the SM Utilization Limit is released while `vgpu-monitor` judges, in its 5-second aggregation, that no other Container is launching kernels on the same GPU.

Once the higher-priority Pod starts running, the lower-priority Pod is Blocked with no output for about 40 seconds, and during this time the higher-priority Pod also executes about 687 per second without the limit because no other Container has the same priority. The `2 matmul/s` at 05:00:30 is the average over the interval including the Blocking period, and after the higher-priority Pod finishes, the Blocking is released at the next `vgpu-monitor` cycle and the lower-priority Pod returns to about 685 per second.

### 1.5. MIG Mode

MIG Mode operates on Nodes whose `operatingmode` is `mig` and uses the **Dynamic MIG** feature, which dynamically creates and allocates MIG Instances according to vGPU requests. Unlike HAMi-core's Software Level limits, MIG isolates the GPU's SMs and Memory at the Hardware Level and thus provides a higher isolation level, and Pods request MIG Instances with the same vGPU Resources as in HAMi-core Mode. Also, since multiple MIG Instances can be created on one GPU, unlike HAMi-core Mode, multiple vGPUs requested by one Container can be placed on the same GPU together.

#### 1.5.1. vs NVIDIA Device Plugin

Since NVIDIA Device Plugin looks up already created MIG Instances when it starts and registers them with kubelet as Devices, the Device Plugin must be restarted after the MIG configuration changes for the changed Device list to be reflected. In contrast, HAMi Device Plugin registers vGPUs based on the parent GPU with kubelet even in MIG Mode, and creates MIG Instances while handling `Allocate()` and passes their UUIDs to the Container, so the Device Plugin does not need to be restarted when MIG Instances are created and reclaimed.

However, if the GPU's MIG Mode is off, HAMi Device Plugin turns MIG Mode on by itself at the first allocation, and since Ampere GPUs such as A100 may require a GPU Reset or VM reboot to change MIG Mode, the allocation fails in that case. In addition, since HAMi must be solely responsible for creating and removing MIG Instances, GPU Operator's MIG Manager or the `mig-parted` tool cannot be operated together with HAMi.

#### 1.5.2. MIG Instance Request

```yaml {caption="[File 7] Example Pod specifying MIG Mode", linenos=table}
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

[File 7] shows an example Pod requesting two MIG Instances, each with 8000MiB of Memory. Setting `nvidia.com/gpu` to 2 or more lets one Container receive multiple MIG Instances, and since `nvidia.com/gpumem` applies to each single vGPU rather than to the Container as a whole, one MIG Profile covering the requested Memory is selected per vGPU.

Since MIG Profiles are selected by Memory size only, the `nvidia.com/gpucores` request is not used, and the Memory size and Core value of the selected Profile are recorded in the allocation history instead of the requested values. The two Annotations in [File 7] play the following roles.

* `nvidia.com/vgpu-mode` : Fixes the Mode in which the vGPU is allocated. If omitted, HAMi Scheduler treats `mig` Nodes and `hami-core` Nodes as one vGPU Pool and freely selects a Node that satisfies the conditions.
* `nvidia.com/mig-profile-preference` : Specifies the preferred MIG Profile. A Profile name defined in `migProfileAllowlist` or a Slice prefix such as `4g` can be used, and if the specified Profile covers the requested Memory size, it is selected before smaller Profiles.

#### 1.5.3. MIG Instance Scheduling

{{< figure caption="[Figure 4] A100 40GB MIG Profile" src="images/mig-a100-profile.png" width="800px" >}}

Among the MIG Profiles defined per GPU model in the `migProfileAllowlist` setting, HAMi Scheduler selects the smallest Profile that covers the Memory size the Pod requested with `nvidia.com/gpumem` or `nvidia.com/gpumem-percentage`. [Figure 4] shows the combinations that can be composed with the `1g.5gb`, `2g.10gb`, `3g.20gb`, `4g.20gb`, and `7g.40gb` Profiles defined for the A100 40GB GPU, where each row is one valid combination and each column corresponds to one Memory Slice.

MIG Instances are created on the GPU's Memory Slices, and the start positions at which each MIG Profile can be created are fixed. The A100 40GB GPU has 8 Slices, and `1g.5gb` can start from 0 to 6, `2g.10gb` at 0, 2, 4, `3g.20gb` at 0, 4, and `4g.20gb` and `7g.40gb` only at 0. As the combination table shows, larger Profiles have fewer places to sit: `7g.40gb` takes the entire GPU and `4g.20gb` always sits in the left half. Also, Slices that match the start position of no Profile are left as N/A and cannot be used; when only the last Slice remains, it is wasted as an empty Slice because `1g.5gb` cannot start at position 7. Therefore, the positions of MIG Instances created first limit both the MIG Profiles that can be created afterward and the utilization of the GPU.

From the position list that HAMi Device Plugin queries through NVML and registers, HAMi Scheduler selects the position that best preserves room for large MIG Profiles. To do so it manages the entire Slices divided into a front region and a back region; on the A100 40GB GPU, positions 0 to 3 form the front region and positions 4 to 7 form the back region. The following criteria are applied to position candidates in order.

* **Preserving empty regions** : Positions that leave more completely empty regions are preferred, so a new empty region is not used while there is room inside a region already in use.
* **Separating region roles** : Profiles whose size fills an entire region are placed in the region with fewer possible start positions, and smaller Profiles are placed in the opposite region. On the A100 40GB GPU, the back region is kept free for `3g.20gb`.
* **Filling from the outer edge** : Inside one region, positions are filled from the outer edge far from the boundary where the two regions meet, leaving contiguous free Slices around the boundary.

For example, when two `2g.10gb` are created one after another on an empty A100 40GB GPU, the two Instances are placed at positions 0 and 2 from the outer edge of the front region, and since the back region remains entirely empty, `3g.20gb` can still be created at position 4 afterward. This preservation works only within the position constraints, however, so `4g.20gb`, which can start only at position 0, cannot be created once a small Profile takes position 0.

#### 1.5.4. MIG Instance Allocation

{{< figure caption="[Figure 5] Dynamic MIG Allocation Process" src="images/hami-nvidia-dynamic-mig.png" width="900px" >}}

[Figure 5] shows the process until the MIG Instance selected by Scheduling is allocated to the Pod. HAMi Scheduler and HAMi Device Plugin do not communicate directly but exchange the reservation through the Pod's Annotation, and the whole allocation proceeds in the following order.

1. HAMi Scheduler reserves the selected MIG Profile and the physical position to create it, and records them in the Pod's `hami.io/vgpu-mig-allocations` Annotation.
2. kubelet on the Node to which the Pod is bound sends an `Allocate()` gRPC request to HAMi Device Plugin.
3. HAMi Device Plugin looks up the reserved Profile and position from the Pod's Annotation.
4. HAMi Device Plugin dynamically creates the GPU Instance and Compute Instance of the reserved Profile through NVML and allocates them to the Container.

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

The MIG Mode measurements are performed on a Node with eight A100-SXM4-40GB GPUs, and provisioning the Node and enabling MIG Mode are covered separately in 1.7. [File 8] shows Pods that compose a combination of two `2g.10gb` and one `3g.20gb` MIG Instances on one A100. Since the default Device Scheduling policy `spread` distributes vGPUs across different GPUs, the `binpack` policy gathers the vGPUs of the three Pods on the same GPU, and according to the MIG Instance Scheduling, `2g.10gb` is created at positions 0 and 2 and `3g.20gb` at position 4. [Figure 6] shows the MIG Instance placement of the completed Config 8.

{{< figure caption="[Figure 6] Config 8 MIG Instance Placement" src="images/mig-config8-placement.png" width="800px" >}}

```shell {caption="[Shell 5] Checking the Config 8 composition"}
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

[Shell 5] shows the completed Config 8 composition per Pod. The Annotations record the same common Annotations as HAMi-core Mode, with `hami.io/vgpu-mig-allocations` holding the MIG reservation added on top. The `hami.io/vgpu-mig-allocations` Annotations of the three Pods all contain the same `gpuUUID`, confirming that the `binpack` policy gathered them on the same GPU, and the `start` of `placement` is `0` and `2` for `2g.10gb` and `4` for `3g.20gb` as expected. The `hami.io/vgpu-devices-allocated` Annotation records the selected Profiles' Memory sizes `9984` and `20224` and Core values `29` and `43` instead of the requested `9000` and `19000`.

The only environment variable HAMi Device Plugin injects into the Container is `NVIDIA_VISIBLE_DEVICES`, which carries the UUID of the reserved MIG Instance so that the Container sees only that MIG Device. Although the env query includes the `CUDA_DEVICE` and `GPU_CORE` variables injected in HAMi-core Mode, only `NVIDIA_VISIBLE_DEVICES` is printed, confirming that limit environment variables such as `CUDA_DEVICE_MEMORY_LIMIT` are not injected. Since the limits in MIG Mode are enforced by the Hardware isolation of the MIG Instance rather than by a Library, neither the HAMi-core Library nor the limit environment variables are needed. `nvidia-smi -L` inside the Pod also shows only the single MIG Device matching the UUID of the environment variable.

#### 1.5.5. MIG Instance Reallocation

MIG Instances are not removed immediately when the Pod terminates and remain in the Idle state, and when a MIG Instance of the same size is reserved again at the same position, HAMi Device Plugin reuses the Idle MIG Instance instead of creating a new one. This reduces the overhead of removing and recreating MIG Instances when the same Profile is requested again, and a reused MIG Instance keeps the same MIG UUID. Every 5 seconds, HAMi Device Plugin compares the `hami.io/vgpu-mig-allocations` Annotations of running Pods with the MIG Instances it manages, and switches MIG Instances used by no Pod to the Idle state.

In contrast, HAMi Scheduler calculates MIG Instance positions only from the Annotations of Pods that have not terminated, so it regards the positions occupied by Idle MIG Instances as free space. Therefore a newly reserved position can overlap Idle MIG Instances, and in this case HAMi Device Plugin removes the overlapping MIG Instances in order of least recent use and then creates the new MIG Instance.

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

[File 9] shows one `2g.10gb` Pod and two `1g.5gb` Pods applied after deleting the `mig-2g-a` and `mig-2g-b` Pods. The `2g.10gb` Instances of the two deleted Pods remain in the Idle state at positions 0 and 2. `mig-2g-c`, created first, is reserved at position 0 and checks the case of reusing the Idle Instance remaining at the same position with the same size, and the two `1g.5gb` Pods created next overlap the Idle Instance at position 2 and check the case of reclaiming it and creating new ones. [Figure 7] shows the MIG Instance placement changing step by step during this process.

{{< figure caption="[Figure 7] MIG Instance Placement with Idle Reuse and Reclaim" src="images/mig-realloc-placement.png" width="800px" >}}

```shell {caption="[Shell 6] Reusing and reclaiming Idle MIG Instances"}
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

[Shell 6] shows the result of replacing the two `2g.10gb` Pods with `mig-2g-c` and two `1g.5gb` Pods. The `migUUID` of `mig-2g-c` is identical to the value `mig-2g-a` used in Config 8, confirming that the Idle Instance at position 0 was reused without recreation, and the two `1g.5gb` Instances are created at positions 2 and 3 with new UUIDs. The MIG Instance of the running `mig-3g` is kept intact during the transition.

The Log of HAMi Device Plugin shows this process with four kinds of Records. When the two Pods are deleted, the two `2g.10gb` Instances are not removed immediately and become Idle with `cached released MIG allocation`, and the reservation of `mig-2g-c` matches the size of the Idle Instance at position 0 and reuses it with `reused idle MIG allocation`. In contrast, the Idle Instance at position 2 overlaps the `1g.5gb` reservations and is removed with `reclaimed idle MIG allocation under placement pressure`, and the two `1g.5gb` Instances are created with `created scheduler-reserved MIG allocation`. In this way, Dynamic MIG replaces MIG Instances per Workload only at the vacated Slice positions, without cordoning the Node or recreating the MIG composition of the entire GPU.

### 1.6. GPU Health Check

```yaml {caption="[File 10] Example Node Annotation and Allocatable reflecting a failed GPU (fields other than health are omitted)", linenos=table}
apiVersion: v1
kind: Node
metadata:
  annotations:
    hami.io/node-nvidia-register: '[{"id":"GPU-52223a4f-...","health":true},{"id":"GPU-d56f5ef1-...","health":false},{"id":"GPU-38aef058-...","health":true},{"id":"GPU-255b015d-...","health":true}]'
status:
  allocatable:
    nvidia.com/gpu: "30"  # vGPUs of the unhealthy GPU are excluded (40 -> 30)
```

The result of GPU Health Check is reflected in two places. A Node in the normal state has `health` of all GPUs as `true` and `nvidia.com/gpu` of `40` in the Allocatable as in [File 2], but when one GPU is decided as failed, it changes as in [File 10]. The per-GPU state is recorded as the per-GPU `health` field in the `hami.io/node-nvidia-register` Annotation, where only the failed GPU turns `false`, and HAMi Scheduler reads this field to exclude the GPU from selection.

To kubelet, the vGPUs created from the failed GPU are reported as Unhealthy Devices and excluded from the Node's Allocatable. Since the per-Device state cannot be queried from outside, it appears in the Allocatable only as the `nvidia.com/gpu` count dropping from `40` to `30`.

#### 1.6.1. Unhealthy Decision

HAMi Device Plugin inherits the Health Check implementation of NVIDIA Device Plugin and detects GPU failures. The basis of the detection is the **Xid**, an error number that the NVIDIA Driver leaves when it detects an error on the GPU, and the cause of each error, such as an invalid Memory access or a GPU falling off the bus, is defined per number. HAMi Device Plugin subscribes to NVML Events to receive Xid occurrences, and when a Critical Error Event meaning a GPU failure occurs, it marks the GPU as `Unhealthy` to block new allocations. It also subscribes to ECC Events but does not use them for the `Unhealthy` decision.

When the Event subscription itself fails, it behaves conservatively. A GPU whose NVML Event registration fails is marked `Unhealthy` from the start because there is no way to detect its failures. Since waiting for Events takes place on one Event Set shared by all GPUs of the Node, when the waiting itself fails, the failures of no GPU can be detected anymore, and all GPUs of the Node are marked `Unhealthy`.

Not every Xid means a failure of the GPU itself. Some numbers are caused by the App's own fault, such as accessing a Memory address that is not allowed, so Xids `13` (Graphics Engine Exception), `31` (GPU Memory Page Fault), `43` (GPU Stopped Processing), `45` (Preemptive Cleanup), `68` (Video Processor Exception), and `109` (Context Switch Timeout) are considered Application errors and are ignored by default. This prevents a healthy GPU from being marked `Unhealthy` because of an App bug.

The Xids to ignore can be adjusted with environment variables. The `DP_DISABLE_HEALTHCHECKS` environment variable specifies additional Xids to ignore or disables the entire Health Check with `all`, and the `DP_ENABLE_HEALTHCHECKS` environment variable re-enables ignored Xids. Both environment variables can be specified through Helm's `devicePlugin.extraEnvs`.

#### 1.6.2. Unhealthy Recovery

No path is implemented that turns a GPU marked `Unhealthy` back to `Healthy`. Therefore, even after the GPU recovers, the HAMi Device Plugin Pod must be restarted to use the GPU again. Also, Health Check only blocks new allocations of the GPU and does not terminate Pods already using it or move them to another Node.

### 1.7. EKS Karpenter Environment Setup

Karpenter provisions a Node by comparing the Resource requests of Pending Pods with the capacity of the Instance Type, but it does not know HAMi's extended Resources such as `nvidia.com/gpumem`, so Node creation does not start only with Pods requesting them.

```yaml {caption="[File 11] Karpenter NodeOverlay for provisioning with vGPU Resources", linenos=table}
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

Karpenter's **NodeOverlay** is a feature that overlays attributes such as price or Resource capacity on the Instance Type information used for the Scheduling simulation, and [File 11] shows an example that solves the problem with it. It injects `nvidia.com/gpumem` worth 8 A100 40GB GPUs (40960 × 8 = `327680`) into the capacity of the p4d.24xlarge Instance Type, so that the Scheduling simulation accepts vGPU Resource requests and provisions the Node. The overlaid capacity is used only for the Scheduling simulation and is unrelated to the actual Node's Allocatable.

When Karpenter finds a Pending Pod, it first compares the Pod's requests with the Allocatable of existing Nodes to check whether the Pod can fit on an existing Node, and provisions a new Node only when it cannot. However, the Allocatable of an actual HAMi Node registers only `nvidia.com/gpu`, the number of vGPUs, and does not register `nvidia.com/gpumem` and `nvidia.com/gpucores`, so a Pod requesting `nvidia.com/gpumem` looks to Karpenter like a Pod that can fit on no existing Node. Therefore, whenever such a Pod becomes Pending, Karpenter always moves toward provisioning a new Node.

Thanks to this behavior, even when HAMi Scheduler rejects the placement for reasons Karpenter does not know, such as the MIG Profile combination constraints, a new Node is added and the Pod does not get stuck in the Pending state; however, more Nodes than necessary can be added even when there is actually room on the existing Nodes. In contrast, for Pods requesting only `nvidia.com/gpu`, which is visible in the Allocatable, Karpenter sees remaining vGPU slots on the existing Nodes even when HAMi Scheduler rejects the placement, so a new Node is not provisioned and the Pod can remain in the Pending state.

#### 1.7.1. MIG Mode Pre-enabling

Since Ampere GPUs such as the A100 require a GPU Reset to change MIG Mode, on a Node booted with MIG Mode disabled, HAMi Device Plugin fails to enable MIG Mode at allocation time and the MIG Instance allocation fails. Therefore, a boot Script in the Node Group's userData or included in the AMI enables MIG Mode with `nvidia-smi -mig 1` at boot time when no Process is using the GPU and reboots the Node once, so that the Node is prepared with MIG Mode enabled from the start. Since the Hopper generation can change MIG Mode without a GPU Reset, this pre-enabling is needed only for the Ampere generation.

## 2. References

* HAMi GitHub : [https://github.com/Project-HAMi/HAMi](https://github.com/Project-HAMi/HAMi)
* HAMi-core GitHub : [https://github.com/Project-HAMi/HAMi-core](https://github.com/Project-HAMi/HAMi-core)
* HAMi Dynamic MIG Guide : [https://project-hami.io/docs/userguide/nvidia-device/dynamic-mig-support](https://project-hami.io/docs/userguide/nvidia-device/dynamic-mig-support)
* HAMi Scheduling Policy : [https://project-hami.io/docs/userguide/nvidia-device/scheduling-policy](https://project-hami.io/docs/userguide/nvidia-device/scheduling-policy)
* HAMi GPU Topology Scheduling : [https://project-hami.io/docs/developers/gpu-topology-scheduling](https://project-hami.io/docs/developers/gpu-topology-scheduling)
* HAMi Configuration Guide : [https://project-hami.io/docs/userguide/configure](https://project-hami.io/docs/userguide/configure)
* Kubernetes NVIDIA Device Plugin : [https://ssup2.github.io/blog-software/en/docs/theory-analysis/kubernetes-nvidia-device-plugin/](https://ssup2.github.io/blog-software/en/docs/theory-analysis/kubernetes-nvidia-device-plugin/)
* Kubernetes HAMi Installation and vLLM Model Serving : [https://ssup2.github.io/blog-software/en/docs/record/kubernetes-hami-vllm-gpu-ubuntu-26.04/](https://ssup2.github.io/blog-software/en/docs/record/kubernetes-hami-vllm-gpu-ubuntu-26.04/)
