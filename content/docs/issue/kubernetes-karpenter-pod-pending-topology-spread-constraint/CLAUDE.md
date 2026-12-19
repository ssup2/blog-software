# kubernetes-karpenter-pod-pending-topology-spread-constraint 문서 작업 컨텍스트

Karpenter가 Topology Spread Constraint 평가시 Pod가 도달할 수 없는 NodePool의 Zone까지 Domain으로 카운트하여
Pod가 Pending에 빠지는 Issue(#2227)와, 두 번의 실패한 수정(#2639 메모리, #2671 CPU) 및 현재 진행 중인
PR #3181(작성자 본인 PR)을 분석하는 Issue 글.

## 문서 구성 및 상태

- **2026-12-15 초안 작성 (draft: true, KR만)**: 섹션 구성 — 1. Issue / 2. Karpenter의 Topology Domain 관리 /
  3. 원인 / 4. 실패한 해결 시도 (4.1 #2639 Requirements Deep Copy, 4.2 #2671 DomainSource 직렬화) /
  5. 해결 방안: PR #3181의 NodePool 단위 추적 / 6. 참조.
- 발행시 영문본 `index.en.md` 추가 필요 (블로그 루트 CLAUDE.md 규칙).
- PR #3181은 작성 시점 리뷰 진행 중 — 머지/릴리즈되면 5장 마지막 문장과 Timeline 그림([Figure 9]) 갱신 필요.
- 2026-12-19: 2장 보강 — Topology Domain 정의 문단, [Code 2] buildDomainGroups(), [Code 3] NewTopologyGroup(),
  [Figure 3] domain-collection, [Figure 4] domain-seeding, [Figure 5] topologygroup-skew, [Figure 7] taint-duplication
  추가, main 구조 한계 문단을 3개(affinity 미반영 / Insert 중복 누적 / ForEachDomain 재순회)로 분리.
  이후 번호: Code(2639→4, 2671→5, 3181→6), Figure(main-structure→6, timeline→8 ~ object-after→12).
- 2026-12-19(2차): 그림 통일 — taint-duplication을 3az 기준으로, pr2639/pr2671을 2az/3az 시나리오 기준
  (Insert x100/x150, 복사본 250개)으로 재작도, pr3181에 Pod 필터링(us-east-1c 제외) 라인 추가.
  4.1/4.2/5장 제목을 접근 방식이 드러나게 구체화.
- 2026-12-19(3차): Insert 중복/ForEachDomain 재순회 이유를 풀어쓴 문단과 [Figure 8] foreachdomain-rescan 추가.
  timeline→9 ~ object-after→13으로 재번호.
- 2026-12-19(4차): 예시 통일 — 두 NodePool 모두 Instance Type 5종(it-1~it-5) 고정, 전 그림을 이 기준으로
  재작도하고 저장 데이터를 생략 없이 raw로 표기([[]], [R2x5+R3x5] 나열). 본문 수치도 5/10/15/25 기준으로 갱신.
  기본 시나리오는 Taint가 없어 수집 그림의 raw 값은 [[]](빈 집합 접힘).
- 2026-12-19(5차): Taint 가정을 "3az에 NoSchedule Taint t-1, t-2 2개"로 세분화 (it-N과 동일한 이름 형식).
  [Figure 7]에 2az(무Taint)를 함께 그려 1a/1b는 [[]] 접힘, 1c만 [t-1,t-2] x5 누적되는 대비를 한 그림에 담음.
  [Figure 6]/[Figure 8]도 [[]]/t-1,t-2 표기로 통일. PR #2639 그림은 taints+requirements 필드를 함께 raw 표기.

## 재료 출처

- [Shell 1] 로그, EKS 실측 결과(2/4 → 4/4), Benchmark 수치([Text 1]): PR #3181 본문에서 발췌 (본인이 실측한 값, 창작 아님).
  재현 Terraform: https://github.com/ssup2-playground/karpenter-topology-spread-issue_project
- [Code 1] main 구조: upstream main의 `pkg/controllers/provisioning/scheduling/topologydomaingroup.go`
- [Code 2] 수집부: upstream main의 `pkg/controllers/provisioning/scheduling/topology.go` buildDomainGroups()에서 발췌 (일부 `...` 축약)
- [Code 3] 호출부: upstream main의 `pkg/controllers/provisioning/scheduling/topologygroup.go` NewTopologyGroup()에서 발췌 (일부 `...` 축약)
- [Code 4] PR #2639 diff, [Code 5] PR #2671 diff에서 발췌 (일부 `...` 축약)
- [Code 6] PR #3181 head(780cd430)의 `topologydomaingroup.go`에서 발췌
- 로컬 클론: `~/workspace/git/karpenter` (브랜치 fix/topology-domain-nodepool-filtering)

## 그림

- `images/generate_figures.py`로 13장 모두 생성 (matplotlib, 블로그 PPT 그림 스타일 모사 — 흰 배경,
  단색 테두리 박스, RED/NAVY/OLIVE 팔레트). 수정시 스크립트 고치고 `python3 generate_figures.py` 재실행.
- 기존 글들의 images.pptx 수작업 방식과 다름 — 사용자가 pptx로 재작도하면 스크립트는 제거해도 됨.
- Figure 번호: 1 issue-scenario / 2 object-before / 3 domain-collection / 4 domain-seeding / 5 topologygroup-skew /
  6 main-structure / 7 taint-duplication / 8 foreachdomain-rescan / 9 timeline / 10 pr2639 / 11 pr2671 /
  12 pr3181 / 13 object-after.
- object-before/after는 Zone(Domain), Node, Pod 실제 Object 배치 관점의 그림 (2026-12-15 사용자 요청으로 추가).
  #3181 머지시 [Figure 9] timeline과 함께 상태 문구 갱신 대상 아님 — 배치 상태 그림이라 수치 변경 없음.
