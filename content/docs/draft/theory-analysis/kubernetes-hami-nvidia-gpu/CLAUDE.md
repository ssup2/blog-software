# kubernetes-hami-nvidia-gpu 문서 작업 컨텍스트

HAMi의 NVIDIA GPU 기능에 포커스를 두는 문서: vGPU Resource, 설정, HAMi-core 격리(Memory/SM), GPU 선택, Scheduling 정책, Dynamic MIG.
kubernetes-hami(HAMi 자체, 벤더 중립 구조) 문서의 NVIDIA 상세 글이며, 2026-10-16에 기존 kubernetes-hami 글에서 분리하면서 작성됨
(HAMi-core 격리 섹션과 vGPU Resource Table을 이 글로 이동). kubernetes-hami-dra 문서와 3부작 구성.

## 문서 구성 및 상태

- **2026-12-14 1.6 도입부에 Health 관찰 지점 [File 10] 예제 신설** (사용자 "확인 방법을 1.6.1 앞에 annotation 예제와 kubelet
  이야기로", KR/EN 동시, 미커밋): 1.6 제목 바로 아래 [File 10](장애 GPU 1장이 health:false + Allocatable 40→30, 캡션에
  "예제"와 "health 외 필드 생략" 명시 — 장애 실측이 없어 File 예제 관례로 구성, UUID는 File 2의 실측 Node 재사용) + 설명
  문단(구 1.6.2 "두 곳 반영" P5를 흡수·확장 — GPU별 상태는 Annotation, kubelet은 수치 감소로만 관찰). 1.6.2는 복구 문단만
  남아 "Unhealthy 복구"로 개칭. 기존 File 10(NodeOverlay)은 File 11로 재번호(캡션+참조 각 1곳).
  이어서 Event Set 공유 때문에 대기 실패 시 전체 GPU Unhealthy가 되는 인과도 1.6.1 문단에 보강(사용자 질문, health.go 검증).
- **2026-12-14 1.6 소제목을 Unhealthy 축으로 재명명 + 구독 실패 문단 이동** (사용자 "감지/처리 구분이 직관적이지 않다",
  KR/EN 동시, 미커밋): 1.6.1 Unhealthy 판정(감지 원리 → 구독 실패 보수 동작(P4를 P1 뒤로 이동 — Event 이야기 연속)
  → App Xid 무시 → 환경 변수) / 1.6.2 Unhealthy 반영과 복구(두 곳 반영 → 복구 없음). 두 제목이 같은 키워드(Unhealthy)로
  "만드는 조건 / 이후 결과"의 쌍이 되도록 함. EN: Unhealthy Decision / Unhealthy Reflection and Recovery(본문 용어와 일치).
- **2026-12-14 [File 2]에 status.allocatable 추가** (사용자 요청 "Allocatable에 gpu만 등록됨을 node yaml로", KR/EN 동시,
  미커밋): 블록에 `nvidia.com/gpu: "40"` (4 GPUs × deviceSplitCount 10 주석) 추가, 캡션 "…Annotation과 Allocatable"로 갱신.
  값 근거: 같은 Node(ip-10-210-73-17)의 L4 재실측 시 warmup 확인 출력 "hami registered: allocatable=40" (2026-12-12 세션,
  신규 블록/번호 없이 기존 File 2 Node yaml 발췌 확장이라 재번호 불필요). 설명 문단에 "gpumem/gpucores는 Allocatable 미등록,
  Scheduler가 Annotation 기반 관리" 2문장 추가 — 1.7.1 Karpenter 동작 설명의 근거가 1.1에서 선행 제시됨.
  같은 커밋에서 [Shell 3] port-forward 명령과 샘플링 주석 사이 빈 줄 추가(묶음 구분 규칙).
- **2026-12-14 1.6을 소제목 2개로 분리 + 문단 재배열** (사용자 "내용이 왔다갔다" 피드백, KR/EN 동시, 미커밋):
  1.6.1 GPU 장애 감지(감지 원리 → App 오류 Xid 무시(괄호로 Xid 공식 명칭 추가) → 환경 변수 → 구독 실패 보수 동작) /
  1.6.2 Unhealthy 상태 처리(두 곳 반영 — kubelet Unhealthy Device + register Annotation health:false, 소스로 검증
  server.go ListAndWatch, device.go CardNotHealth → 복구 경로 없음). 반영 문단이 감지 문단들 사이에 끼어 있던 것을 처리 쪽으로 이동.
- **2026-12-14 1.7을 소제목 2개로 분리** (사용자 제안, KR/EN 동시, 미커밋): 1.7.1 vGPU Resource 프로비저닝
  (문제 + [File 10] NodeOverlay + Karpenter 판단 2문단 — Allocatable 주제로 묶임) / 1.7.2 MIG Mode 사전 활성화
  (Ampere 문단, 선두 "또한" 제거). Karpenter 판단 문단은 사용자 이해 실패 피드백으로 2단계 판단(기존 Node 비교 → 신규
  프로비저닝) 순서로 먼저 재서술한 뒤 분리함.
- **2026-12-14 1.7에 Karpenter-HAMi 불일치 동작 2문단 추가** (사용자와 교착 가능성 논의 후 "쉽게 풀어 추가" 요청,
  KR/EN 동시, 미커밋): ① HAMi Node Allocatable에는 nvidia.com/gpu만 등록(gpumem/gpucores 없음 — step6 node dump로 실측 확인,
  HAMi#2839가 노출 요청 이슈) → gpumem 요청 Pod는 기존 Node 수용 불가 판정 → 항상 신규 Node 프로비저닝 → 파편화여도
  Pending 고착 없음, 대신 과잉 Node 가능 ② 반대로 nvidia.com/gpu만 요청하는 Pod는 Karpenter가 "자리 있음" 오판으로
  scale-up을 안 해 Pending 잔류 가능 (업스트림 미해결: kubernetes-sigs/karpenter#2030, aws#7265).
  NodeOverlay 문단과 Ampere 문단 사이에 배치.
- **2026-12-13 1.7을 NodeOverlay 중심으로 축소** (사용자 요청, KR/EN 동시, 미커밋): 도입 문단(두 가지 사전 작업) 제거,
  [Shell 7](MIG 꺼진 Node 할당 실패 실측)과 [Shell 8](userData 재부팅 실측) + 상세 문단(SetMigMode pending, Fabric Manager,
  재부팅 Loop 방지, EC2 gpu-reset 거부) 전부 삭제. Ampere MIG 활성화는 한 문단으로 — "userData나 AMI에 포함한 부팅 Script가
  nvidia-smi -mig 1 후 1회 재부팅, Hopper부터 불필요". 사용자가 "AMI에 켜놓기만"을 제안했으나 MIG Mode는 GPU Hardware 상태라
  AMI에 담기지 않고 새 Instance는 항상 꺼진 채 시작하므로(실측 확인) 재부팅 포함 서술로 설득·합의. 실측 dump는 dumps/mig
  step1/step2/step5에 보존. 본문 Shell은 1~6만 남음.
- **2026-12-13 1.6 GPU Health Check를 친절한 서술로 재작성** (사용자 "Xid 모르는 독자 기준으로", KR/EN 동시, 미커밋):
  3문단 → 5문단. ① Xid 정의를 문장으로 풀고(Driver가 남기는 오류 번호, 번호마다 원인 정의) Critical Event → Unhealthy →
  할당 차단 흐름으로 서술 ② 구독 실패 시 보수 동작을 이유와 함께 별도 문단으로 ③ App 오류 Xid 무시의 이유(정상 GPU 보호)
  추가 ④ 환경 변수 조정 분리 ⑤ 복구 경로 없음 + "종료하거나 다른 Node로 옮기지 않는다"로 확장. 사실 추가 없음(기존 검증 내용 재서술).
- **2026-12-13 [Figure 6]/[Figure 7] MIG Instance 배치도 추가** (사용자 "배치 시각화를 Figure 4 스타일로", KR/EN 동시, 미커밋):
  gen_mig_placement.py 신규 — [Figure 4] PNG에서 추출한 팔레트(2g 분홍, 3g 하늘, 1g 라벤더, Idle 회색, 제목 연두)로
  동일 스타일 생성. [Figure 6](mig-config8-placement.png) = [Shell 5] 앞, Config 8 배치 한 행(Slice index 포함).
  [Figure 7](mig-realloc-placement.png) = [Shell 6] 앞, 4단계 행(Config 8 → 삭제(Idle ×2) → 2g-c 생성(reused) →
  1g ×2 생성) + 좌측 단계 label. 각 선행 설명 문단 끝에 참조 문장 추가.
- **2026-12-13 Profile 선택 예시를 40GB 기준으로 통일** (사용자 "테스트는 40GB인데 예시만 80GB" 지적, KR/EN 동시, 미커밋):
  1.5.3 첫 문단의 A100 80GB allowlist 예시(1g.10gb 등)를 40GB(1g.5gb, 2g.10gb, 3g.20gb, 4g.20gb, 7g.40gb)로 교체 —
  8000MiB 최소 수용 = 2g.10gb, [File 7]의 preference는 "2g.20gb" → "3g.20gb"로 변경해 override 예시 유지.
  이제 1.5 전체가 실측 환경(p4d.24xlarge, A100-SXM4-40GB)과 같은 40GB 기준. 80GB 모델은 p4de.24xlarge로 별개.
- **2026-12-13 [Figure 4] A100 40GB MIG Profile 조합표 추가** (사용자 제공 images/mig-a100-profile.png, KR/EN 동시, 미커밋):
  1.5.3의 위치 제약 문단 앞에 삽입하고 설명을 2문단으로 보강 — ① 행=유효 조합, 열=Memory Slice, 시작 위치 제약(기존 내용)
  ② 큰 Profile일수록 자리가 적음(7g 전체, 4g 왼쪽 절반 고정), 남은 Slice가 시작 위치와 안 맞으면 N/A(마지막 Slice는
  1g.5gb가 위치 7에서 시작 불가라 버려짐), 결론을 "이후 Profile과 GPU 활용도를 함께 제한"으로 확장.
  기존 Dynamic MIG Allocation 그림은 [Figure 5]로 재번호(캡션 + 본문 참조 2곳).
- **2026-12-13 mig-profile-preference를 [File 7]로 이동, [File 8]/[File 9]에서 제거** (사용자 "File 7에 넣고 아래는 빼고,
  File 7 Annotation은 개조식으로", KR/EN 동시, 미커밋): [File 7]에 preference "2g.20gb"(80GB allowlist 기준) 추가,
  1.5.2의 Annotation 산문 설명을 개조식 2항목(vgpu-mode, mig-profile-preference)으로 전환, 1.5.3의 [File 7] 예시 문장을
  "1g.10gb로도 수용되지만 preference로 2g.20gb 선택"으로 갱신(preference 동작의 실예시 겸함).
  [File 8]/[File 9]와 manifests 6개에서 preference 제거 — gpumem이 이미 같은 Profile을 결정해 선택 결과 불변
  (9000→2g.10gb, 19000→3g.20gb, 4500→1g.5gb). 실측 당시 Pod에는 preference가 있었으나 [Shell 5]/[Shell 6] 출력
  (hami.io/ Annotation, env, log)에는 나타나지 않아 출력과 어긋나지 않음.
- **2026-12-13 Scheduling을 1.5.3 별도 절로 분리** (사용자 제안 "스케줄링이라는 별도 항목으로", AskUserQuestion으로 확정,
  KR/EN 동시, 미커밋): 최종 1.5 구성 = 1.5.1 vs NVIDIA Device Plugin / 1.5.2 요청 / **1.5.3 MIG Instance Scheduling**
  (Profile 선택, 위치 제약, 선택 기준 3개 개조식, 예시 — Scheduler가 "무엇을 어디에"를 정하는 로직) / **1.5.4 할당**
  ([Figure 4] 4단계 + [File 8]/[Shell 5] Config 8 실측 — 예약이 Instance로 만들어지는 파이프라인) / **1.5.5 재할당**.
  1.7 상호참조 2곳 재갱신("1.5.4와 1.5.5의", "[Shell 5]는 1.5.4, [Shell 6]은 1.5.5").
- **2026-12-13 1.5.3 위치 선택 알고리즘 문단을 개조식으로 풀어 재서술** (사용자 "두 절반 표현 어색, 풀어 설명", KR/EN 동시,
  미커밋): mig_topology.go의 migPlacementScore 순서를 따라 3기준 개조식으로 — ① 빈 영역 보존(emptyRegions 최대화)
  ② 영역 용도 구분(zoneMismatch — 영역 전체 크기 Profile은 시작 위치가 적은 reserved 영역에, A100 40GB는 뒤쪽이 3g용.
  reserved = placement 수가 적은 영역: 앞 8 vs 뒤 5) ③ 바깥쪽부터 채우기(edgeDistance — 경계에서 먼 쪽 우선).
  "두 절반" → "앞쪽 영역(0~3)/뒤쪽 영역(4~7)". 예시도 2g 2개 → 0, 2 배치 + 뒤쪽 보존으로 풀고, 4g.20gb 불가는
  "위치 제약 안에서만 보존 가능"으로 재서술 — Config 8 실측(2g 0, 2 / 3g 4)과 일치.
- **2026-12-13 [Shell 5]/[Shell 6] 재실측 — Pod별 Annotation+환경 변수, 재사용/회수 시나리오 보강** (사용자 요청
  "[Shell 2]처럼 annotation과 env를 파드별로 + mig-2g-b도 표시", "재할당은 2g-a/2g-b 삭제 → 2g-c + 1g-a/1g-b 생성으로",
  KR/EN 동시, 미커밋): alpha-kr-dev에서 전체 재실측(step6-perpod-config8, step7-perpod-realloc, GPU-a7e8ab2b 기준).
  [Shell 5] = Pod별 (vgpu-devices-allocated + vgpu-mig-allocations grep, env grep NVIDIA_VISIBLE) 3쌍 + mig-2g-b의
  nvidia-smi -L. 실측 발견: MIG Mode 주입 env는 NVIDIA_VISIBLE_DEVICES=MIG-<UUID> 하나뿐(CUDA_DEVICE_* 제한 변수 없음 —
  Hardware 격리라서. 설명 문단에 HAMi-core 대비로 서술), devices-allocated에는 Profile 값 9984/29, 20224/43이 기록(요청
  9000/19000 대신 — 1.5.2 서술의 실측 증거). [File 9] = mig-2g-c + 1g 2개 (mig-2g-c-pod.yaml manifest 신규).
  [Shell 6] = 2g-a/2g-b 삭제 → 2g-c 먼저 생성(위치 0 Idle **재사용**, migUUID MIG-3cd522be 유지 = 2g-a의 것,
  log `reused idle MIG allocation` migmgr.go:576) → 1g 2개 생성(위치 2 Idle **회수** 후 생성, `reclaimed ... under placement
  pressure`). grep 패턴에 576 추가, caption "Idle MIG Instance 재사용과 회수"로 변경. capture.sh에 env 수집과 mig-2g-c 추가.
  이어서 사용자 질문("MIG에서는 제한 env 설정 안 되나?")으로 env grep을 [Shell 2]와 같은 광역 패턴
  (`grep -E 'CUDA_DEVICE|GPU_CORE|NVIDIA_VISIBLE'`)으로 교체 — 블록 자체가 제한 변수의 부재를 보여줌. dumps로 패턴 출력 검증
  (세 Pod 모두 NVIDIA_VISIBLE_DEVICES 한 줄). MIG Pod에는 vgpu Library Mount도 없음을 pod yaml로 확인(본문에는 "HAMi-core
  Library와 제한 환경 변수가 모두 필요 없다"로 서술). Annotation도 사용자 요청으로 [Shell 2]와 동일한
  `grep 'hami.io/'` 전체 필터로 교체(Pod별 8줄 — bind-phase/bind-time/gpu-scheduler-policy/devices-allocated/to-allocate/
  mig-allocations/node/time, step6 dumps 발췌. last-applied-configuration JSON 줄은 관례대로 발췌에서 제외).
  설명 문단에 "공통 Annotation 위에 vgpu-mig-allocations 추가" 문장 보강.
  주의: 재사용을 결정적으로 만들기 위해 2g-c가 Running이 된 후 1g를 생성(동시 생성이면 1g가 위치 0 Idle과 겹칠 수 있음).
- **2026-12-13 1.5를 요청/할당/재할당 구성으로 재편** (사용자 요청 "할당/재할당 중심 + 재할당은 가능하면 재사용이 핵심",
  이후 "요청 절은 유지" 정정, KR/EN 동시, 미커밋): 최종 구성 —
  1.5.2 MIG Instance 요청 = [File 7] + 요청 의미/gpucores/preference/vgpu-mode 문단 (기존 유지).
  1.5.3 MIG Instance 할당 = Profile/위치 선택 문단 3개(구 "MIG Profile, 위치 선택" 제목 삭제, 말미 bridge 문장은 [Figure 4]
  1단계와 중복이라 제거) + [Figure 4] 할당 4단계(4단계의 Idle 재사용 문장은 재할당 절로 이동) + [File 8]/[Shell 5] Config 8 실측.
  1.5.4 MIG Instance 재할당 = Idle 수명 주기 문단을 2분할 재서술(① 재사용 핵심 — Idle 보존, 같은 위치·크기 재예약 시 재사용,
  UUID 유지, 5초 reconciler ② 회수 — Scheduler는 Idle 위치를 빈 공간으로 간주, 겹치면 LRU 순 제거) + [File 9]/[Shell 6] 전환 실측.
  1.7 상호참조 2곳 갱신("1.5.3과 1.5.4의", "[Shell 5]는 1.5.3, [Shell 6]은 1.5.4").
- **2026-12-13 [File 8]/[File 9]를 Pod별 파일로 분리 표기** (사용자 요청 "[File 5]와 같이 파일 주석 분류 + 이름 변경 + mig-2g-b도
  표시 + nodeSelector/taint 생략", KR/EN 동시, 미커밋): manifests/mig의 mig-config8.yaml, mig-config9.yaml을
  mig-2g-a/b-pod.yaml, mig-3g-pod.yaml, mig-1g-a/b-pod.yaml 5개로 분할(재현 파일에는 nodeSelector, tolerations 유지).
  본문 [File 8]은 세 Pod 전부를 `# <파일명>` 주석으로 구분해 표시하고 nodeSelector, tolerations 제거, 첫 Pod에만
  Annotation 영문 주석(vgpu-mode/preference/binpack) + gpumem 수용 Profile 주석. [File 9]도 두 Pod 표시로 동일 적용.
  [Shell 6]의 apply 명령을 `-f mig-1g-a-pod.yaml -f mig-1g-b-pod.yaml`로 갱신(해당 명령은 출력 없음 — 출력 변조 아님).
- **2026-12-13 1.5를 요청/선택/할당 3단계로 재구성** (사용자와 구성 논의 후 "MIG Instance 요청"안 확정, KR/EN 동시, 미커밋):
  1.5.2 MIG Instance 요청([File 7] + 신규 요청 의미 문장 — gpu 2 이상 = 다수 Instance, gpumem은 vGPU 단위 → vGPU마다 Profile
  선택 + 기존 gpucores/preference/vgpu-mode 문단) / 1.5.3 MIG Profile, 위치 선택(최소 수용 Profile 로직, Slice 위치 제약,
  선택 알고리즘 + vgpu-mig-allocations 기록 bridge 문장 + [File 8]/[Shell 5] Config 8 실측 이동) / 1.5.4 MIG Instance 할당
  ([Figure 4] 단계 — 1단계의 "[File 7]과 같이" 제거, Idle 수명 주기, [File 9]/[Shell 6]). 각 절이 이론+실측 쌍이 되어 1.4와
  대칭. 1.7 상호참조 "1.5.3과 1.5.4의"로 갱신.
- **2026-12-13 1.5.1 이력 문단 제거** (사용자 요청, KR/EN 동시, 미커밋): Dynamic MIG v2.5.0 도입/knownMigGeometries/
  v2.10.0 Flexible MIG 이력 문단 삭제. MIG Manager·mig-parted 병행 불가 문장만 비교 문단 끝으로 이동(운영 경고라 유지).
  1.5.3의 고립된 "Flexible MIG" 용어는 "Dynamic MIG"로 교체. 1.5 도입의 Dynamic MIG도 bold 처리(사용자 요청, 같은 날).
- **2026-12-12 1.5 도입의 Test 환경 문단 제거** (사용자 요청, KR/EN 동시, 미커밋): EKS p4d/Node Group Label/
  migProfileAllowlist 기본값 나열 문단 삭제. 1.5.2의 [File 8] 설명 첫머리에 "실측은 A100-SXM4-40GB 8장 Node에서 수행,
  프로비저닝·MIG 활성화는 1.7" 한 문장만 유지. A100 40GB allowlist 5종 나열은 본문에서 빠짐(placement 문단이 Profile별
  위치를 이미 서술).
- **2026-12-12 `#### 1.5.1. vs NVIDIA Device Plugin` 신설** (사용자 제안, KR/EN 동시, 미커밋): 1.5 도입의 4문단 중
  이력 문단(Dynamic MIG v2.5.0 → v2.10.0 Flexible, MIG Manager/mig-parted 병행 불가)과 upstream 대비 문단(정적 등록·재시작
  필요 vs Allocate 중 동적 생성, Ampere Reset 제약)을 신설 하위 절로 이동 — 도입에는 Mode 정의와 Test 환경 문단만 남음.
  기존 1.5.1/1.5.2(Profile 선택/Instance 할당) → 1.5.2/1.5.3 재번호, 상호참조 2곳(1.7의 "1.5.2와 1.5.3", "1.5.3의
  [Shell 5]와 [Shell 6]") 갱신. 관련 Q&A: HAMi의 MIG 지원 = Dynamic MIG 단일(정적 사전 파티셔닝 미사용), 절 제목은
  operatingmode 대응 위해 "MIG Mode" 유지 결정.
- **2026-12-12 HAMi-core Pod 이름 재변경** (사용자 요청, KR/EN + manifests, 미커밋): 기존 예제 네이밍(vgpu-pod, mig-pod)과
  통일 — hami-core-isolation-test → `hami-core-pod`, hami-core-priority-high/low → `hami-core-priority-high-pod`/
  `hami-core-priority-low-pod`. 본문 블록/캡션/출력(metric pod label 포함)과 manifests 파일명·name 필드 전부 치환.
  dumps/hami-core/의 실측 원본 파일은 당시 이름(isolation-test 등) 그대로 보존 — 본문 출력의 Pod 이름은 rename에 맞춘
  표기 치환임을 유의.
- **2026-12-12 MIG 절 블록 주석 추가** (사용자 요청 — MIG 전반 검토 준비, KR/EN 동시, 미커밋): [File 7](vgpu-mode 고정,
  gpu=Instance 개수, gpumem=최소 수용 Profile 선택), [File 8](annotation 3종 역할, gpumem 9000/19000의 Profile 대응),
  [File 9](gpumem 4500 → 1g.5gb), [File 10](capacity = 40960×8, 시뮬레이션 전용), [Shell 5](Pod별 예약 Profile/위치,
  Pod 안 MIG Device), [Shell 6](Config 8→9 교체, UUID 유지/1g 위치 2·3, Instance 수명 주기 로그), [Shell 7](MIG 꺼진 GPU
  할당 실패, Plugin 복원 불가), [Shell 8](부팅 시 활성화, user script 재부팅)에 영문 주석.
- **2026-12-12 가로채기 대상 CUDA 함수 개조식 추가** (사용자 질문 "전부 나열하면 너무 많나" → 카테고리안 적용, KR/EN 동시, 미커밋):
  HAMi-core main 실측 — CUDA Driver API 가로채기 278개(src/cuda/*.c CUresult 함수), NVML 244개. 전수 나열 대신 [Figure 3]
  가로채기 문단 끝에 "수백 개" 언급 + 제한 개입 3부류 개조식(Memory 할당·해제 / Memory 조회 — NVML nvmlDeviceGetMemoryInfo
  포함으로 nvidia-smi 치환의 실체 명시(src/nvml/hook.c get_current_device_memory_limit) / Kernel 실행).
- **2026-12-12 Time-slicing 문단 제거** (사용자 제안, KR/EN 동시, 미커밋): 1.4.2의 "HAMi-core가 GPU의 시간을 직접 분할하는 것은
  아니다 ..." 문단 삭제 — Time-slicing 공유는 개요 bullet과 1.4 도입이 이미 서술. 고유 정보였던 MPS 미구현만
  1.4.2 마지막 문단(vgpu-monitor Metric) 끝에 "한편 ..." 한 문장으로 유지. "직접 분할 아님/Memory 동시 상주" 뉘앙스는
  본문에서 빠짐 (근거는 2026-11-06 기록 유지).

- **2026-12-12 HAMi-core Mode 전체를 alpha-kr-dev L4 환경에서 재실측 + File 4/5 통합 + Pod 이름 변경** (사용자 요청
  "File 4·5 합치기, L4 멀티 GPU로 재테스트, Pod 이름에 Mode명", KR/EN 동시, 미커밋):
  - **환경**: alpha-kr-dev `addon-hami` (HAMi Chart, scheduler + device-plugin DS `gpu=on,hami=on`),
    Karpenter NodePool `alpha-kr-dev-gpu-l4-hami-g6-12xlarge` (g6.12xlarge, L4 24GB × 4, Label group=gpu-l4-hami/gpu=on/hami=on,
    Taint group=gpu-l4-hami, nodeconfig operatingmode hami-core). NodePool/NodeClass/NodeOverlay는 env-charts에 이미 있었으나
    ArgoCD karpenter-next-alpha-kr-dev가 OutOfSync — l4-hami 3개 리소스만 선택 Sync로 적용. **Overlay에 gpucores가 없어
    gpucores 요청 Pod 프로비저닝 불가 발견** → env-charts PR #1609(nvidia.com/gpucores: 400)로 해결(merge+sync 완료).
    부수 발견: HAMi Webhook은 gpu만 요청한 Pod에도 gpucores:100을 채움(전용 할당 의미) — warmup Pod 실측.
  - **Pod 이름**: MIG 쪽(mig-*)과 대칭으로 Mode명 prefix — hami-isolation-test → `hami-core-isolation-test`,
    hami-priority-high/low → `hami-core-priority-high/low`. manifests 파일명도 동일 변경, L4용 nodeSelector/tolerations 추가.
  - **[File 4]+[File 5] 통합**: Annotation "작성 예" File(구 File 5)을 삭제하고 [Shell 1]에 실측 `kubectl get pod -o yaml |
    grep hami.io/` 출력으로 흡수. [Shell 1] = apply → Annotation(두 vGPU가 서로 다른 UUID로 `:` 구분 기록) → env
    (LIMIT_0/_1 vGPU마다, NVIDIA_VISIBLE_DEVICES 두 UUID) → preload → `nvidia-smi -L`(물리 UUID 그대로 = 정체성 실측).
    File 재번호 6~11 → 5~10, 조사 3곳 교정.
  - **gpu: 2 실측**: [File 4] gpu 2 — Annotation/환경 변수/nvidia-smi 모두 2개 단위로 재캡처. [Shell 2] memory.total 2000×2,
    OOM `2696937472 / 2097152000`(W1212), vGPU 단위 제한 문장 추가. [Shell 3] 측정원 교체 — home Prometheus+dmon 대신
    vgpu-monitor(9394) Port-forward 직접 조회, `hami_container_device_utilization_ratio` vdevice 0=27~31/1=0.
  - **우선순위**: [File 5(구 6)]에 binpack Annotation 추가(GPU 4장이라 spread면 분산 — 같은 GPU 강제).
    **동시 생성 시 Scheduling 경합으로 서로 다른 GPU 배치 실측** → 순차 생성으로 해결, 본문에 1문장 기재.
    [Shell 4]에 같은 UUID 확인 단계 추가, 수치 L4 기준(~690/s, Blocking ~40초, 05:00:30 `2 matmul/s`).
  - dumps/hami-core/step1~5 저장. RTX 5060 Ti 홈 환경 실측은 이 재실측으로 본문에서 완전히 대체됨.
  - **[File 2]도 L4 실측으로 갱신** (사용자 요청, 같은 날): Node 회수 전에 `hami.io/node-nvidia-register` 재캡처
    (dumps/hami-core/node-register-annotation.txt) — L4 4장, devmem 23034(24GB 표기 대비), index 0 GPU는 배열 마지막에
    index 필드 생략으로 등장 → 설명의 "첫 번째 GPU처럼"을 "마지막 GPU처럼"으로 정정, UUID는 기존 관례대로 축약 표기.
    [Shell 1]의 명령 5개에도 영문 주석 추가 (사용자 요청).
  - **정체성 문단을 [Shell 1] 설명과 통합** (사용자 제안): 1.4.1 선두의 이론 문단을 제거하고 [Shell 1] 설명 뒤로 이동 —
    블록([File 4]+[Shell 1])으로 절이 시작하고, 설명 4문단(File 4 / Annotation 상태 / 주입 체인 / 정체성·배치 규칙 2문단)이
    따라오는 구성. NVIDIA_VISIBLE_DEVICES·nvidia-smi -L·Annotation의 두 UUID 실측이 정체성 서술의 증거로 직접 연결됨.
  - **본문 블록에서 nodeSelector/tolerations 제거** (사용자 요청): [File 4]/[File 5] 블록과 설명 문장에서 Node 지정 세부를
    제외 — manifests/의 재현 파일에는 유지되어 본문 블록과 차이 있음 (생략 명시도 사용자 요청으로 생략).
  - **[Shell 1] 설명을 Annotation/환경 변수 개조식으로 전환** (사용자 제안): 산문 2문단 → Annotation 4항목(allocated 형식
    `UUID,Type,Memory,Core`, to-allocate, bind-phase/time, vgpu-node/time) + 주입 문장 + 환경 변수 5항목(LIMIT_<N>,
    SM_LIMIT, SHARED_CACHE, NVIDIA_VISIBLE_DEVICES, GPU_CORE_UTILIZATION_POLICY는 주입 아닌 File 4 직접 설정 명시).
    2026-11-22에 중복으로 삭제했던 일반 Annotation 목록과 달리 실측 값 해설 중심이라 kubernetes-hami 본편과 역할이 다름.
  - **블록 주석 추가** (사용자 요청): [File 1] resources 3줄, [File 3] annotations 2줄, [File 4] env+resources 4줄에
    영문 inline 주석, [Shell 2~4]의 모든 명령 위에 동작 설명 영문 주석([Shell 1]은 기존에 완료). 배치 규칙 문단에
    "HAMi-core Mode에서는" 한정과 hami.io/gpu-scheduler-policy 언급 추가도 같은 날 반영.
- **2026-12-12 1.4 도입의 Test 환경 문장 제거** (사용자 요청, KR/EN 동시, 미커밋): "이 절의 Shell 블록은 모두 RTX 5060 Ti ...
  실측 결과이다" 문장 삭제 — 본문에는 이제 HAMi-core 실측 환경 서술이 없음 (환경 기록은 이 CLAUDE.md의 Test 수행 상태가 유일).
  1.5(MIG) 도입의 "HAMi-core Mode의 Test 환경이 아닌 별도의 환경" 문구는 선행 서술 없이도 문장이 성립해 유지.
- **2026-12-12 창작 예제의 gpu 개수를 2로 통일** (사용자 "모든 예제 gpu 2로" 요청, KR/EN 동시, 미커밋): 창작 예제 3개만 변경 —
  [File 1](기존 2), [File 3](GPU Scheduling 예제, 설명도 "vGPU 두 개"로), [File 8](MIG 예제, "MIG Instance 두 개 요청" +
  "vGPU마다 1g.10gb 선택"으로 설명 수정). **실측 연계 4개는 1 유지**: [File 4](hami-isolation-test — Shell 1~3과 File 5
  Annotation이 gpu 1 실측이고, Test Node GPU 1장이라 gpu 2는 서로 다른 물리 GPU 2개 필요로 Pending되어 재현 불가),
  [File 6](priority — 두 Pod가 같은 GPU를 공유해야 성립), [File 9]/[File 10](MIG Config 8/9 — Pod 3개 × gpu 1 조합이
  2g×2+3g 배치 실측의 전제). 사용자에게 유지 사유 보고함.
- **2026-12-11 gpu-scheduler-policy를 하위 개조식으로 + 쉼표 조합 문단 분리** (사용자 "topology-aware도 포함 + 쉼표 역할 이해 안 됨",
  KR/EN 동시, 미커밋): bullet을 정책 4종 하위 개조식(binpack/spread 기본값/mutex/topology-aware)으로 재구성하고, 쉼표 조합은
  bullet 밖 별도 문단으로 — "나열된 정책은 모두 함께 적용, binpack/spread는 정렬 정책이라 서로 조합할 이유가 없고
  mutex/topology-aware는 후보를 거르거나 우선할 조건이라 `spread,topology-aware`처럼 정렬+조건 동시 지정이 쉼표의 용도".
  예시를 `binpack,mutex`(mutex가 idle만 남겨 binpack이 모을 대상이 없어 직관 충돌)에서 `spread,topology-aware`로 교체.
  이어서 사용자 요청으로 Topology 문단을 쉼표 조합 문단에 흡수 — topology-aware 동작 정의가 하위 개조식으로 간 뒤라
  고유 정보(v2.7.0, 다수 GPU Workload 통신 성능, ENABLE_TOPOLOGY_SCORE 활성화로 점수 기록 상태여야 동작)만 한 문장으로 합침.
  최종 1.3: 도입 → [File 3] → 설명+bullet 5개(policy는 하위 4개) → 쉼표 조합+topology 전제 문단.
- **2026-12-11 1.3 구성을 "도입 → [File 3] → Annotation 목록"으로 재배치** (사용자 제안, KR/EN 동시, 미커밋): 예시 선행 구조 —
  도입 2문장(기본 동작 + Annotation 제공, A100/모으기·분산 예시) 바로 아래 [File 3], 블록 설명 문단이 "[File 3]은 ~ 나타내고 있다 +
  GPU Scheduling에 이용되는 Annotation의 역할은 다음과 같다"로 목록 도입을 겸함(블록 앞 도입 문단 금지 컨벤션 준수), bullet 5개,
  Topology 문단 순. 도입의 "다음의 Annotation을 이용하면"은 목록이 뒤로 가면서 "HAMi는 ~ Annotation을 제공하며"로 수정.
  Topology 문단은 bullet 흡수 여부 논의 끝에 별도 문단 유지(세 요소가 엮인 기능 흐름이라 목록 부적합, 사용자 동의).
- **2026-12-11 1.3 도입 문장 확장** (사용자 요청, KR/EN 동시, 미커밋): "HAMi는 ... Annotation으로 제어한다" 한 문장을
  2문장으로 — ① 기본 동작(Scheduler가 Memory/SM 수용 가능 GPU 중에서 선택 — 개요 Fit 서술과 일치) ② Annotation의 개입 방식
  (Type/UUID로 후보 제한 vs 후보 중 고르는 정책 변경 — bullet 목록의 두 부류 예고).
- **2026-12-11 gpu-scheduler-policy bullet의 mutex/조합 의미 정정** (사용자 질문 "mutex도 쉼표 조합이 의미 있나", KR/EN 동시, 미커밋):
  v2.11.0 소스 확인 — pkg/scheduler/policy/gpu_policy.go 주석 "mutex and topology-aware are filters consumed via PolicyContains
  in Fit(), not sort keys", pkg/device/nvidia/device.go:1070 `isMutex && dev.Used > 0`이면 후보 제외, pkg/util/util.go
  IsValidGPUSchedulerPolicy 주석이 "mutex,topology-aware"를 유효 예시로 명시. 반영: ① mutex 정의 "전용으로 요구" →
  "이용 중이지 않은 GPU만 할당받는"(단독 지정 시에는 Less()에서 busy-first 정렬도 수행하나 본문 미기재) ② 조합 서술을
  "binpack/spread는 정렬 기준, mutex는 Filter — 서로 다른 부류의 조합이 의미"로 구체화, 예시 `binpack,mutex`.
  정렬 체인/Filter 구분은 v2.11.0 코드 기준이며 v2.10.0 당시 동작과의 차이는 미확인.
- **2026-12-11 1.3을 Annotation 개조식 중심으로 재구성** (사용자 제안 "gpu-scheduler-policy, node-nvidia-score도 *로 목차로",
  KR/EN 동시, 미커밋): bullet 5개로 통합 — use-gputype(예시 포함), nouse-gputype, use/nouse-gpuuuid,
  `hami.io/gpu-scheduler-policy`(binpack/spread/mutex 역할 + 기본값 spread + v2.10.0 쉼표 조합 — 기존 [File 3] 설명 문단에서 흡수),
  `hami.io/node-nvidia-score`(Device Plugin이 Node에 기록, NVML GPU 쌍 연결 점수). 각 bullet에 지정/기록 주체 명시(Pod에 지정 vs
  Node에 기록). [File 3] 설명 문단은 한 문장으로 축소, Topology 문단은 점수화 세부를 bullet에 넘기고 흐름(ENABLE_TOPOLOGY_SCORE →
  기록 시작, topology-aware 지정 → NVLink 집합 우선)만 남김. spread 기본값은 Chart values.yaml 기준(기존 기록과 일치).
- **2026-12-11 GPU 선택 절을 `### 1.3. GPU Scheduling`으로 전진 배치** (사용자 제안 "1.5를 1.3으로 + Scheduling 계열 제목",
  KR/EN 동시, 미커밋): 구 1.5(GPU 선택)를 1.2(Library 전달) 뒤로 이동하고 제목을 "GPU Scheduling"으로 변경
  (사용자 안 "Scheduling 전략" 대신 본문 용어 "Device Scheduling 정책"과 맞는 중립 제목 선택). 근거: 1.4.1 장치 정체성 문단과
  1.5(MIG)의 [File 8~9]가 binpack/spread/gpu-scheduler-policy를 선참조하던 문제 해소 — 이동 후 모두 후방 참조.
  재번호: HAMi-core Mode 1.3→1.4(하위 1.4.1~1.4.3), MIG Mode 1.4→1.5(하위 1.5.1~1.5.2), 1.6/1.7 유지.
  File: 구 10(GPU 선택 예제)→3, 구 3~9→4~10, 11 유지. Shell 번호는 등장 순서 불변. 상호참조 2곳(1.5.1과 1.5.2, 1.5.2의
  [Shell 5]와 [Shell 6]) 갱신, 조사 재점검(4곳 교정). 최종 구성: 1.1 vGPU 설정 / 1.2 Library 전달 / 1.3 GPU Scheduling /
  1.4 HAMi-core Mode / 1.5 MIG Mode / 1.6 Health Check / 1.7 Karpenter.
- **2026-12-11 [File 1] gpu 2로 변경** (사용자 요청, KR/EN 동시, 미커밋): 예제의 `nvidia.com/gpu: 1` → `2`, 설명 문단을
  "vGPU 두 개 요청 + gpumem/gpucores는 Container 전체가 아니라 vGPU 하나에 적용되는 제한(각각 3000MiB, 30%)"으로 재작성
  (처음의 "합산되지 않고 동일 적용" 표현은 사용자 지적으로 적용 단위 중심으로 재수정).
  배치 규칙(서로 다른 물리 GPU에 하나씩)은 1.3.1 장치 정체성 문단 전담 유지(2026-12-08 흡수 기록) — 개요에서 중복 서술하지 않음.
- **2026-12-11 whole GPU 실측 블록 제거 + 전체 재번호** (사용자 "굳이 실험까지 보여줄 필요 있나" → 요약 유지안 적용, KR/EN 동시, 미커밋):
  1.3.1의 [File 5](hami-wholegpu-test.yaml), [Shell 2](비활성화 확인), 설명 2문단을 삭제하고 2문장 요약(주입 예외 + CUDA_DISABLE_CONTROL)만
  [File 4] 설명 뒤에 유지. Helm disableHAMiCoreForWholeGPU 설정, Scaling 1 조건, vgpu-monitor NVML Metric 세부는 본문에서 제외
  (근거는 2026-11-22 기록 유지, 실측 dump는 manifests/hami-core/hami-wholegpu-test.yaml과 함께 보관).
  재번호: File 6~12 → 5~11, Shell 3~9 → 2~8. 조사 전수 점검(은/는 8곳 자동 교정, "[Shell 6]과"→"[Shell 5]와" 1곳).
  결과: File 1~11, Shell 1~8. 2026-12-08 해체 기록의 "File 5~12, Shell 전체 번호 유지"는 이 변경으로 다시 이동됨.
- **2026-12-11 1.2 Mount bullet 3개 보강 + 용어 표기** (사용자 요청, KR/EN 동시, 미커밋): ① `/etc/ld.so.preload` bullet 풀어쓰기 —
  "Dynamic Linker가 먼저 Load할 Library 목록을 담는 파일" 정의 + 파일 내용이 `/usr/local/vgpu/libvgpu.so` 한 줄([Shell 1] 실측과 일치)이고
  첫 bullet의 Mount로 Container 같은 경로의 HAMi-core를 가리킨다는 연결 명시. ② `/usr/local/vgpu` bullet에 공유 Cache 역할
  한 문장 추가 — 모든 CUDA Process의 Memory/SM 사용량 집계 공유 + vgpu-monitor가 Host에서 읽어 Metric 노출(상세는 1.3.2
  Shared Memory Region 문단 전담). ③ `/usr/local/vgpu/libvgpu.so` bullet 풀어쓰기 — Device Plugin이 시작 시 Host에 복사해 둔
  파일이 같은 경로로 전달됨 + 읽기 전용 이유("Container 안 Code의 Library 수정 방지"는 RO Mount 사실에서의 추론, 소스 주석 근거 아님).
  ④ 본문의 "동적 링커" 3곳을 "Dynamic Linker"로 표기 변경 (EN은 기존 dynamic linker 유지).
  ⑤ `/tmp/vgpulock` bullet 풀어쓰기 — 기존 "용도는 이름 기반 서술, 소스 재확인 필요"(2026-11-06) 항목 해소: HAMi-core main 소스
  (hostpid_fallback_lock.h: `/tmp/vgpulock/hostpid` flock, "exclusive NVML PID-discovery window" 주석, hostpid_broker.h:
  broker.sock) 확인 결과 Host PID 조회(NVML에서 자기 Process 식별) 등 Node 수준 직렬화용 Lock Directory. 본문은
  "Host PID 조회처럼 Node 수준의 직렬화가 필요한 작업의 상호 배제"로 서술 — HAMi-core는 main 기준이며 v2.11.0 Image 커밋과
  미대조(기존 관례와 동일).
- **2026-12-09 Library 전달을 `### 1.2. Library 전달` 절로 분리 + [Figure 2] 신규** (사용자 제안 "Library 내용은 MIG에도 공통이니
  vGPU 설정 다음 독립 절로 + 그림 추가 + HAMi-core 절에서 그림 참조", KR/EN 동시, 미커밋):
  ① 구 1.2.1(HAMi-core 주입)의 Library 3종 목록, Bind Mount 주체 문단, Driver Library(jit-cdi) 문단, HAMi-core 전달 문단
  (vgpu-init.sh + Allocate() Mount 4종), LD_PRELOAD 비교 문단을 신설 1.2로 이동. 목록 bullet 보강 — Driver Library에
  "HAMi-core Mode와 MIG Mode 모두 같은 방식", HAMi-core에 "Library 기반 가상화를 수행하는 HAMi-core Mode에서만 전달"(구 도입
  다리 문장을 bullet로 흡수). ② [Figure 2] hami-nvidia-library-delivery.png 신규 (Claude SVG → headless Chrome 1300×720,
  소스 미보관, 사용자 pptx 재작도 가능): Container Image/Host(Driver Library, /usr/local/vgpu) → Container 3개 전달 경로,
  단계 6개 — 1 Copy on start(vgpu-init.sh), 2 Included in Image, 3 Allocate() Mounts 지정(점선), 4 Bind Mount(HAMi-core),
  5 Generate CDI(NVIDIA_VISIBLE_DEVICES, 점선), 6 Bind Mount(Driver). ③ 1.3.1(구 1.2.1)은 정체성 문단부터 시작, 첫 문장을
  "[Figure 2]의 방식으로 HAMi-core가 주입되어도 vGPU는 ..."로 재앵커. ④ 재번호: 절 1.2~1.6 → 1.3~1.7 (HAMi-core Mode 1.3,
  하위 1.3.1~1.3.3, MIG 1.4(1.4.1~1.4.2), GPU 선택 1.5, Health Check 1.6, Karpenter 1.7), Figure 2(Isolation)→3,
  3(Dynamic MIG)→4. 상호참조 3곳 갱신("1.7에서 별도로", "1.4.1과 1.4.2의 MIG Mode Test", "1.4.2의 [Shell 6]과 [Shell 7]").
  File/Shell 번호는 이동 구간에 블록이 없어 불변. 검증: KR/EN 제목 12개 동일 행, Figure 1~4 등장 순서, fence 42/캡션 29/Figure 참조 9 일치.
- **2026-12-09 1.2.1 도입에 다리 문장 추가** (사용자 "갑자기 Library 이야기가 나와 당황스러움", KR/EN 동시, 미커밋): Library 3종
  목록의 선두 문장 앞에 "HAMi-core는 Container 안에서 동작하는 Library이기 때문에, vGPU를 할당할 때 Container에 전달되어야 한다"를
  붙이고, 기존 문장은 "Container에서 CUDA App이 동작하려면 세 종류의 Library가 필요하며"로 목적을 보강. 별도 도입 문단은 만들지 않고
  목록 선두 문단에 합침(문단 분리 최소화 컨벤션). 이어서 사용자 제안으로 첫 문장을 "HAMi-core Mode는 Library 기반의 가상화 기법이기
  때문에, vGPU를 할당할 때 가상화를 수행하는 HAMi-core Library를 Container에 전달해야 한다"로 교체 — kubernetes-hami 글의 격리 계층
  분류(Library/Driver/Hardware 수준)와 정합하는 표현. 이어서 사용자 질문("3개 다 Bind Mount 아닌가?")으로 Driver Library 문단 앞에
  "Driver Library와 HAMi-core는 모두 최종적으로는 Bind Mount로 전달되며, Mount 항목을 Container 설정에 넣는 주체와 경로가 다르다"
  명시 — 근거: 2026-11-06 Test Node 실측(containerd OCI config.json에 두 종류 모두 Mount 항목, jit-cdi는 OCI 설정 수정,
  HAMi-core는 Allocate() Mounts → kubelet CRI 경로). CUDA SDK는 Mount가 아니라 Image Layer 포함이라 해당 없음.
- **2026-12-09 1.2 도입 재구성 — Test 환경 문단 제거** (사용자 제안, KR/EN 동시, 미커밋): 도입 문단과 Test 환경 문단을 한 문단으로 통합 —
  ① Mode 설명 확장: "`operatingmode`가 `hami-core`인 Node에서 동작하는 기본 Mode" + Time-slicing 공유 + Device Plugin의 HAMi-core 주입
  + Memory/SM 제한 수행 (전날 중복 제거로 짧아진 도입을 사용자 요청으로 재보강, "기본 Mode"는 Table 2 operatingmode 기본값 근거)
  ② 환경은 "이 절의 Shell 블록은 모두 RTX 5060 Ti 16GB 1장, `192.168.1.32` 단일 Server, Kubernetes v1.34.12 + HAMi 2.11.0 실측" 한
  문장으로 압축 — 출처 유지(제거하면 Shell 1~5 provenance 소실). ③ vLLM Record 글 링크는 본문 링크 최소화 규칙에 따라 본문에서 빼고
  참조 절에 추가(EN은 /en/ 경로). 1.3의 "HAMi-core Mode의 Test 환경이 아닌" 상호참조는 유효 확인.
- **2026-12-09 1.2 중복 제거 일괄 정리** (사용자 "불필요하고 중복되는 내용이 많아 보임" → 분석 7건 제시 후 "전부 고고", KR/EN 동시, 미커밋):
  ① [Table 1] priority 셀을 정의(0 높음/1 낮음/기본 1)만 남기고 Blocking 예시와 gpucores 1~99 조건 삭제 — 1.2.3이 전담
  ② 1.2 도입을 "`operatingmode`가 `hami-core`인 Node에서 동작한다" 한 문장으로 축약 — 하위 절 제목 재진술 제거
  ③ [Shell 1] 해설에서 "Device Plugin이 주입하였고" 행위 서술 제거(관찰만) — Annotation → 환경 변수 체인은 [File 4] 해설 전담
  ④ whole GPU 문단 2개 재구성 — [File 5]/[Shell 2] 해설을 앞세우고(gpumem 생략 = 전체 요청 연결) 조건·Helm 설정·NVML Metric을
  둘째 문단으로, CUDA_DISABLE_CONTROL/preload 미Mount 반복 제거. "다만 ~ 주입되지 않는다" 도입 문장은 판단 주체 문장에 흡수
  ⑤ 1.2.2 `default` bullet을 "다른 Container가 없으면 제한을 해제한다"로 축약 — vgpu-monitor 주기 판단 메커니즘은 1.2.3 문단 전담,
  1.2.3 끝의 force/disable 재언급 문장도 삭제
  ⑥ MPS 문단 삭제 — Time-slicing 문단 끝에 "HAMi Device Plugin에 구현되어 있지 않다" 한 문장으로 흡수(개요에 미제공 문장 이미 존재)
  ⑦ 1.2.2 끝 "Software Level 제한 vs MIG 격리 수준" 문장 삭제(개요 Mode bullet 대비와 중복), [Figure 2] 문단의
  "/etc/ld.so.preload에 등록되어" 재설명 제거(1.2.1 전담). 검증: KR/EN 코드 블록 21개, 캡션 28개, diff 형태 동일. (사용자 "문장이 어색해", KR/EN 동시, 미커밋): "NVIDIA Driver Library의 경우 HAMi
  Device Plugin은 기본 설정 (`deviceListStrategy: envvar`) 에서 ... 환경 변수로 할당할 GPU만 알려준다" → "NVIDIA Driver Library는
  HAMi Device Plugin이 직접 Mount를 지정하지 않고, 기본 설정인 `deviceListStrategy: envvar`에서는 `Allocate()` 응답의
  `NVIDIA_VISIBLE_DEVICES` 환경 변수에 할당할 GPU만 담아 전달한다". 괄호 삽입을 문장으로 풀고(괄호 최소화 규칙), "직접 Mount를
  지정하지 않고"로 다음 문단(HAMi-core는 Plugin이 별도 처리)과의 대비를 명시. 사실 관계 변경 없음.
- **2026-12-08 [File 2] 설명 문단을 [Table 4] 아래로 이동·병합** (사용자 요청, KR/EN 동시, 미커밋): [File 2]와 [Table 4] 사이에 있던
  "[File 2]는 ... 기록된다" 문단을 [Table 4] 아래로 내려 기존 "[File 2]의 첫 번째 GPU처럼 ..." 문단과 한 문단으로 병합 —
  블록([File 2]+[Table 4]) 연속 배치 후 설명 문단이 따라오는 구성(도입 문단 제거 컨벤션). 내용 변경 없음.
- **2026-12-08 [Table 2]에 ConfigMap 열 추가** (사용자 요청, KR/EN 동시, 미커밋): 각 설정이 들어가는 ConfigMap을 표에 명시 —
  `deviceSplitCount`/`deviceMemoryScaling`/`deviceCoreScaling`은 `hami-scheduler-device`(nvidia Section 공통) + `hami-device-plugin`
  (nodeconfig 재정의) 둘 다, `operatingmode`는 `hami-device-plugin` 전용(2026-12-06 확인: device-config nvidia Section에 없음,
  Chart values.yaml "operatingmode is per-node"). nodeconfig의 devicememoryscaling/devicecorescaling 필드는 Chart values.yaml
  nodeconfig 예시 기준. 이어서 사용자 요청으로 설명 문단에 우선순위 문장 추가 — "두 ConfigMap에 모두 존재하는 설정은 선택된 Node에서
  `nodeconfig`의 값이 우선 적용" + deviceSplitCount 10 → 2 예시 (kubernetes-hami 글 [File 3] 문단과 동일 표현·예시 값).
  이어서 사용자 지적("Allocatable 문장이 갑자기 나옴")으로 [Table 2] 문단에서 Allocatable 문장을 분리해 `deviceSplitCount` 전용
  문단을 operatingmode 문단 앞에 신설 — ① Device Plugin이 물리 GPU마다 deviceSplitCount개 Device ID를 kubelet에 등록 →
  Allocatable = 물리 개수 × deviceSplitCount ② 상한 도달 시 Memory/SM 여유와 무관하게 vGPU 배치 불가(근거: kubernetes-hami 글
  CardTimeSlicingExhausted 기록, dev.Count <= dev.Used). 문단 순서: Table 2 설명(정의 위치·우선순위·표기) → deviceSplitCount →
  operatingmode → Scaling 2종.
- **2026-12-08 [File 1] 다중 vGPU 배치 서술을 Mode 섹션으로 흡수** (사용자 제안, KR/EN 동시, 미커밋): 개요 [File 1] 문단은
  "다수 vGPU 요청 가능 + 제한은 vGPU마다 동일" 2문장으로 축소. HAMi-core 배치 규칙(서로 다른 물리 GPU에 하나씩, 정책은 선택만)은
  1.2.1 장치 정체성 문단 끝에 "따라서 ..."로 병합(규칙-원인 한 곳으로, 개요 중복 해소), MIG의 같은 GPU 배치 가능 문장은
  1.3 도입 첫 문단 끝에 병합.
- **2026-12-08 1.1 Test 환경 구축 해체 + 전체 재번호** (사용자 "중복 많음, Test 환경 구축 빼도 될 듯" → 검토 후 해체안 선택, KR/EN 동시, 미커밋):
  ① 1.1 삭제 — 환경 문단은 1.2(HAMi-core Mode) 도입으로 이동("이 절의 Shell 블록은 모두 이 환경" 범위 한정, MIG 환경 문단과 대칭),
  [File 2](hami-isolation-test)+[Shell 1]+[File 3](Pod Annotation)은 1.2.1 끝(장치 정체성 문단 뒤, whole GPU [File 5] 앞)으로 이동 —
  주입 이론 직후 실측이 붙는 배치. [File 1]/[File 2] 연속 중복(사실상 같은 요청 Pod 2개)이 해소 목적.
  ② 섹션 재번호: 1.2~1.7 → 1.1~1.6 (vGPU 설정, HAMi-core Mode(1.2.1~1.2.3), MIG Mode(1.3.1~1.3.2), GPU 선택, Health Check, EKS Karpenter).
  ③ File 번호 회전: 구 File 4(Node Annotation)→2, 구 2(isolation-test)→3, 구 3(Pod Annotation)→4. File 1, 5~12와 Shell 전체는 번호 유지.
  ④ 본문 참조 갱신: "1.1의 환경이 아닌"→"HAMi-core Mode의 Test 환경이 아닌", "1.7에서"→"1.6에서", "1.4.1과 1.4.2"→"1.3.1과 1.3.2",
  "1.4.2의 [Shell 6]"→"1.3.2의". ⑤ 1.3(MIG) 도입의 Ampere 사전 활성화 해결책 문장("미리 켜두는 것이 안전") 삭제 — 실패 가능성 서술만 남기고
  해결은 1.6 전담(사용자 선택). ⑥ 기존 조사 오류 "[Shell 8]는"→"[Shell 8]은", "[Shell 9]은"→"[Shell 9]는" 정정.
  검증: KR/EN 제목 11개, 캡션 순서, 참조 수 일치 확인. 아래 기록들의 섹션/File 번호는 당시 기준.
- **2026-12-08 1.7에 [File 12] NodeOverlay 예시 추가** (사용자 요청, KR/EN 동시, 미커밋): NodeOverlay 설명 문단을 문제(pre-block)와
  해설(post-block)로 나누고 사이에 manifest 블록 삽입. 내용은 alpha-kr-dev 실물(karpenter.sh/v1alpha1, capacity nvidia.com/gpumem
  "327680", requirements instance-type p4d.24xlarge)에서 발췌하되 이름은 내부 클러스터 접두사를 뗀 `gpu-a100-hami-capacity`로.
  재현용 사본 manifests/mig/nodeoverlay.yaml 추가(실제 적용은 env-charts karpenter node_overlay_capacity 옵션 경유라 drift 주의).
- **2026-12-08 1.3.1에 vGPU 장치 정체성 문단 추가** (사용자 요청, KR/EN 동시, 미커밋): ld.so.preload 문단 뒤에 "vGPU는 별도 가상 장치가
  아님" 문단 신설 — 부풀려진 Device ID `<UUID>-<n>`은 kubelet 할당 관리용, `NVIDIA_VISIBLE_DEVICES`에는 물리 GPU UUID가 그대로 전달,
  Container의 CUDA Device 단위 = 물리 GPU, HAMi-core는 사용량만 제한 → 같은 GPU vGPU 2개는 장치 1개로 보여 구분 불가 = 개요의
  "Container당 물리 GPU당 vGPU 1개" 규칙의 원인. 근거: Fit의 GPU당 1회 방문(2026-11-27 기록), 부풀림 ID 형식(kubernetes-hami
  CLAUDE 2026-11-22 기록), Allocate가 Annotation의 GPU UUID를 NVIDIA_VISIBLE_DEVICES로 전달.
- **2026-12-08 [File 1] 다중 vGPU 배치 문장 풀어쓰기** (사용자 "문장이 잘 이해 안 됨", KR/EN 동시, 미커밋): 압축된 한 문장을
  연결("`nvidia.com/gpu` 2 이상이면 다수 vGPU 요청 가능") → 규칙("하나의 Container는 하나의 물리 GPU에서 vGPU 최대 하나") →
  결과("항상 서로 다른 물리 GPU에 하나씩") → 정책 역할("배치 규칙은 못 바꾸고 어느 GPU 선택만 결정") 4문장으로 분해.
  사실 관계는 기존 2026-11-27 근거(Fit의 GPU당 vGPU 1개, 정책은 정렬 순서만) 그대로, 내용 변경 없음.
- **2026-12-06 [Table 2] 문단 kubernetes-hami 글과 정합화** (사용자 요청 "수정내용 기반으로 살펴봐줘", KR/EN 동시, 미커밋):
  kubernetes-hami 글에 ConfigMap 3종 구조와 nodeconfig 표기 차이를 추가한 데 맞춰 ① nodeconfig 재정의 기준 "Node 이름과 함께" →
  "Node 이름이나 Node Label과 함께"(실측 MIG 환경도 nodelabelselector 사용) ② 표기 차이 문장 추가("nvidia Section은 `deviceSplitCount`처럼
  camelCase, nodeconfig는 `devicesplitcount`처럼 소문자") ③ 문단을 operatingmode 주제 앞에서 2분할. 확인 사항: `operatingmode`는
  device-config nvidia Section에 없고 nodeconfig 전용(Chart values.yaml "operatingmode is per-node", alpha-kr-dev device-config 실측) —
  [Table 2]와 기존 서술은 이미 nodeconfig 지정으로 설명하고 있어 추가 수정 불요. 그 외(Table 4 count=deviceSplitCount, MIG 환경 문단,
  Plugin 시작 시 설정 읽기)는 kubernetes-hami 글 변경과 정합 확인.
- **2026-11-27 전용 할당 문장을 [Table 1] 아래 문단으로 재이동** (사용자 요청, KR/EN): `gpumem` 행에서 빼서 "`nvidia.com/gpu`는 … vGPU의 개수를 의미한다" 뒤에 배치.
- **2026-11-27 [File 1] 다중 vGPU 배치 문장 Mode별 한정 + gpumem-percentage 우선순위** (사용자 요청, KR/EN): 근거 v2.11.0 pkg/device/nvidia/device.go
  Fit — devices를 i 역순으로 한 번씩 방문하며 GPU당 vGPU 1개(k.Nums--), 정책은 사전 정렬 순서만 결정; MIG는 `if dev.Mode == "mig" { i++ }`로 같은 GPU
  재방문(주석 "A MIG card appears once per free slot") → 같은 GPU에 여러 MIG Instance 가능. 우선순위: Fit `Memreq > 0`이면 gpumem, 0일 때만 MemPercentagereq;
  GenerateResourceRequests — percentage 0은 미지정(101 sentinel), 둘 다 미지정이면 defaultMemory 0 → 100%.
- **2026-11-27 gpumem 생략 시 전용 할당 문장을 [Table 1] `nvidia.com/gpumem` 행으로 이동** (사용자 요청, KR/EN): [File 1] 문단에서 삭제. 조건은 Chart values.yaml `defaultMemory` 주석 기준 "gpumem과 gpumem-percentage 모두 미지정"으로 정확화.
- **2026-11-27 [Table 1] 문단 Scheduler 비교 서술 재작성** (사용자 요청, KR/EN): `nvidia.com/gpu` 의미를 먼저, "할당된 값 + 요청 값 ≤ 전체(Memory, 100%)" 기준과 16GiB/12GiB/8GiB 예시로 교체. 근거 pkg/device/nvidia/device.go Fit(CardInsufficientMemory, CardInsufficientCore).
- **2026-11-27 Karpenter 절을 `### 1.7. EKS Karpenter 환경 구성`으로 이동** (사용자 요청, KR/EN 동시): 1.4.3 블록을 1.6 뒤로 옮김.
  File 번호를 등장 순서로 재정렬 — 1.4.2 Config8 = [File 9], Config9 = [File 10], 1.5 GPU 선택 = [File 11] (기존 10/11/9 어긋남 해소, 조사 정정).
  Shell 번호(6, 7 in 1.4.2 / 8, 9 in 1.7)는 순서 유지. 참조 갱신: 1.4 도입 "1.4.3에서" → "1.7에서", 1.7 첫 문장 "앞선 1.4.1과 1.4.2의 Test" →
  "1.4.1과 1.4.2의 MIG Mode Test", [Shell 9] 문단 "앞선 [Shell 6]과 [Shell 7]" → "1.4.2의 …".
- **2026-11-24 Karpenter 내용 1.4.3으로 분리** (사용자 요청): NodeOverlay 프로비저닝 + userData MIG 활성화를 1.4 본문에서 떼어
  `#### 1.4.3. EKS Karpenter 환경 구성`으로 1.4.2 뒤에 배치(KR/EN). 1.4 도입 환경 문단은 남기고 "1.4.3에서 별도로 다룬다" pointer 추가.
  Shell 번호를 등장 순서대로 재정렬: Config8=[Shell 6], Config9=[Shell 7], 할당실패=[Shell 8], 활성화=[Shell 9] (기존 6→9·9→10 어긋남 해소).
  1.4.3 도입에 "1.4.1/1.4.2는 MIG 켜진 Node 전제" 문장으로 역방향 참조 자연스럽게 정리.
- **2026-11-24 Dynamic MIG 자동화 end-to-end 검증** (회사 Mac, KR/EN 동시): env-charts PR #1458 머지+sync 후 warmup Pod 없이 config8만
  적용 → NodeOverlay로 Karpenter가 p4d 자동 프로비저닝(gpumem 인식) → userData가 부팅 시 `nvidia-smi -mig 1` + reboot로 MIG Mode 자동 활성화
  (last reboot 2회 확인: 16:49 최초→user script enable+reboot→16:50) → 세 Pod 자동 할당 성공(GPU UUID c634460f, 위치 0/2/4). 수동 개입 0.
  본문 반영: 1.4 도입부 "placeholder Pod로 생성" → NodeOverlay 문단으로 교체, userData 문단에 EC2 reset 거부→reboot 설명 추가,
  [Shell 9](부팅 시 자동 활성화 + last reboot) 추가. dumps step5-automated. env-charts: node_overlay_capacity(node group 옵션)·mig_reboot 옵션으로 정리됨.
- **2026-11-24 Dynamic MIG 실측 2차 — MIG Instance 생성 성공** (회사 Mac, KR/EN 동시): 1.4.1에 [Shell 7](Config 8 구성),
  1.4.2에 [Shell 8](Config 9 전환) 추가, TODO 주석 제거. 실측 요지:
  - MIG Mode 활성화는 userData #1457로도 EC2에서 reset 거부(gpu-reset "In use by another client")라 pending 잔존 →
    수동 `reboot`로 적용 후 재등록(dumps step2-mig-enable-fix). 재부팅 후 MIG Mode 유지 확인.
  - Config 8: mig-2g-a/b, mig-3g가 binpack으로 같은 GPU(UUID a8f9e013)에, 위치 2g→0,2 / 3g→4 (예측 일치). 각 Pod `nvidia-smi -L`에 MIG Device 1개.
  - Config 9: mig-2g-b 삭제 → 1g×2 적용. mig-2g-a(54cc1df4)·mig-3g(d867d519) migUUID 유지(재생성 없음), 1g×2는 위치 2,3.
    device-plugin 로그 migmgr.go: created(664) → cached released=Idle(907) → reclaimed idle under placement pressure(739) → created 1g×2.
  - dumps: step3-config8, step4-config9 (migmgr-lifecycle.log 포함). [Shell 7]/[Shell 8]은 이 dump 발췌.
  - **후속 완료**: env-charts PR #1458(NodeOverlay+mig_reboot) 머지+sync 후 자동화 검증 완료 → 1.4 도입부를 NodeOverlay 방식으로 갱신,
    [Shell 9] 추가, warmup manifest 삭제 (위 2026-11-24 자동화 항목 참조).
- **2026-11-24 Dynamic MIG 실측 1차** (회사 Mac, KR/EN 동시): 1.4 도입부에 환경 문단 + Karpenter 우회 문단 + [Shell 6](실측) + 설명 2문단 추가.
  실측 확인 2건 — ① Karpenter는 `nvidia.com/gpumem`을 몰라 "no instance type has enough resources"로 프로비저닝 거부 →
  GPU Resource 없는 placeholder Pod(`manifests/mig/mig-node-warmup.yaml`)로 우회 (dumps/mig/step0-provision).
  ② MIG Mode 꺼진 Node에서 할당 시 `UnexpectedAdmissionError`("gpu 7 MIG enable is pending (current=0 pending=1)") —
  기존 1.4 Ampere 서술이 실측으로 확인됨 (dumps/mig/step1-mig-enable-pending, device plugin 로그 포함).
  해결은 Node Group userData 부팅 시점 `nvidia-smi -mig 1` (env-charts PR #1457, nodegroup `mig_enable` 플래그).
  수동 reset용 privileged Pod(mig-gpu-admin) 방식은 사용자 피드백으로 폐기(ephemeral 노드에 재현성 없음) — manifest 삭제.
  "Hopper부터 Reset 불필요" 문장은 NVIDIA MIG User Guide 기반(실측 아님). [Shell 7]/[Shell 8]은 PR 머지 후 실측 대기.
- **2026-11-23 Dynamic MIG 실측 준비** (사용자 요청, 회사 Mac에서 작성): 1.4.2 끝에 Test 설계 추가 (KR/EN 동시) — 환경 문단(EKS p4d.24xlarge,
  A100-SXM4-40GB 8장, `group=gpu-a100-hami` Node Group, nodeconfig nodelabelselector로 operatingmode mig), [File 10] mig-config8.yaml
  (2g.10gb ×2 + 3g.20gb, binpack + mig-profile-preference, A100 MIG Geometry Config 8), [File 11] mig-config9.yaml (mig-2g-b 삭제 후
  1g.5gb ×2 → Config 9 전환, Idle 2g 제거 + 기존 Instance 유지 관찰), 수집 문단. **[Shell 6]/[Shell 7]은 실측 후 작성** — KR 본문의
  TODO 주석 위치. 실측 절차와 blocker는 아래 "Dynamic MIG Test" 섹션 참조. (KR/EN): 근거 HAMi Issue #2834(즉시 제거 시 같은 Profile 재요청에 불필요한 Overhead), 병합 PR #3128
  (2026-10-10, 같은 Profile·위치 요청에 기존 Instance와 MIG UUID 재사용, Idle도 CDI 항목 유지). 미병합 PR #2910의 "~1.5s → 0ms"와 Idle TTL은 본문 미기재
  (측정 근거 없음, v2.11.0에 TTL 없음).
- **2026-11-22 MIG 위치 선택 + Idle 수명 주기** (사용자 요청, KR/EN 동시, 소스 기반·A100 실측 없음):
  1.4.1에 2문단 추가 — A100 40GB Placement 테이블(NVIDIA MIG User Guide `nvidia-smi mig -lgipp`: 1g {0..6}:1, 2g {0,2,4}:2, 3g {0,4}:4,
  4g {0}:4, 7g {0}:8)과 HAMi 위치 선택(pkg/device/nvidia/mig_topology.go migRegions/migReservedRegion/score: 두 절반, Placement가 적은 쪽을
  절반 크기 Profile용으로 예약, 작은 Profile은 다른 절반 바깥쪽부터). mig_topology_test.go TestSelectMigPlacementPacksEachHalfSeparately로
  확인: 1g×4 → 0,1,2,3 / 1g→3g→1g → 0,4,1 / 2g×3→1g → 0,2,4,6. 따라서 첫 1g/2g 이후 3g(위치 4)는 가능, 4g는 불가.
  1.4.2 4단계 정정("Pod 종료 시 회수"는 오류): plugin/migmgr.go — server.go runMigAnnotationReconciler(5s) → ReconcileActiveAllocations가
  Pod 없는 Instance를 Idle로 캐시, EnsureAllocation이 같은 위치·Slice 크기 Idle 재사용(compatibleIdleAllocationLocked), 겹치는 Idle은
  LastUsed 오래된 순 제거(reclaimBlockingIdle), Active와 겹치면 오류. Scheduler가 Idle을 빈 공간으로 보는 근거(사용자 요청으로 코드 확인):
  scheduler.go의 MigAllocationsInUse는 podManager.ListPodsInfo() Pod의 `hami.io/vgpu-mig-allocations`(mig_allocations.go 상수)로만 구성,
  종료 Pod는 onAddPod/onUpdatePod의 IsPodInTerminatedState → removePodAllocation으로 제외, 그 외 쓰기는 AddResourceUsage뿐.
  1단계에 Annotation Key 명시. [Figure 3] Annotation Key와 4번 문구(Idle 유지·재사용·필요 시 회수) 수정.
- **2026-11-22 [Figure 1]에 Node Annotation 추가** (사용자 요청): 각 Node에 `hami.io/node-nvidia-register` 박스(축약 값: id, count 10, mode)와
  HAMi Scheduler로 향하는 "Read GPU info" 점선 화살표 추가, `operatingmode` 표기를 Node 제목 옆으로 이동, 캔버스 1400×880. 본문 변경 없음
  (HAMi Scheduler bullet에 이미 Annotation 참조 서술 있음).
- **2026-11-22 operatingmode 혼용 + MIG 재시작 문단** (사용자 요청, KR/EN 동시, 소스 기반·A100 실측 없음): 1.2에 Node 단위 지정(name/nodelabelselector),
  Cluster 내 Node별 혼용 가능, Node 내 GPU별 불가, 변경 시 Plugin 재시작(Chart values.yaml nodeConfiguration 주석) 문장 추가.
  1.4 도입에 upstream(시작 시 MIG Instance를 Device로 등록 → 재구성 시 재시작) vs HAMi(rm/devices.go GetPluginDevices: 부모 GPU `<UUID>-<n>` 등록,
  plugin/util.go → migMgr.EnsureAllocation으로 Allocate 중 GI/CI 생성 후 MIG UUID 전달, CDI는 EnsureDynamicMIGDevice) 비교 + Ampere MIG Mode 사전 활성화
  (migmgr.go ensureMigModeEnabled/SetMigMode, ERROR_RESET_REQUIRED → errMigModeNeedsReset) 문단 추가. 이전 UNVERIFIED "MIG Mode 사전 활성화 필요 여부" 해소.
- **2026-11-22 남은 작업 일괄 처리** (사용자 요청 "모두 작업해줘"):
  ① 1.3.3 우선순위 실측(qwen3 replicas 0 → 1 복구): `manifests/hami-core/hami-priority-high.yaml`, `hami-priority-low.yaml`(gpumem 2000, gpucores 50, priority 0/1),
  `manifests/hami-core/matmul-rate.py`. 결과: `CUDA_TASK_PRIORITY` 주입 확인, low 단독 ~880 matmul/s(gpucores 50이지만 default 정책 Switch off로 무제한),
  high 실행 중 low는 ~45초 출력 없음(Blocking), high ~875/s(같은 priority 다른 Container 없어 제한 해제), 종료 후 low 복귀 → 소스 분석과 일치.
  [File 6], [File 7], [Shell 5] 추가, 기존 File 6, 7 → 8, 9. Shell 5의 두 명령 출력은 시각순 정렬(본문 명시).
  `force` bullet과 [File 2] 문단의 "유휴 상태" 표현을 "같은 GPU를 이용하는 다른 Container 유무"로 정정.
  ② [Figure 2] 재작도(SVG → headless Chrome 1300×760, 소스 미보관): 기존 matplotlib 초안의 오류("via LD_PRELOAD", App → CUDA Library →
  libvgpu.so 순서) 수정 — App → HAMi-core(ld.so.preload) → libcuda.so → GPU, Shared Memory Region(usage.cache)과 vgpu-monitor의 양방향
  (사용량 읽기 → Metrics, Blocking/Switch 쓰기 5초). [Figure 3] 재작도(1300×700): ① Scheduler가 최소 수용 Profile + 위치 예약 → Pod Annotation
  ② kubelet Allocate() ③ Device Plugin이 Annotation 조회 ④ NVML로 GI/CI 생성(Pod 종료 시 회수). Pod Annotation 표기는 개념 표기(실제 Key 미확인).
  두 그림 width 900px로 통일.
  ③ `index.en.md` 작성(`draft: true` 유지 — 한글본도 draft라 영문만 공개되는 것 방지). 섹션 13, Table 4, Figure 3(src/width 동일), 코드 블록 14개
  (캡션 제외 바이트 동일), 목록 33, Bold 20을 1:1로 맞춤. 자기 블로그 링크는 영문본 존재하는 글이라 `/en/` 경로 사용.
- **2026-11-22 `#### 1.3.3. 우선순위` 추가** (사용자 요청, 소스 기반, 실측 없음). 근거: HAMi v2.11.0 pkg/device/nvidia/device.go MutateAdmission
  (limits의 `nvidia.com/priority` → env `CUDA_TASK_PRIORITY`), cmd/vGPUmonitor/feedback.go Observe(5초 ticker, recent_kernel 감소 후 >0인 Container를
  GPU UUID/priority별 집계, CheckBlocking: 더 작은 priority 활성 시 recent_kernel=-1, CheckPriority: 더 작은 priority 활성 또는 같은 priority 2개 이상이면
  utilization_switch=1), HAMi-core main multiprocess_memory_limit.c(초기 priority=1, env로 덮어씀, set_env_utilization_switch: force=1, disable=2가 switch 무시),
  multiprocess_utilization_watcher.c rate_limiter(sm_limit 0 또는 ≥100이면 즉시 return → 활동 표시도 안 함, recent_kernel<0이면 sleep(1) 반복, switch 0이면
  Token 차감 없이 통과). 1.3.2 `default` bullet을 Switch 동작 기준으로 수정. HAMi-core는 main 기준(v2.11.0 Image 커밋 미대조).
- **2026-11-22 MIG Mode 하위 절 분리 + Figure 1 Mode별 Resource** (사용자 요청): 1.4를 도입(Dynamic MIG, Flexible MIG, MIG Manager 병행 불가) /
  1.4.1 MIG Profile 선택([File 6]) / 1.4.2 MIG Instance 할당([Figure 3] 4단계)으로 분리. 근거 v2.11.0(clone): pkg/device/nvidia/device.go
  AddResourceUsage(MIG는 selectMigCandidate(…, ctr.Usedmem, preference) 후 Usedmem/Usedcores를 Profile 값으로 덮어씀), Fit에서 memreq 해석 후
  CustomFilterRule(실패 시 CardMigTopologyInfeasible), mig_preference.go(`nvidia.com/mig-profile-preference`: Allowlist Profile 이름 또는 Slice 접두사,
  선호 Profile을 Memory 순 후보 앞으로 배치), Chart values.yaml migProfileAllowlist(A100 80GB: 1g.10gb, 2g.20gb, 3g.40gb, 4g.40gb, 7g.79gb),
  Scaling 2종은 mig에 미적용, deviceSplitCount 대신 MIG Instance 수가 공유 제한(values 주석). examples/nvidia/dynamic_mig_example.yaml 주석
  "gpumem 8000 → A100-80GB에서 1g.10gb" → [File 6] 예시 근거 확보(기존 '추정' 해소). 1단계의 "Memory 크기와 SM 사용률 요청" 서술은 오류라 정정,
  [Table 1] 문단과 HAMi Scheduler bullet에 MIG는 gpucores 미이용/Memory 기준 명시. 참고: `nvidia.com/mig-<profile>` Resource는 upstream
  migStrategy(mixed, 기본 none) 경로라 HAMi MIG Mode와 별개 — 본문 미기재.
  [Figure 1] HAMi Scheduler 박스를 Mode별로 분리: HAMi-core(gpu, gpumem(-percentage), gpucores) / MIG(gpu, gpumem(-percentage),
  Annotation mig-profile-preference). [Figure 3]은 아직 matplotlib 초안이라 1단계 문구 확인 필요.
- **2026-11-22 두 Mode 중심 재구성** (사용자 요청): 개요를 `operatingmode`의 HAMi-core Mode / MIG Mode 두 방식 비교 bullet로 재작성
  (16GiB 예시, Memory 크기 제한, SM 사용률 제한 bold는 HAMi-core Mode bullet로 이동), 구성 요소에 **HAMi Scheduler** 추가(NVIDIA Resource +
  node-nvidia-register 비교로 Node/GPU 선택, MIG는 Profile과 위치), [Table 1] 문단에 Scheduler의 Resource 해석 문장 추가.
  목차: 1.3 HAMi-core Mode(1.3.1 HAMi-core 주입, 1.3.2 Memory, SM 사용률 제한) / 1.4 MIG Mode(구 1.6 Dynamic MIG) / 1.5 GPU 선택 /
  1.6 GPU Health Check. File 6(GPU 선택) ↔ File 7(MIG) 번호 교환. 1.2에 `operatingmode` 역할 + `remote`는 다루지 않는다는 문장.
  [Figure 1] Claude 초안 재작도(SVG → headless Chrome 1400×820, 소스 미보관): HAMi Scheduler(NVIDIA GPU Resource 4종, Mode별 선택 기준),
  Node A `hami-core`(Pod A 4096/30, Pod B 8192/50, GPU 16GiB Memory/SM 막대, Time-slicing), Node B `mig`(Pod C 8000 → 1g.10gb,
  Pod D 30000 → 3g.40gb, A100 80GB). Pod C/D의 Profile 대응은 "최소 수용 Profile" 가정의 예시(실측 아님). 사용자가 pptx로 재작도 예정.
- **2026-11-22 HAMi 2.11.0 재실측** (사용자 허락으로 qwen3 Deployment를 replicas 0으로 내렸다가 1로 복구, 재기동 Ready 확인):
  [Shell 1] Cache 경로가 `/usr/local/vgpu/usage.cache`로 변경(2.10.0은 UUID.cache), [File 3] epoch 1795279541, [Shell 3] Memory OOM 로그
  (allocator.c:40, OOM 줄 2회, HAMi-core Cleanup Msg 출력), [Shell 4] Metric 32, `nvidia-smi dmon` 12~39%로 2.10.0의 99/0 교차 패턴이 사라져
  Token Bucket Burst 설명을 "제한값 위아래 변동, 평균은 제한값" 서술로 교체(원인은 미조사). 1.1 버전 2.11.0으로, 측정 중 다른 Workload 중지 명시.
  whole GPU 실측 추가: `manifests/hami-core/hami-wholegpu-test.yaml`(`nvidia.com/gpu: 1`만) → allocated `...,NVIDIA,16311,100:;`, `CUDA_DISABLE_CONTROL=true`,
  `CUDA_DEVICE_SM_LIMIT=100`, `/etc/ld.so.preload` 없음, `/usr/local/vgpu/libvgpu.so`는 Mount됨 → 1.3에 [File 5] + [Shell 2] 추가.
  번호 이동: File 5, 6 → 6, 7, Shell 2, 3 → 3, 4. 측정 스크립트는 남기지 않음(Shell 블록 명령과 동일, SM 측정은 부하 시작 후 40초 대기 후 샘플).
- **2026-11-22 전면 재검토** (사용자 요청: 발행된 kubernetes-hami 글과 중복 제거, NVIDIA 특화 내용 위주). 변경:
  ① 중복 삭제 — [File 3] 아래 Pod Annotation 6종 일반 설명 목록(오류 3개 포함: to-allocate가 allocated로 "옮겨짐", Record 사이 `;`,
  vgpu-time = Bind 시각)을 NVIDIA 특유 사항(키의 `vgpu`, Type `NVIDIA`, 완료 후 `;;`, `success`) 한 문단으로 교체, [Table 2] 문단의
  Allocatable 부풀림 원리, [File 4] 문단의 Scheduler 참조 설명, 1.4 binpack/spread 정의, 1.6 Health의 ListAndWatch/Annotation 두 경로 +
  ignoredByScheduler 문단, 1.3 끝 Port 31992/31993 문장 삭제.
  ② 오류 정정 — [File 1] "gpumem 생략 시 제한 없는 vGPU" → 물리 Memory 전체 요청 = 전용 할당(defaultMemory 0), `operatingmode`에
  `remote`(Lupine GPU server, Chart values.yaml:390) 추가, MPS 문단 "두 가지" 문구 수정. MiB 단위로 통일(Table 1, File 1, File 2, File 6 설명).
  ③ 명칭 — 서술의 hami-device-plugin/hami-scheduler → HAMi Device Plugin/HAMi Scheduler, Container는 `device-plugin`/`vgpu-monitor`.
  ④ 구성 — 개요의 Library 3종 + Mount 경로 + ld.so.preload 원리(구 [Shell 1] 문단)를 신설 `### 1.3. HAMi-core 주입`으로 이동,
  이후 1.4 Memory, SM 사용률 제한 / 1.5 GPU 선택 / 1.6 Dynamic MIG / 1.7 GPU Health Check. Figure/Table/File/Shell 번호는 등장 순서 그대로.
  ⑤ 추가 — 1.3 끝 whole GPU 문단: v2.11.0 nvinternal/plugin/server.go wholeGPUDisableHAMiCoreAllowed(env DISABLE_HAMI_CORE_FOR_WHOLE_GPU
  && DeviceMemoryScaling == 1 && DeviceCoreScaling == 1), isWholeGPUAllocation(모든 GPU Usedmem == 전체 MiB, Usedcores 0 또는 100) →
  ld.so.preload 대신 `CUDA_DISABLE_CONTROL=true`. Chart `devicePlugin.monitor.disableHAMiCoreForWholeGPU: true`(values.yaml:340), env는
  device-plugin, vgpu-monitor 두 Container 모두. Metric 합성은 kubernetes-hami-metrics/CLAUDE.md의 wholegpu.go 근거.
  ⑥ 재실측 시도 실패 — Test Node는 HAMi 2.11.0(Helm revision 5)이지만 qwen3 Pod가 GPU Memory 15000/16311 MiB를 점유해 2000 MiB Test Pod가
  `CardInsufficientMemory`로 Pending → Pod 삭제. qwen3는 건드리지 않음. 1.1의 "HAMi 2.10.0"과 Shell 1~3, File 3은 2026-10-18 2.10.0 실측 그대로 유지.
- **2026-11-06 Time-slicing, MPS 서술 추가** (사용자 요청): 개요와 1.3 SM 문단 뒤에 추가. MPS 미지원 근거는 HAMi v2.10.0 plugin/mps.go(빈 구현), `MpsMode` 상수 미사용, Chart에 설정 없음.
  Driver Time-slicing 위에서 동작한다는 서술은 일반 GPU 동작 기반으로 Context 전환을 직접 관측하지 않음. `website` 저장소 문서는 미확인.
- **2026-11-06 1.6 GPU Health Check 추가** (사용자 요청, 소스 기반, 장애 동작 실측 없음): 근거는 HAMi v2.10.0 rm/health.go, plugin/server.go ListAndWatch,
  rm/devices.go GetPluginDevices, plugin/register.go(30초 주기), pkg/device/nvidia/device.go Fit(CardNotHealth). 무시 Xid 목록은 upstream과 동일.
  Allocatable 제외와 실행 중 Pod 유지는 Kubernetes 일반 동작 기반, Pod 재시작 후 복구는 Health 상태가 메모리에만 있다는 점에서 추정. Test Node는 정상 상태(`health:true`, Allocatable 10)이고
  현재 Plugin 로그에 `Using XIDs` 줄이 없어 Health Check 시작 여부는 미확인. DaemonSet에 `DP_*` 환경 변수 없음.
- **2026-11-06 Library 전달 경로 추가** (사용자 요청, 소스 기반, 같은 날 Test Node에서 실측 확인): 개요 Component 목록 뒤에 Driver Library
  (NVIDIA Container Toolkit)와 HAMi-core 파일(Allocate 응답 Mount 항목) 경로 구분 추가. 근거: HAMi v2.10.0 plugin/server.go Allocate,
  daemonsetnvidia.yaml postStart, docker/vgpu-init.sh, values.yaml(gpuHookPath, libPath, deviceListStrategy). `/tmp/vgpulock`의 용도는
  이름과 Mount 설정 기반 서술로 HAMi-core 소스 재확인 필요. CDI Strategy 동작은 본문 생략.
  같은 날 사용자 피드백으로 Library 3종 목록 + 경로별 문단으로 쉽게 재작성, Driver Library는 `jit-cdi` Mode로 명시
  (Toolkit v1.20.1 internal/info/auto.go, internal/modifier/cdi.go 기반). `deviceListStrategy: cdi-*`의 CDI와는 별개.
  Test Node 실측(qwen3 Pod의 containerd Bundle config.json, /proc/<pid>/mounts): Toolkit 1.20.1, `mode = "auto"`, CDI Annotation 없음,
  legacy prestart Hook 없이 `nvidia-ctk hook` createContainer Hook 사용, Driver Library Mount와 `NVIDIA_VISIBLE_DEVICES=void` 확인 → jit-cdi와 일치.
  HAMi Mount 4종과 Image 내 libcudart도 확인. `NVIDIA_VISIBLE_DEVICES=all`은 vLLM Image의 ENV, `=void`와 `NVIDIA_CTK_LIBCUDA_DIR`은 Toolkit이 생성하는 CDI
  containerEdits. Plugin이 넘긴 GPU UUID 값이 `void`로 교체된 것은 환경 변수 위치 기반 추정. `/var/run/cdi/nvidia.yaml`은 Toolkit Package의
  `nvidia-cdi-refresh.service`(`nvidia-ctk cdi generate`) 생성물이며, jit-cdi는 소스상 메모리에서 명세를 생성하므로 이 파일을 쓰지 않음.
- **2026-10-16 이론 초안 작성** (Claude 작성, 사용자 검토 전, frontmatter `draft: true`).
  index.en.md는 초안 확정 전이라 미작성.
- **2026-10-18 Memory, SM 격리 실측 추가** (Claude): 1.1 Test 환경 구축을 신설하고 1.3(Memory, SM) 섹션에 Shell 블록 2개(2500MB OOM, matmul 중 SM 샘플링) 추가. 실측 환경은 kubernetes-hami-vllm-gpu-ubuntu-26.04 Record 글의 Cluster 재사용. `GPU_CORE_UTILIZATION_POLICY=force` 설정으로 유휴 Burst를 꺼서 vgpu-monitor Metric이 ~31%에 수렴하는 모습 확인. 호스트 nvidia-smi dmon은 Token Bucket Burst 특성으로 99/0 번갈아 나오는 것 함께 수록.
- **2026-11-01 kubernetes-hami 글과의 상호 참조 제거** (사용자 피드백): 참조 섹션의 "Kubernetes HAMi" 자기 블로그 링크 제거.
  kubernetes-hami 글에서는 중복되는 NVIDIA 세부(Pod 예제, 환경 변수 열거)가 축소된 상태이므로 양 글을 각각 독립적으로 읽는 걸 전제로 함.
- **2026-11-01 Annotation 절 해체** (사용자 피드백, kubernetes-hami 글과 동일 방침): "1.6 HAMi Annotation 정리"를 삭제하고
  사용되는 절로 분배 — Pod Annotation(Extender 기록분: to-allocate/allocated/vgpu-node/bind-phase/bind-time)은
  [File 3]으로 1.1 Test 환경(Shell 1 뒤)에 배치해 "Scheduler가 Annotation 기록 → Device Plugin이 읽어 env 주입" 체인 완성.
  [File 3]의 Pod 이름, 값은 Test Pod(hami-isolation-test) 요청(2000/30)에 맞춰 구성한 예제 (기존 1.6의 값은 qwen3 Pod 실측,
  bind-time epoch은 그 캡처 값 유지). Node Annotation(node-nvidia-register, RTX 5060 Ti 실측 JSON)은 [File 4]로 1.2 vGPU
  설정(Table 2 뒤)에 배치해 count=deviceSplitCount, mode=operatingmode 대응 명시. node-handshake는 kubernetes-hami 글 담당이라
  이 글에서 제거, node-nvidia-score, use-gputype 계열, vgpu-mode, 정책 Annotation은 1.4~1.5 기존 서술로 일원화(중복 나열 제거).
  기존 File 3/4(GPU Type 예제, MIG 예제)는 File 5/6으로 재번호.
- 1장 구성: 1. 개요(hami-device-plugin/HAMi-core, vGPU Resource Table, Pod 예제 [File 1]) / 1.1 Test 환경 구축([File 2],
  [Shell 1], Pod Annotation [File 3]) / 1.2 vGPU 설정(Table 2, Node Annotation [File 4]) /
  1.3 Memory, SM 사용률 제한(HAMi-core, 정책 환경 변수, Monitor, 실측 Shell 2종) / 1.4 GPU 선택과 Scheduling 정책(Type/UUID Annotation,
  binpack/spread/mutex, Topology-aware, [File 5]) / 1.5 Dynamic MIG(Flexible MIG 예약 방식, [File 6]).
- 사실 관계는 2026-10-16 웹 리서치(HAMi master 소스 pkg/device/nvidia/device.go, charts/hami/values.yaml, HAMi-core README,
  공식 docs, 릴리스 노트) 기반. **사실 검증 필요 목록**:
  - vGPU Resource: `nvidia.com/priority` (0 높음/1 낮음, 기본 1) — 같은 GPU에서 런타임 QoS로 동작(Scheduling 선점 아님).
    `gpucores: 100` = 전용 할당(WholeGPUUsedCores). gpumem 생략 시 defaultMemory 0 = 전체 Memory — 본문은
    "제한하지 않는 vGPU"로 서술(분리 전 글 표현 유지), 정확히는 "물리 Memory 전체 크기" — 실측으로 확인 필요.
  - 설정 위치: Cluster 공통은 `hami-scheduler-device` ConfigMap(`device-config.yaml`의 nvidia 섹션,
    deviceSplitCount 10/deviceMemoryScaling 1/deviceCoreScaling 1), Node별 재정의는 `hami-device-plugin` ConfigMap
    `config.json`의 `nodeconfig` (operatingmode: hami-core|mig 포함). 변경 후 Component 재시작 필요(본문 생략).
  - deviceMemoryScaling > 1 = virtual device memory (실험적, 물리 OOM 가능) — 공식 문서 기반.
  - HAMi-core: `GPU_CORE_UTILIZATION_POLICY` (default/force/disable), `CUDA_DISABLE_CONTROL`(본문 생략),
    공유 Cache 파일: **2026-10-31 HAMi-core 소스로 Shared Memory 구성 검증, 본문 보강** (multiprocess_memory_limit.h/.c) —
    CUDA_DEVICE_MEMORY_SHARED_CACHE(기본 /tmp/cudevshr.cache, HAMi 환경에선 CONTAINER_VGPU_MOUNT 기본 /usr/local/vgpu 하위에
    POD_UID/CONTAINER_NAME env로 경로 구성)의 파일을 open(O_CREAT) 후 mmap. shared_region_t 구조: initialized_flag(MAGIC
    19920718, 최초 Process가 초기화), process-shared sem_t, device별 limit[16]/sm_limit[16], procs[1024] Slot(pid/hostpid,
    Device별 used(context/module/data 분리)/monitorused/sm_util, seqlock). 제한값은 파일에 저장되어 변경 시 파일 삭제 필요
    (README, 본문 생략). vGPU Monitor가 Host에서 읽는 정확한 경로는 UNVERIFIED (본문은 "hostPath Volume 경로"로만 서술).
    주입 방식은 /etc/ld.so.preload로 실측 확인(2026-10-18, 아래 Test 상태). 2026-10-31 사용자 요청으로 preload 동작 원리 보강:
    [Shell 1] 문단에 LD_PRELOAD(상속 Process 한정, 환경 변수 정리 시 끊김) vs /etc/ld.so.preload(동적 링커가 모든 Process
    시작 시 읽음) 비교, [Figure 2] 문단에 동적 링커 Symbol 해석 원리(같은 이름 함수는 먼저 Load된 Library 우선 →
    libvgpu.so가 CUDA와 같은 이름 함수 정의 → 검사 후 실제 CUDA Library로 전달) 추가 — 일반 Linux 동작 기반.
  - Monitor Port: Node 31992(vGPU Monitor), Scheduler 31993. Metric 이름(Device_memory_desc_of_container 등)은 본문 생략.
  - GPU 선택 Annotation: `nvidia.com/use-gputype`/`nouse-gputype`/`use-gpuuuid`/`nouse-gpuuuid` (소스 상수 확인됨).
  - 정책: gpu-scheduler-policy 기본 spread, v2.10.0부터 조합(쉼표)과 `mutex` 추가. Topology-aware는 v2.7.0 도입,
    `ENABLE_TOPOLOGY_SCORE` 환경 변수 + `hami.io/node-nvidia-score` Annotation. NUMA(`nvidia.com/numa-bind`)는 본문 생략.
  - Dynamic MIG: v2.5.0 도입(knownMigGeometries 기반 Geometry 전환) → v2.10.0 Flexible MIG(Profile 예약 기반,
    `migProfileAllowlist`, Node Cordon 불필요, hami-device-plugin이 NVML로 GI/CI 생성, 회수). `nvidia.com/vgpu-mode` Annotation.
    `adoptExistingMIGInstances` 설정(기본 false, 본문 생략). MIG Mode(`nvidia-smi -mig 1`) 사전 활성화 필요 여부 UNVERIFIED.
    GPU Operator MIG Manager/mig-parted 병행 불가. [File 3]의 "8000MB → A100 1g.10gb" 예시는 추정에 가까움 — Profile 선택
    로직(최소 수용 Profile) 실측 확인 필요.
- Figure: hami-nvidia-architecture.png, hami-nvidia-dynamic-mig.png는 2026-10-16 matplotlib 초안,
  hami-core-isolation.png는 분리 전 kubernetes-hami 글(2026-10-09 matplotlib 초안)에서 이동 — 모두 사용자가 pptx 스타일로
  다시 그릴 예정 (파일명 유지한 채 교체). images/images.pptx는 아직 없음.

## Test 수행 상태

- Memory, SM 격리 + 우선순위: **2026-12-12 alpha-kr-dev L4 환경에서 전면 재실측** (gpu 2, 위 기록 참조) —
  재현: `aws sso login --profile alpha-sre` 후 manifests/hami-core/의 hami-core-*.yaml apply (L4 Node는 Karpenter가
  gpu-l4-hami NodePool로 자동 프로비저닝, Pod 삭제 후 Node는 자동 회수). 우선순위 Test는 low Running 후 high 생성(동시 생성 시
  다른 GPU로 분산되는 경합 있음). SM Metric은 hami-device-plugin Pod 9394 Port-forward로 조회.
- (이전) Memory, SM 격리: 완료 (2026-10-18), 2026-11-22 2.11.0 재실측 — RTX 5060 Ti 홈 환경, 본문에서는 L4 재실측으로 대체됨.
  - RTX 5060 Ti 1장 (Blackwell) 환경이라 nvidia-smi 안에서 `LD_PRELOAD` 환경 변수는 안 보였고 `/etc/ld.so.preload` 파일 주입 방식 확인. 본문도 이에 맞춰 수정.
  - `CUDA_DEVICE_MEMORY_LIMIT_0=2000m` (단위: MiB), `CUDA_DEVICE_SM_LIMIT=30` 둘 다 Container 내 환경 변수로 주입.
- 미수행:
  - use-gputype Annotation 동작 (단일 GPU Node 환경이라 Type 선택 효과 관찰 불가).
  - Dynamic MIG — RTX 5060 Ti는 MIG 미지원이라 회사 A100 환경에서 수행. **준비 완료, 실측 대기** (아래 "Dynamic MIG Test" 섹션).
  - 추가 실측 시 본문에 [Shell N] 블록을 실측 발췌로 추가하고 manifests/ 폴더에 재현 파일을 남길 것 (repo 컨벤션).

## Dynamic MIG Test — 준비 완료, 실측 대기 (2026-11-23)

- 환경: 회사 Alpha EKS Cluster `alpha-kr-dev`의 `gpu-a100-hami` Node Group (p4d.24xlarge, A100-SXM4-40GB 8장), HAMi 2.11.0, `addon-hami` namespace.
  공개 저장소라 AWS 계정/ARN은 여기 기재하지 않음 — `aws sso login --profile alpha-sre` 후 `kubectl config get-contexts | grep alpha-kr-dev`로 context 확인.
- 진행 상태 (2026-11-24): **완전 자동화 end-to-end 검증 완료.** env-charts PR #1456(MIG 전환)·#1457(userData MIG)·#1458(NodeOverlay+mig_reboot)
  모두 머지·sync됨. warmup Pod 없이 config8만 적용 → 자동 프로비저닝 → 자동 MIG 활성화(reboot) → 할당 성공까지 확인. 본문 [Shell 6~9] 모두 실측 반영.
- 재현 절차 (warmup 불필요, 최종):
  1. `export KUBE_CONTEXT=<alpha-kr-dev context>`
  2. `kubectl apply -f manifests/mig/mig-2g-a-pod.yaml -f manifests/mig/mig-2g-b-pod.yaml -f manifests/mig/mig-3g-pod.yaml` — NodeOverlay로 Karpenter가 p4d 자동 프로비저닝. 노드는 user script MIG enable+reboot로
     부팅이 평소보다 길다(최초 부팅→reboot→재부팅, ~5분). 고가 인스턴스 — Test 후 회수 확인.
  3. 세 Pod Running 후 `manifests/mig/capture.sh step3-config8` (또는 새 step 이름)
  4. `kubectl delete pod mig-2g-a mig-2g-b` → 15초 대기(5초 reconciler 주기로 Idle 전환) →
     `kubectl apply -f manifests/mig/mig-2g-c-pod.yaml` → **2g-c Running 확인 후** `kubectl apply -f manifests/mig/mig-1g-a-pod.yaml -f manifests/mig/mig-1g-b-pod.yaml`
     (순서 중요 — 2g-c가 위치 0 Idle을 재사용한 뒤 1g가 위치 2 Idle을 회수해야 재사용/회수가 모두 재현됨)
  5. `manifests/mig/capture.sh step4-config9`
  6. 정리: 모든 mig Pod delete, Karpenter 노드 회수 확인, dumps 커밋
- 검증된 사실: ① NodeOverlay(node_overlay_capacity)로 gpumem만 요청하는 Pod으로 프로비저닝됨 ② userData mig_reboot로 부팅 시 MIG Mode 자동 Enabled
  (last reboot 2회) ③ binpack으로 세 Pod 같은 GPU, 위치 2g→0,2 / 3g→4 ④ Config 9 전환 시 mig-2g-a/mig-3g migUUID 유지, Idle 2g는
  cached released→reclaimed under placement pressure로 제거 후 1g×2 생성(위치 2,3). mig_topology_test.go 예측과 일치.

## 폴더 구조

- `index.md`, `index.en.md` — 문서 본문 (둘 다 draft).
- `manifests/hami-core/` — HAMi-core Mode(1.4) 재현: hami-core-isolation-test, hami-core-priority-high/low, matmul-rate.py, hami-wholegpu-test(본문 외 보관).
- `dumps/hami-core/` — 2026-12-12 L4 재실측 수집(step1 주입, step2 Memory, step3 SM Metric, step4 priority 배치, step5 Blocking).
- `manifests/mig/` — MIG Mode(1.5) 재현: `mig-2g-a/b-pod.yaml`, `mig-3g-pod.yaml`(Config 8 조합), `mig-2g-c-pod.yaml`(재사용), `mig-1g-a/b-pod.yaml`(회수), `capture.sh`(env 수집 포함)(단계별 Log·상태 수집, `KUBE_CONTEXT` 필요), `nodeoverlay.yaml`([File 12] 사본 — 실제 적용은 env-charts 경유).
  (초기 warmup/gpu-admin manifest는 NodeOverlay·userData 자동화로 불필요해져 삭제)
- `dumps/mig/<step>/` — 단계별 수집 결과. step0-provision(Karpenter gpumem 거부), step1-mig-enable-pending(Ampere MIG pending 실측),
  step2-mig-enable-fix(수동 reset 거부·reboot 진단), step3-config8·step4-config9(MIG Instance 생성/전환), step5-automated(end-to-end 자동화),
  step6-perpod-config8·step7-perpod-realloc(2026-12-13 Pod별 annotation/env 재실측, 재사용/회수 시나리오 — 본문 [Shell 5]/[Shell 6]의 현재 출처).
- `images/` — Figure 4종, 모두 Claude SVG 초안(사용자 pptx 재작도 가능, SVG 소스 미보관). 2026-11-22 3종 교체,
  2026-12-09 hami-nvidia-library-delivery.png 추가.

## 2026-11-14 [Table 3] 추가

- 사용자 요청으로 1.2의 [File 4] 설명 문단을 [Table 3] "NVIDIA GPU의 Node Register Annotation 값"으로 대체 (kubernetes-hami 글의
  벤더 중립 [Table 3]과 짝). 근거: HAMi v2.11.0 nvinternal/plugin/register.go — count=DeviceSplitCount, devmem=MiB×DeviceMemoryScaling,
  devcore=100×DeviceCoreScaling(MIG는 100), type=NormalizeDeviceModel(`NVIDIA` 접두사), numa=sysfs, mode=operatingMode, health.
  기존 문단의 "Core 수 (`devcore`)"는 부정확(실제는 %)이라 수정됨. `index`, `numa` 0 생략(omitempty), devmem이 표기 용량보다 작은 점
  ([File 4] 16311 MiB) 한 문장 추가.
- 같은 날 kubernetes-hami 글에서 옮겨 온 내용으로 [Table 2] 설명 문단 보강 후 2문단 분할: Allocatable = 물리 GPU 개수 × `deviceSplitCount`,
  `deviceCoreScaling` > 1이면 SM 사용률 초과 할당 가능.

- 2026-11-21 kubernetes-hami 글 1.4에서 옮긴 설정을 정정하여 1.2에 [Table 3] "Pod 요청을 보정하는 vGPU 설정" 추가(기존 [Table 3] → [Table 4]).
  근거 v2.11.0 pkg/device/nvidia/device.go: MutateAdmission — runtimeClassName(spec.runtimeClassName이 nil일 때), defaultGPUNum(Memory/Core만
  요청 시 개수 보충), overwriteEnv(GPU 미요청 Container에 `NVIDIA_VISIBLE_DEVICES=none`, Pod/Container별 OverwriteEnvDecision 우선);
  GenerateResourceRequests — defaultMemory(0이면 mempnum=100 즉 전체), defaultCores. 기본값은 Test Node ConfigMap 실측(0, 0, 1, false, "").
