# kubernetes-karpenter-pod-pending-topology-spread-constraint 문서 작업 컨텍스트

Karpenter가 Topology Spread Constraint 평가시 Pod가 도달할 수 없는 NodePool의 Zone까지 Domain으로 카운트하여
Pod가 Pending에 빠지는 Issue(#2227)와, 두 번의 실패한 수정(#2639 메모리, #2671 CPU) 및 현재 진행 중인
PR #3181(작성자 본인 PR)을 분석하는 Issue 글.

## 문서 구성 및 상태

- **2026-12-15 초안 작성 (draft: true, KR만)**, 2026-12-19 구조 개편. 섹션 구성 — 1. Issue(간략) /
  2. Background (도입 파이프라인 그림, 2.1 buildDomainGroups, 2.2 TopologyDomainGroup/Insert,  2.3 ForEachDomain/Seeding, 2.4 TopologyGroup/skew) / 3. 원인 / 4. 개선 방안 (4.1 #2639, 4.2 #2671, 4.3 #3181) / 5. 참조.
- 발행시 영문본 `index.en.md` 추가 필요 (블로그 루트 CLAUDE.md 규칙).
- PR #3181은 작성 시점 리뷰 진행 중 — 머지/릴리즈되면 4.3 마지막 문장과 Timeline 그림([Figure 10]) 갱신 필요.
- 2026-12-19 PR 갱신(head 97e5b77c): 리뷰 반영 스택(4163758a) + 리뷰어(AndrewSirenko) 커밋 2개 cherry-pick —
  perf(lazy domains: ForEachDomain을 Pod당이 아니라 TopologyGroup Hash miss당 1회 실행),
  fix(Hash에 nodeFilter Requirements 값 포함). 글 4.3의 "호출 단위가 Pod" 서술과 [Figure 13] 전제가
  lazy domains 이후로는 "TopologyGroup당 1회"로 바뀌므로, 머지 확정 후 본문 갱신 필요.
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
- 2026-12-19(7차): 구조 개편 — Background 장 신설(수집/Seeding/skew 하위 절), 원인 장에 main-structure 그림
  이동, 실패한 시도와 해결 방안을 "4. 개선 방안" 하위 4.1~4.3으로 통합. 그림 내용 변경 없이 번호만 재배열
  (taint-duplication→4, domain-seeding→5, rescan→6, skew→7, main-structure→8).
- 2026-12-19(6차): 본문/그림의 "main"을 "main Branch"(그림은 main branch)로 통일. 5장에 [Figure 13]
- 2026-12-19(8차): Background를 실행 순서로 재배열 — 도입에 [Figure 3] topology-pipeline 추가, 2.1 buildDomainGroups
  / 2.2 TopologyDomainGroup·Insert / 2.3 ForEachDomain·Seeding([Code 3]으로 분리) / 2.4 TopologyGroup·skew.
  Code 1~9, Figure 1~16으로 전면 재번호.
  foreachdomain-trace(ForEachDomain 실행 추적 표 — 반복별 domain/np/seen/평가/eligible Map/f 호출,
  순회 순서는 1a→1b→1c 가정) 추가. [Code 7] eligible()/matchesAnyRequirements()와 [Figure 14]
  eligible-gates(Taint/Affinity 2관문 통과 과정) 추가, object-after→[Figure 15]. PR 그림 3장 파란 박스를
  "TopologyDomainGroup + 실제 타입" 포맷으로 통일.

## 예시 네이밍 규칙

- 모든 예시 식별자는 소문자 접두어-숫자(또는 -숫자az) 형태: NodePool `np-2az`/`np-3az`
  (Pointer `*np-2az`, nodeSelector `pool: np-2az`), Instance Type `it-1`~`it-5`(일련번호),
  Requirements `r-2`/`r-3`(소유 NodePool 숫자), Taint `t-1`/`t-2`(np-3az 가정, 일련번호).
- 재현 Terraform의 실제 NodePool 이름과 일치시키지 않음 — 2026-12-19 사용자 결정(가독성 우선).
- 범례는 1장 [Figure 1] 설명 뒤 문단에 명시되어 있음.

## 재료 출처

- [Shell 1] 로그, EKS 실측 결과(2/4 → 4/4), Benchmark 수치([Text 1]): PR #3181 본문에서 발췌 (본인이 실측한 값, 창작 아님).
  재현 Terraform: https://github.com/ssup2-playground/karpenter-topology-spread-issue_project
- [Code 1] 수집부 buildDomainGroups(), [Code 2] TopologyDomainGroup 타입, [Code 3] ForEachDomain():
  upstream main의 `topology.go`, `topologydomaingroup.go`에서 발췌 (일부 `...` 축약)
- [Code 4] 호출부: upstream main의 `topologygroup.go` NewTopologyGroup()에서 발췌 (일부 `...` 축약)
- [Code 5] PR #2639 diff, [Code 6] PR #2671 diff에서 발췌 (일부 `...` 축약)
- [Code 7], [Code 9] PR #3181의 `topologydomaingroup.go`, [Code 8] 동 PR의 `topology.go` buildDomainGroups()에서
  발췌 (주석·중복 부분 축약, head는 리뷰 반영으로 갱신됨)
- 로컬 클론: `~/workspace/git/karpenter` (브랜치 fix/topology-domain-nodepool-filtering)

## 그림

- `images/generate_figures.py`로 16장 모두 생성 (matplotlib, 블로그 PPT 그림 스타일 모사 — 흰 배경,
  단색 테두리 박스, RED/NAVY/OLIVE 팔레트). 수정시 스크립트 고치고 `python3 generate_figures.py` 재실행.
- 기존 글들의 images.pptx 수작업 방식과 다름 — 사용자가 pptx로 재작도하면 스크립트는 제거해도 됨.
- Figure 번호: 1 issue-scenario / 2 object-before / 3 topology-pipeline / 4 domain-collection /
  5 taint-duplication / 6 domain-seeding / 7 foreachdomain-rescan / 8 topologygroup-skew / 9 main-structure /
  10 timeline / 11 pr2639 / 12 pr2671 / 13 pr3181 / 14 foreachdomain-trace / 15 eligible-gates / 16 object-after.
- object-before/after는 Zone(Domain), Node, Pod 실제 Object 배치 관점의 그림 (2026-12-15 사용자 요청으로 추가).
  #3181 머지시 [Figure 10] timeline과 함께 상태 문구 갱신 대상 아님 — 배치 상태 그림이라 수치 변경 없음.
