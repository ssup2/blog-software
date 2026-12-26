---
title: Kubernetes Karpenter Pod Pending with Topology Spread Constraint
draft: true
---

kubernetes-sigs/karpenter의 Issue #2227 분석과 해결 PR 작업 내용을 바탕으로 정리하였습니다.

## 1. Issue

{{< figure caption="[Figure 1] Topology Spread Constraint 평가시 도달 불가능한 Zone이 카운트되는 시나리오" src="images/issue-scenario.png" width="900px" >}}

**Karpenter**가 Topology Spread Constraint를 평가할때 Pod가 실제로 이용할 수 있는 NodePool의 Zone만이 아니라, Kubernetes Cluster의 모든 NodePool이 생성할 수 있는 모든 Zone을 Topology Domain으로 카운트하는 Issue가 존재한다. [Figure 1]은 Issue가 발생하는 시나리오를 나타내고 있다. `np-2az` NodePool은 2개의 Zone을, `np-3az` NodePool은 3개의 Zone을 생성할 수 있고, 두 NodePool 모두 `it-1`부터 `it-5`까지 5종의 Instance Type을 이용할 수 있으며, Pod는 `nodeSelector`를 통해서 `np-2az` NodePool만 이용할 수 있는 상태이다. 이후 등장하는 수집, 판정 예시는 모두 이 구성을 기준으로 한다.

예시의 식별자는 소문자 접두어와 숫자를 붙인 형태로 통일한다. Instance Type은 `it-1`부터 `it-5`까지의 일련번호이고, 두 NodePool의 Requirements는 소유 NodePool의 숫자를 따라 각각 `r-2`, `r-3`이며, Taint가 필요한 예시에서 `np-3az` NodePool에 가정하는 Taint는 `t-1`, `t-2`이다.

{{< figure caption="[Figure 2] Issue 발생시 Zone, Node, Pod Object 배치 상태" src="images/object-before.png" width="900px" >}}

Pod는 `us-east-1c` Zone에 배치될 수 없지만 Karpenter는 `us-east-1c`를 count 0인 Domain으로 카운트한다. Topology Spread Constraint의 skew는 가장 많이 배치된 Domain과 가장 적게 배치된 Domain의 count 차이인데, `us-east-1c`의 count가 0으로 고정되어 있기 때문에 `us-east-1a`, `us-east-1b`에 Pod가 하나씩 배치된 이후에는 어느 Zone에 배치해도 skew가 `maxSkew: 1`을 초과한다. [Figure 2]는 이때의 실제 Object 배치 상태를 나타내고 있다. `us-east-1a`, `us-east-1b`에 Node와 Pod가 하나씩 배치된 상태에서 Karpenter는 새로운 Node Provisioning을 거부하고, 남은 2개의 Pod는 Pending 상태로 남는다.

```shell {caption="[Shell 1] EKS에서 재현한 Issue 발생시 Karpenter Controller 로그"}
could not schedule pod ... unsatisfiable topology constraint for topology spread,
key=topology.kubernetes.io/zone (counts = us-east-1a: 1, us-east-1b: 1, us-east-1c: 0,
podDomains = topology.kubernetes.io/zone Exists,
nodeDomains = topology.kubernetes.io/zone In [us-east-1a us-east-1b])
```

[Shell 1]은 EKS 1.36, Karpenter v1.14.1 환경에서 [Figure 1]의 시나리오를 재현했을때 Karpenter Controller가 출력하는 로그를 나타내고 있다. 4개의 Replica 중에서 2개만 Scheduling되고, 로그의 counts에서 Pod가 도달할 수 없는 `us-east-1c`가 카운트되고 있는것을 확인할 수 있다. kube-scheduler는 `nodeAffinityPolicy: Honor` 정책에 따라서 Pod의 `nodeSelector`, NodeAffinity와 맞지 않는 Node의 Domain을 제외하고 skew를 계산하기 때문에, 동일한 Constraint를 kube-scheduler가 평가할 경우에는 발생하지 않는 Karpenter만의 동작이다.

## 2. Background

{{< figure caption="[Figure 3] Topology Spread Constraint 처리 파이프라인" src="images/topology-pipeline.png" width="900px" >}}

Karpenter의 Topology Spread Constraint 처리는 [Figure 3]의 파이프라인을 따른다. Scheduling Loop마다 `buildDomainGroups()` 함수가 전체 NodePool이 생성할 수 있는 Domain을 수집하여 TopologyDomainGroup을 만들고, Pod의 Constraint마다 `NewTopologyGroup()` 함수가 `ForEachDomain()` 함수로 Domain을 필터링하여 TopologyGroup에 count 0으로 seed한다. 이후 Pod 배치에 따라 TopologyGroup의 count가 갱신되며 skew 계산에 이용된다. 아래 절들은 이 순서대로 각 단계를 설명한다.

### 2.1. buildDomainGroups() 함수와 Domain 수집

**Topology Domain**은 Topology Spread Constraint가 Pod 수를 세는 단위이며, Topology Key로 지정한 Node Label이 가질 수 있는 값 하나가 Domain 하나에 해당한다. [Figure 1]의 Constraint처럼 Topology Key가 `topology.kubernetes.io/zone`이면 `us-east-1a` 같은 Zone 이름 각각이, `kubernetes.io/hostname`이면 Node 이름 각각이 Domain이 된다. kube-scheduler는 이미 존재하는 Node의 Label 값에서 Domain을 얻지만, Karpenter는 Node가 아직 없는 상태에서 Node Provisioning 여부를 결정해야 하기 때문에 앞으로 생성될 수 있는 Domain을 미리 계산해야 하며, 이를 위해서 Scheduling Loop마다 `buildDomainGroups()` 함수에서 모든 NodePool과 Instance Type의 Requirements를 순회하며 Topology Key별로 생성 가능한 Domain을 수집하여 **TopologyDomainGroup**을 구성한다.

```go {caption="[Code 1] Upstream main Branch의 buildDomainGroups() 함수"}
func buildDomainGroups(nodePools []*v1.NodePool, instanceTypes map[string][]*cloudprovider.InstanceType) map[string]TopologyDomainGroup {
	...
	domainGroups := map[string]TopologyDomainGroup{}
	for npName, its := range instanceTypes { // npName: string, NodePool name ("np-2az") / its: []*cloudprovider.InstanceType, instance types the NodePool can use (it-1 ~ it-5)
		np := nodePoolIndex[npName]
		for _, it := range its { // it: *cloudprovider.InstanceType, one instance type (it-1)
			// We need to intersect the instance type requirements with the current nodePool requirements.  This
			// ensures that something like zones from an instance type don't expand the universe of valid domains.
			requirements := scheduling.NewNodeSelectorRequirementsWithMinValues(np.Spec.Template.Spec.Requirements...)
			requirements.Add(scheduling.NewLabelRequirements(np.Spec.Template.Labels).Values()...)
			requirements.Add(it.Requirements.Values()...)

			for topologyKey, requirement := range requirements { // topologyKey: string, label key ("topology.kubernetes.io/zone") / requirement: *scheduling.Requirement, values the key can take
				if _, ok := domainGroups[topologyKey]; !ok {
					domainGroups[topologyKey] = NewTopologyDomainGroup()
				}
				for _, domain := range requirement.Values() { // domain: string, one domain ("us-east-1a")
					domainGroups[topologyKey].Insert(domain, np.Spec.Template.Spec.Taints...)
				}
			}
		}
		...
	}
	return domainGroups
}
```

[Code 1]은 TopologyDomainGroup을 구성하는 `buildDomainGroups()` 함수를 나타내고 있으며, 지면 관계상 NodePool Index 생성 부분과 Instance Type 없이 NodePool의 Requirements만으로 Domain을 수집하는 뒷부분은 `...`으로 축약하였다. NodePool과 Instance Type의 조합마다 NodePool의 Requirements, Label에 Instance Type의 Requirements를 교집합으로 겹쳐서 해당 조합이 실제로 생성할 수 있는 Domain을 구하고, Topology Key별로 `Insert()` 함수를 호출하여 Domain과 NodePool의 Taint를 등록한다.

이 수집 과정의 어디에도 Pod가 등장하지 않는다는 점이 중요하다. TopologyDomainGroup은 특정 Pod의 도달 가능성과 무관하게 Kubernetes Cluster의 전체 NodePool이 만들 수 있는 Domain의 합집합이 되고, Pod 관점의 필터링은 전적으로 이후의 `ForEachDomain()` 함수에 맡겨진다.

### 2.2. TopologyDomainGroup과 Insert() 함수

```go {caption="[Code 2] Upstream main Branch의 TopologyDomainGroup"}
// TopologyDomainGroup tracks the domains for a single topology. Additionally, it tracks the taints associated with
// each of these domains. This enables us to determine which domains should be considered by a pod if its
// NodeTaintPolicy is honor.
type TopologyDomainGroup map[string][][]v1.Taint
```

[Code 2]는 `buildDomainGroups()` 함수가 채우는 Upstream main Branch의 TopologyDomainGroup을 나타내고 있다. Domain을 Key로 두고 해당 Domain을 생성할 수 있는 NodePool들의 Taint 집합만 Value로 추적하는 구조이다.

{{< figure caption="[Figure 4] NodePool별 Taint 집합이 TopologyDomainGroup으로 수집된 결과" src="images/domain-collection.png" width="900px" >}}

[Figure 4]는 [Figure 1]의 시나리오가 TopologyDomainGroup으로 수집된 결과를 나타내고 있다. `Insert()` 함수는 NodePool, Instance Type, Zone의 조합마다 호출되어 `np-2az` NodePool이 10번, `np-3az` NodePool이 15번 호출하며, Pod가 이용할 수 없는 `np-3az` NodePool만 생성할 수 있는 `us-east-1c`도 Map의 Key로 등록된다. 두 NodePool 모두 Taint가 없기 때문에 각 Domain의 값에는 빈 Taint 집합 하나만 `[[]]` 형태로 저장된다.

{{< figure caption="[Figure 5] Insert() 함수의 동일 Taint 집합 중복 누적" src="images/taint-duplication.png" width="900px" >}}

성능 측면의 비효율도 존재한다. main Branch의 `Insert()` 함수는 전달받은 Taint 집합이 이미 등록된 집합과 동일한지 검사하지 않고 그대로 append하기 때문에, NodePool과 Instance Type의 조합마다 호출되면서 동일한 Taint 집합이 중복으로 누적된다. [Figure 5]는 `np-3az` NodePool이 Scheduling을 금지하는 두 개의 Taint `t-1`, `t-2`를 가진다고 가정했을때의 누적 결과를 나타내고 있다. `np-3az` NodePool만 생성할 수 있는 `us-east-1c`에는 정보로서는 하나면 충분한 Taint 집합 `[t-1, t-2]`가 Instance Type 수만큼 5번 쌓인다. 반면 `us-east-1a`, `us-east-1b`는 Taint가 없는 `np-2az` NodePool도 생성할 수 있어서 목록이 빈 Taint 집합 하나로 접히고 이후의 누적을 건너뛰는데, 이 빈 집합 특수 처리가 main Branch에 구현된 유일한 중복 방어이다.

`Insert()` 함수가 같은 Taint 집합을 5번 전달받는 이유는 호출의 목적이 Taint 등록이 아니라 Domain 발견에 있기 때문이다. 생성 가능한 Zone은 Instance Type마다 다를 수 있으므로 `buildDomainGroups()` 함수는 Instance Type마다 Requirements 교집합을 다시 계산하는데, 5번의 교집합 결과가 모두 `us-east-1c`를 포함하면 `Insert("us-east-1c", [t-1, t-2])` 호출도 5번 발생한다. Taint는 Instance Type과 무관한 NodePool 수준의 속성이라서 이 5번의 호출에는 매번 같은 Taint 집합이 실려 온다.

`Insert()` 함수가 이 반복을 걸러내지 못하는 이유는 전달받는 정보가 Domain과 Taint뿐이라서 호출 주체가 같은 NodePool인지 알 수 없고, Slice인 Taint 집합의 동일 여부를 원소 단위로 비교하는 비용도 호출 횟수만큼 발생하기 때문이다. main Branch는 이 비교를 포기하고 그대로 append하는 쪽을 선택했고, 결국 첫 호출만 새로운 정보를 더하며 나머지 4번은 같은 사실의 반복으로 쌓인다.

### 2.3. ForEachDomain() 함수와 Domain Seeding

```go {caption="[Code 3] Upstream main Branch의 ForEachDomain() 함수"}
// ForEachDomain calls f on each domain tracked by the topology group. If the taintHonorPolicy is honor, only domains
// available on nodes tolerated by the provided pod will be included.
func (t TopologyDomainGroup) ForEachDomain(pod *v1.Pod, taintHonorPolicy v1.NodeInclusionPolicy, f func(domain string)) {
	for domain, taintGroups := range t { // domain: string, zone name ("us-east-1c") / taintGroups: [][]v1.Taint, list of taint sets ([[t-1,t-2], ...])
		if taintHonorPolicy == v1.NodeInclusionPolicyIgnore {
			f(domain)
			continue
		}
		for _, taints := range taintGroups { // taints: []v1.Taint, one taint set ([t-1, t-2])
			if err := scheduling.Taints(taints).ToleratesPod(pod); err == nil {
				f(domain)
				break
			}
		}
	}
}
```

[Code 3]의 `ForEachDomain()` 함수는 Pod의 skew 계산에 포함할 Domain을 판정하는 함수이며, 판정 결과를 반환값으로 돌려주는 대신 포함 판정을 통과한 Domain마다 인자로 받은 Callback 함수 `f`를 호출한다. Pod의 `nodeTaintsPolicy`가 `Ignore`면 모든 Domain에 대해서 `f`를 호출하고, `Honor`면 해당 Domain에 쌓인 Taint 집합 중에서 Pod가 Tolerate할 수 있는 집합이 하나라도 존재하는 Domain에 대해서만 `f`를 호출한다. 판정 기준이 Taint뿐이므로 Pod의 `nodeSelector`, NodeAffinity는 판정에 이용되지 않는다.

```go {caption="[Code 4] ForEachDomain() 함수의 호출부인 NewTopologyGroup() 함수"}
func NewTopologyGroup(topologyType TopologyType, topologyKey string, pod *corev1.Pod, ...,
	taintPolicy *corev1.NodeInclusionPolicy, affinityPolicy *corev1.NodeInclusionPolicy,
	domainGroup TopologyDomainGroup) *TopologyGroup {
	var nodeFilter TopologyNodeFilter
	if topologyType == TopologyTypeSpread {
		...
		nodeFilter = MakeTopologyNodeFilter(pod, nodeTaintsPolicy, nodeAffinityPolicy)
	}
	...
	domains := map[string]int32{}
	emptyDomains := sets.New[string]()
	domainGroup.ForEachDomain(pod, nodeFilter.TaintPolicy, func(domain string) {
		domains[domain] = 0
		emptyDomains.Insert(domain)
	})

	return &TopologyGroup{
		...
		domains:      domains,
		emptyDomains: emptyDomains,
		...
	}
}
```

[Code 4]는 `ForEachDomain()` 함수의 유일한 호출부인 `NewTopologyGroup()` 함수를 나타내고 있으며, 지면 관계상 일부 인자와 필드는 `...`으로 축약하였다. `NewTopologyGroup()` 함수는 Pod의 Topology Spread Constraint마다 Domain별 Pod 수를 추적하는 **TopologyGroup**을 생성하는 함수이며, `f` 자리에는 전달받은 Domain을 `domains` Map에 count 0으로 등록하는 익명 함수를 전달한다. 즉 `ForEachDomain()` 함수의 판정을 통과한 Domain은 Pod가 하나도 배치되지 않은 count 0 상태로 TopologyGroup에 seed되고, 이후 Pod가 배치될때마다 count가 증가하며, skew는 이 Map 안의 maximum count와 minimum count의 차이로 계산된다.

주목할 부분은 Constraint의 `nodeTaintsPolicy`, `nodeAffinityPolicy`가 모두 `nodeFilter`에 담기지만 `ForEachDomain()` 함수에는 `nodeFilter.TaintPolicy`만 전달된다는 점이다. `nodeAffinityPolicy`를 포함한 `nodeFilter`는 이미 존재하는 Node 위의 Pod를 집계할때 이용될 뿐, 어떤 Domain을 count 0으로 seed할지 결정하는 이 단계에는 반영되지 않는다.

{{< figure caption="[Figure 6] ForEachDomain() 함수와 Callback을 통한 Domain Seeding 과정" src="images/domain-seeding.png" width="900px" >}}

[Figure 6]은 [Figure 1]의 시나리오에서 Domain이 seed되는 과정을 나타내고 있다. 두 NodePool 모두 Taint가 없어서 모든 Domain의 값이 빈 Taint 집합뿐이고, 빈 집합은 모든 Pod가 Tolerate하므로 세 Domain 전부 판정을 통과한다. 그래서 Pod가 `nodeSelector` 때문에 도달할 수 없는 `us-east-1c`에 대해서도 `f`가 호출되어 count 0으로 등록된다.

{{< figure caption="[Figure 7] ForEachDomain() 함수의 적격/부적격 판정 비용 차이" src="images/foreachdomain-rescan.png" width="900px" >}}

[Figure 7]은 `[t-1, t-2]`가 5번 쌓인 `us-east-1c`를 두 종류의 Pod가 판정하는 과정을 나타내고 있다. `nodeTaintsPolicy: Honor` 판정에서 적격 결론은 Pod가 Tolerate하는 집합이 하나라도 존재함을 확인하면 되므로, `t-1`, `t-2`를 모두 Tolerate하는 Pod는 첫번째 원소에서 검사에 성공하고 즉시 순회를 중단한다. 반면 부적격 결론은 목록의 모든 집합에 대한 실패를 확인해야만 내릴 수 있으므로, 그렇지 못한 Pod는 `us-east-1c` 하나를 제외하기 위해서 동일한 검사를 5번 실패해야 한다.

한 번 실패한 집합의 나머지 복사본을 건너뛰는 것도 불가능하다. 목록의 두번째 원소는 첫번째 원소와 내용이 같을 뿐 서로 독립적인 Taint Slice라서, 같다는 사실을 알려주는 표식이 자료구조 어디에도 없다. 같은지 확인하려면 Taint를 원소 단위로 비교해야 하는데 이 비교의 작업량이 Toleration 검사 자체와 비슷해서, 건너뛰기를 구현해도 5번의 순회 비용은 그대로 남는다. 어느 쪽이든 5번을 피할 수 없기 때문에 main Branch는 비교 없이 검사를 반복하는 쪽을 선택한 것이다.

검사 결과를 기억하는 Memoization도 없기 때문에 같은 순회가 Pod마다 처음부터 다시 실행되고, 판정 비용은 Pod 수, Domain 수, NodePool과 Instance Type의 조합 수에 비례하여 증가한다.

### 2.4. TopologyGroup과 skew 계산

{{< figure caption="[Figure 8] TopologyGroup의 count 갱신과 skew 계산" src="images/topologygroup-skew.png" width="900px" >}}

[Figure 8]은 seed 이후 TopologyGroup의 count가 갱신되는 과정을 나타내고 있다. count는 Pod가 해당 Domain에 배치될때 증가하므로 처음 2개의 Pod가 배치되면 `us-east-1a`, `us-east-1b`의 count만 1이 되고, Pod가 배치될 수 없는 `us-east-1c`의 count는 0에 머물며 skew 계산의 global minimum을 고정시킨다. 이 상태에서는 어느 Domain에 배치해도 skew가 `maxSkew: 1`을 초과하기 때문에 세번째 Pod부터 배치가 거부되며, [Shell 1] 로그의 counts가 바로 이 Map의 내용이다.

## 3. 원인

{{< figure caption="[Figure 9] Upstream main Branch의 TopologyDomainGroup 구조와 한계" src="images/main-structure.png" width="900px" >}}

[Figure 9]는 main Branch 구조의 한계를 나타내고 있다. Taint 정보만 있기 때문에 `nodeTaintsPolicy: Honor`는 Toleration 검사로 필터링이 가능하지만, 어떤 Requirements를 가진 NodePool이 해당 Domain을 생성하는지에 대한 정보가 없기 때문에 `nodeAffinityPolicy: Honor`는 반영할 방법이 없다.

Topology Domain 수집이 Pod와 NodePool 사이의 호환성과 무관하게 전체 NodePool의 합집합으로 이루어지고, Pod별 Domain 필터링 기준이 Taint 하나뿐인것이 원인이다. Pod가 `nodeSelector` 또는 NodeAffinity로 특정 NodePool만 이용할 수 있더라도, 나머지 NodePool만 생성할 수 있는 Domain이 count 0으로 skew 계산의 global minimum을 고정시킨다. `whenUnsatisfiable: DoNotSchedule`과 함께 이용하면 Karpenter가 Node Provisioning 자체를 거부하기 때문에 Pod가 영구적으로 Pending 상태에 빠질 수 있다.

## 4. 개선 방안

{{< figure caption="[Figure 10] 해결 시도 Timeline" src="images/timeline.png" width="900px" >}}

[Figure 10]은 본 Issue의 해결 시도 Timeline을 나타내고 있다. 두 번의 수정이 Upstream에 머지되었지만 모두 성능 문제로 Revert되었고, 세번째 수정인 PR #3181이 리뷰 진행 중이다. 앞의 두 시도는 동작 자체는 올바르게 수정하였지만, Domain 단위로 NodePool의 Metadata를 저장하는 설계 때문에 NodePool, Instance Type, Domain 수가 늘어날때 비용이 폭발하는 공통점이 있다.

### 4.1. PR #2639의 Requirements Deep Copy와 Memory Regression

```go {caption="[Code 5] PR #2639의 Insert() 함수"}
// Insert either adds a new domain to the TopologyDomainGroup or updates an existing domain. The provided requirements
// describe the set of constraints that yield this domain.
func (t TopologyDomainGroup) Insert(domain string, requirements scheduling.Requirements, taints ...v1.Taint) {
	...
	entry.requirements = append(entry.requirements, requirements.Clone())
}
```

{{< figure caption="[Figure 11] PR #2639의 Requirements Deep Copy 누적과 Memory Regression" src="images/pr2639-structure.png" width="900px" >}}

첫번째 시도인 PR #2639는 Domain별로 Taint와 함께 NodePool의 Requirements도 저장하도록 수정하였다. [Code 5]와 같이 `Insert()` 함수가 호출될때마다 `Clone()` 함수를 통해서 Requirements 전체를 Deep Copy하여 누적하는 방식이다. [Figure 11]과 같이 `Insert()` 함수는 NodePool, Instance Type, Domain의 조합마다 호출되기 때문에, [Figure 1]의 시나리오에서는 Instance Type 5종만으로도 Requirements 복사본이 25개 생기며, Deep Copy 횟수는 조합 수에 비례하여 증가한다. Taint는 main Branch와 동일한 방식으로 함께 저장되어 Taint가 없으면 빈 집합 하나로 접히지만, Requirements는 Taint 유무와 무관하게 호출마다 누적되기 때문에 [Figure 1]의 시나리오에서도 Memory 비용이 그대로 발생한다.

v1.8.4에 포함되어 배포된 이후 Karpenter Controller의 Memory 사용량이 300MB에서 1.6GB까지 5배 이상 증가하는 Regression이 Issue #2779로 보고되었고, PR #2797을 통해서 Revert되었다.

### 4.2. PR #2671의 DomainSource 직렬화와 CPU Regression

```go {caption="[Code 6] PR #2671의 DomainSource와 중복 제거"}
// DomainSource tracks the requirements and taints for a specific domain provided by a NodePool.
type DomainSource struct {
	NodePoolRequirements scheduling.Requirements
	Taints               []v1.Taint
}

func domainSourceKey(requirements scheduling.Requirements, taints []v1.Taint) string {
	var b strings.Builder
	b.WriteString(requirements.String())
	...
}

func (t TopologyDomainGroup) Insert(domain string, nodePoolRequirements scheduling.Requirements, taints ...v1.Taint) {
	...
	source := DomainSource{
		NodePoolRequirements: nodePoolRequirements,
		Taints:               taints,
	}

	key := domainSourceKey(nodePoolRequirements, taints)
	for _, existing := range t.domains[domain] { // existing: DomainSource, an already recorded NodePool requirements and taints ({&r-2, taints})
		if domainSourceKey(existing.NodePoolRequirements, existing.Taints) == key {
			return
		}
	}
	t.domains[domain] = append(t.domains[domain], source)
}
```

{{< figure caption="[Figure 12] PR #2671의 DomainSource 중복 제거와 CPU Regression" src="images/pr2671-structure.png" width="900px" >}}

두번째 시도인 PR #2671은 Deep Copy를 제거하고 Requirements를 참조로 공유하는 **DomainSource**를 도입하였다. TopologyDomainGroup은 Domain을 Key로 두고 해당 Domain을 생성할 수 있는 NodePool별 DomainSource 목록을 Value로 저장하는 `domains` Map을 감싼 구조로 바뀐다. 문제는 [Code 6]의 중복 제거 로직이다. `Insert()` 함수가 호출될때마다 `domainSourceKey()` 함수가 Requirements 전체를 문자열로 직렬화하고, 해당 Domain의 기존 DomainSource 전체와 비교한다. [Figure 12]와 같이 저장되는 DomainSource는 Domain당 NodePool 수만큼으로 줄었지만, 같은 시나리오에서 `us-east-1a` 하나에만 10번의 직렬화와 비교가 발생하며, NodePool과 Instance Type 수가 늘어나면 이 비용이 함께 늘어난다.

v1.11.0에 포함되어 배포된 이후 NodePool 수에 비례하여 Karpenter Controller의 CPU 사용량이 2배에서 20배까지 증가하는 Regression이 Issue #2954로 보고되었고, PR #2957을 통해서 Revert되었다. 기존 Benchmark가 하나의 NodePool만 이용했기 때문에 두 번의 Regression 모두 머지 전에 발견되지 못했다.

### 4.3. PR #3181의 NodePool 단위 추적

```go {caption="[Code 7] PR #3181의 topologyNodePool, Insert(), ForEachDomain() 함수"}
// topologyNodePool holds the scheduling metadata for a single NodePool referenced by TopologyDomainGroups. One
// instance is constructed per NodePool and shared by pointer across every domain it can produce.
type topologyNodePool struct {
	requirements scheduling.Requirements
	taints       []v1.Taint
}

// TopologyDomainGroup tracks the domains for a single topology, along with the NodePools which can produce each
// domain.
type TopologyDomainGroup map[string][]*topologyNodePool

// Insert records that the given NodePool can produce the given domain. Inserts for a single NodePool are contiguous
// (buildDomainGroups fully processes one NodePool before moving to the next), so comparing against the last recorded
// producer is sufficient to deduplicate.
func (t TopologyDomainGroup) Insert(domain string, nodePool *topologyNodePool) {
	producers := t[domain]
	if len(producers) != 0 && producers[len(producers)-1] == nodePool { // compare ONLY the last producer pointer, O(1)
		return
	}
	t[domain] = append(producers, nodePool)
}

// ForEachDomain calls f on each domain tracked by the topology group which is eligible for the provided pod. Each
// NodePool's eligibility is computed at most once per call and memoized.
func (t TopologyDomainGroup) ForEachDomain(pod *v1.Pod, nodeFilter TopologyNodeFilter, f func(domain string)) {
	eligible := map[*topologyNodePool]bool{}
	for domain, producers := range t { // domain: string, zone name ("us-east-1c") / producers: []*topologyNodePool, producers of the domain ([*np-3az])
		for _, np := range producers { // np: *topologyNodePool, one producer (*np-3az)
			ok, seen := eligible[np]
			if !seen {
				ok = np.eligible(pod, nodeFilter)
				eligible[np] = ok
			}
			if ok {
				f(domain)
				break
			}
		}
	}
}
```

{{< figure caption="[Figure 13] PR #3181의 NodePool 단위 추적 구조" src="images/pr3181-structure.png" width="900px" >}}

세번째 시도인 PR #3181은 저장 단위를 Domain에서 NodePool로 뒤집었다. [Code 7], [Figure 13]과 같이 Instance Type 수와 무관하게 NodePool마다 **topologyNodePool** 하나를 Scheduling Loop당 한번만 생성하고, 해당 NodePool이 생성할 수 있는 모든 Domain이 Pointer로 공유한다.

따라서 [Code 7]의 TopologyDomainGroup 타입은 Domain 이름을 Key로 하고, 그 Domain을 만들어낼 수 있는 topologyNodePool Pointer의 목록을 Value로 갖는 Map이 된다. [Figure 1]의 예시로 보면 두 NodePool이 모두 만들 수 있는 `us-east-1a`, `us-east-1b`에는 `[*np-2az, *np-3az]`가, np-3az만 만들 수 있는 `us-east-1c`에는 `[*np-3az]`가 담긴다.

PR #3181은 이렇게 각 Domain에 매핑된 topologyNodePool을 해당 Domain의 Node를 생산할 수 있는 주체라는 의미에서 **Producer**라고 이름 붙였으며, `ForEachDomain()` 함수에서 Domain별 Producer 목록을 받는 `producers` 변수에 이 명칭이 그대로 쓰인다. 덕분에 저장 비용은 Domain 수가 아무리 늘어도 NodePool 수에 비례하는 수준에 머무르고, `Insert()` 함수의 중복 제거도 목록에 마지막으로 기록된 Producer와 새로 전달된 Pointer가 같은지 확인하는 것만으로 O(1)에 끝난다.

```go {caption="[Code 8] PR #3181의 buildDomainGroups() 함수 변경 부분"}
func buildDomainGroups(nodePools []*v1.NodePool, instanceTypes map[string][]*cloudprovider.InstanceType) map[string]TopologyDomainGroup {
	...
	for npName, its := range instanceTypes { // npName: string, NodePool name ("np-2az") / its: []*cloudprovider.InstanceType, instance types the NodePool can use (it-1 ~ it-5)
		np := nodePoolIndex[npName]
		// Construct the scheduling metadata for the NodePool once, shared by pointer across every domain it can
		// produce. The karpenter.sh/nodepool label is applied at NodeClaim creation rather than in the NodePool
		// template, so it must be added here for pods that select on it to filter domains correctly.
		nodePoolRequirements := scheduling.NewNodeSelectorRequirementsWithMinValues(np.Spec.Template.Spec.Requirements...)
		nodePoolRequirements.Add(scheduling.NewLabelRequirements(np.Spec.Template.Labels).Values()...)
		nodePoolRequirements.Add(scheduling.NewRequirement(v1.NodePoolLabelKey, corev1.NodeSelectorOpIn, np.Name))
		source := &topologyNodePool{
			requirements: nodePoolRequirements,
			taints:       np.Spec.Template.Spec.Taints,
		}
		for _, it := range its { // it: *cloudprovider.InstanceType, one instance type (it-1)
			...
			for topologyKey, requirement := range requirements {
				...
				for _, domain := range requirement.Values() {
					domainGroups[topologyKey].Insert(domain, source) // every Insert for this NodePool passes the SAME pointer
				}
			}
		}
		...
	}
	return domainGroups
}
```

[Code 8]은 PR #3181의 `buildDomainGroups()` 함수를 나타내고 있으며, 지면 관계상 [Code 1]과 동일한 부분은 `...`으로 축약하였다. 호출 구조는 [Code 1] 그대로이고, 달라진 점은 Instance Type 순회에 들어가기 전에 NodePool당 topologyNodePool 하나를 `source`로 생성해 두고 모든 `Insert()` 호출이 Taint 대신 같은 Pointer를 전달한다는 것이다.

마지막 Producer와의 비교만으로 중복 제거가 충분한 이유도 여기에 있다. `buildDomainGroups()` 함수가 NodePool 하나를 완전히 처리한 뒤 다음 NodePool로 넘어가므로, 같은 `source`의 `Insert()` 호출이 항상 연속된다.

이후 리팩토링으로 NodePool 처리가 섞여서 이 전제가 깨지더라도 Producer 목록에 중복이 쌓일 뿐 Domain 선택 결과는 변하지 않는데, `ForEachDomain()` 함수가 Producer별로 Memoization하고 첫 적격 Producer에서 순회를 중단하기 때문이다. 다만 이 설계가 제거하려던 Memory와 순회 낭비가 되살아나므로, 실제 `buildDomainGroups()` 함수를 실행하여 어떤 Domain에도 중복 Producer가 기록되지 않음을 검증하는 내부 테스트로 전제를 지키고 있다.

{{< figure caption="[Figure 14] PR #3181 ForEachDomain() 함수의 Domain 순회별 변수 변화 추적" src="images/foreachdomain-trace.png" width="900px" >}}

[Figure 14]는 [Figure 1]의 Pod가 `ForEachDomain()` 함수를 실행할때 반복마다 변수들이 어떻게 변하는지 나타내고 있다. Map 순회 순서는 무작위이지만 설명을 위해서 `us-east-1a`, `us-east-1b`, `us-east-1c` 순서로 가정한다. `us-east-1a`에서는 첫 Producer인 `*np-2az`가 `eligible` Map에 없으므로 `seen`이 false가 되어 평가가 수행되고, 결과 true가 Map에 저장된 뒤 `f`가 호출되며, break 때문에 뒤의 `*np-3az`는 방문되지 않는다.

`us-east-1b`에서는 같은 Pointer `*np-2az`가 이미 Map에 있으므로 `seen`이 true가 되어 평가 없이 조회만으로 `f`가 호출된다. `us-east-1c`에서는 `*np-3az`가 이 시점에 처음 평가되어 false가 Map에 저장되고, 적격 Producer가 하나도 없으므로 `f`가 호출되지 않아 Domain에서 제외된다.

```go {caption="[Code 9] PR #3181의 eligible() 함수와 Requirements 호환성 검사"}
// eligible returns true if nodes produced by this NodePool may participate in the topology for the given pod under
// the node filter's taint and affinity policies.
func (np *topologyNodePool) eligible(pod *v1.Pod, nodeFilter TopologyNodeFilter) bool {
	if nodeFilter.TaintPolicy != v1.NodeInclusionPolicyIgnore {
		if err := scheduling.Taints(np.taints).ToleratesPod(pod); err != nil {
			return false
		}
	}
	if nodeFilter.AffinityPolicy == v1.NodeInclusionPolicyHonor && !matchesAnyRequirements(np.requirements, nodeFilter.Requirements) {
		return false
	}
	return true
}

// matchesAnyRequirements returns true if the NodePool requirements are compatible with any of the pod's requirement
// sets (one per required node affinity term, OR'd together).
func matchesAnyRequirements(nodePoolRequirements scheduling.Requirements, podRequirementSets []scheduling.Requirements) bool {
	if len(podRequirementSets) == 0 {
		return true
	}
	for _, req := range podRequirementSets { // req: scheduling.Requirements, requirements built from one pod nodeAffinity term
		if err := nodePoolRequirements.Compatible(req, scheduling.AllowUndefinedWellKnownLabels); err == nil {
			return true
		}
	}
	return false
}
```

[Code 9]는 [Figure 14]의 평가 단계에서 호출되는 `eligible()` 함수를 나타내고 있다. `eligible()` 함수는 PR #3181에서 신설된 함수로, main Branch에는 [Code 3]의 `ForEachDomain()` 안에 inline된 `ToleratesPod()` 호출 한 줄이 판정의 전부였다. 검사는 두 관문으로 구성된다. 첫번째는 Taint 관문으로, `nodeTaintsPolicy`가 `Ignore`가 아니면 Pod가 NodePool의 Taint를 Tolerate하는지 확인하고 실패시 즉시 false를 반환한다. 두번째는 Affinity 관문으로, `nodeAffinityPolicy`가 `Honor`면 NodePool의 Requirements가 Pod의 `nodeSelector`, NodeAffinity와 호환되는지 확인한다. 두 관문을 모두 통과해야 true가 된다.

{{< figure caption="[Figure 15] Figure 1 시나리오에서 eligible() 함수의 관문 통과 과정" src="images/eligible-gates.png" width="900px" >}}

[Figure 15]는 [Figure 1]의 Pod에 대해서 두 NodePool이 각각 관문을 통과하는 과정을 나타내고 있다. 두 NodePool 모두 Taint가 없어서 첫번째 관문은 통과하고, 두번째 관문에서 `*np-2az`는 Pod의 `nodeSelector`인 `pool: np-2az`와 Requirements가 호환되어 true가, `*np-3az`는 `pool: np-3az`가 충돌하여 false가 된다. 이 두 값이 바로 [Figure 14]의 `eligible` Map에 저장되는 값이다.

`eligible` Map은 함수 내부의 지역 변수이며 Pod별 NodePool 적합성의 Memoization이다. 세 Domain을 순회해도 평가는 NodePool당 한번씩 총 2번만 수행되므로, Pod당 Taint와 Requirements 평가 비용이 Domain 수가 아닌 NodePool 수에 비례한다. Map이 호출마다 새로 생성되고 호출 단위가 Pod이기 때문에 Pod 사이에 공유되는 상태도 없다.

main Branch의 `ForEachDomain()` 함수와 비교하면 차이가 분명하다. main Branch는 `taintHonorPolicy`만 전달받아 Toleration 검사만 수행하고, 순회 대상이 익명의 Taint Slice라서 판정 결과를 저장할 Key조차 없다. PR #3181은 `nodeFilter` 전체를 전달받아 Taint와 Requirements 호환성을 함께 검사하며, 순회 대상인 topologyNodePool Pointer가 곧 identity라서 Memoization이 가능해진다.

main Branch 구조를 유지한 채 Memoization만 추가하는 선택지는 성립하지 않는다. Memoization에는 판정 결과를 저장할 Key가 필요한데 Slice인 Taint 집합은 Map의 Key가 될 수 없어서 직렬화 기반의 Key 생성이 필요해지고, 이는 PR #2671이 CPU Regression으로 실패한 경로와 같다. 또한 Taint 검사를 아무리 빠르게 만들어도 Requirements가 저장되지 않는 한 `nodeAffinityPolicy` 미반영이라는 원인은 그대로 남는다. 결국 NodePool당 객체 하나를 만들어 Pointer로 공유하는 topologyNodePool이 공짜 identity, Requirements를 복제 없이 담을 자리, O(1) 중복 제거를 동시에 제공하는 수렴점이다.

Requirements 호환성 검사는 [Code 9]의 `matchesAnyRequirements()` 함수가 담당하며, Pod의 NodeAffinity Term마다 구성된 Requirements 집합 중 하나라도 호환되면 통과시킨다. `AllowUndefinedWellKnownLabels` 옵션에 따라 Instance Type이 제공할 수 있는 Well-Known Label이 정의되지 않은 경우는 기존처럼 Domain을 포함하는 방향으로 동작하고, NodePool에 정의되지 않은 Custom Label을 Pod가 선택하는 경우는 kube-scheduler의 `nodeAffinityPolicy: Honor`와 동일하게 Domain을 제외한다.

```text {caption="[Text 1] main Branch 대비 Benchmark 결과 발췌, Apple M3 Pro, benchstat n=5"}
                            sec/op: main -> PR #3181
filteringnodepools/np=200        1355m ->  180m  (-87%)
filteringinstancetypes/it=1000   3037m ->  119m  (-96%)
filteringzones/z=50             18647m ->  113m  (-99%)
filteringtaintgroups/tg=20       4302m ->   55m  (-99%)
nodepools/np=50                  3419m ->   41m  (-99%)
```

이전 두 시도의 Revert 원인이 성능이었기 때문에 NodePool, Instance Type, Zone, Taint 종류를 축으로 하는 Benchmark를 함께 추가하였다. [Text 1]과 같이 모든 축에서 main Branch보다 빠르고, Zone 50개 조건에서는 Scheduling Loop 한번의 할당량이 29GiB에서 130MiB로 감소한다. main Branch보다 빨라지는 이유는 main Branch의 Taint 집합 중복 누적과 Pod마다의 재순회 비효율이 함께 제거되었기 때문이다.

{{< figure caption="[Figure 16] PR #3181 적용 이후 Zone, Node, Pod Object 배치 상태" src="images/object-after.png" width="900px" >}}

[Figure 16]은 PR #3181을 적용했을때 [Figure 2]와 동일한 시나리오의 Object 배치 상태를 나타내고 있다. `us-east-1c` Zone이 Domain에서 제외되어 skew 계산이 도달 가능한 2개의 Zone만으로 이루어진다. EKS 실측에서도 v1.14.1이 4개의 Replica 중에서 2개만 Scheduling하는 반면, PR #3181을 적용한 Controller는 4개 모두 2개의 Zone에 2:2로 Scheduling하는것을 확인하였다. PR #3181은 작성 시점 기준 리뷰 진행 중이다.

## 5. 참조

* All AZ domains included in topology spread constraints evaluation - karpenter Issue #2227 : [https://github.com/kubernetes-sigs/karpenter/issues/2227](https://github.com/kubernetes-sigs/karpenter/issues/2227)
* Karpenter doesn't honor nodeAffinityPolicy in topologySpreadConstraints - karpenter Issue #2623 : [https://github.com/kubernetes-sigs/karpenter/issues/2623](https://github.com/kubernetes-sigs/karpenter/issues/2623)
* fix: topology spread constraint with nodeAffinityPolicy: Honor - karpenter PR #2639 : [https://github.com/kubernetes-sigs/karpenter/pull/2639](https://github.com/kubernetes-sigs/karpenter/pull/2639)
* Excessive memory usage in Karpenter v1.8.4 - karpenter Issue #2779 : [https://github.com/kubernetes-sigs/karpenter/issues/2779](https://github.com/kubernetes-sigs/karpenter/issues/2779)
* fix: Revert "fix: topology spread constraint with nodeAffinityPolicy: Honor" - karpenter PR #2797 : [https://github.com/kubernetes-sigs/karpenter/pull/2797](https://github.com/kubernetes-sigs/karpenter/pull/2797)
* fix: Filter topology domains by NodePool compatibility - karpenter PR #2671 : [https://github.com/kubernetes-sigs/karpenter/pull/2671](https://github.com/kubernetes-sigs/karpenter/pull/2671)
* High CPU usage regression in Karpenter v1.11.0 - karpenter Issue #2954 : [https://github.com/kubernetes-sigs/karpenter/issues/2954](https://github.com/kubernetes-sigs/karpenter/issues/2954)
* fix: Revert "Filter topology domains" - karpenter PR #2957 : [https://github.com/kubernetes-sigs/karpenter/pull/2957](https://github.com/kubernetes-sigs/karpenter/pull/2957)
* fix: filter topology domains by NodePool compatibility with pod requirements - karpenter PR #3181 : [https://github.com/kubernetes-sigs/karpenter/pull/3181](https://github.com/kubernetes-sigs/karpenter/pull/3181)
* Issue 재현 Terraform과 실측 결과 : [https://github.com/ssup2-playground/karpenter-topology-spread-issue_project](https://github.com/ssup2-playground/karpenter-topology-spread-issue_project)
* Pod Topology Spread Constraints - Kubernetes : [https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
