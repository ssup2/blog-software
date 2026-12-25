---
title: 데이터 파이프라인 플랫폼, Airflow가 아니라 Dagster를 선택한 이유
draft: true
---

<!-- 당근 기술블로그(Medium) 초안. Hugo 발행용 아님. 그림은 (그림 자리)로 표시, 수치/사실 확인 필요한 곳은 TODO. -->

안녕하세요. SRE팀 클러스터 파트에서 근무하고 있는 Ssup(썹)이에요. 저희 클러스터 파트는 AWS EKS 클러스터 운영부터 Istio 기반의 서비스 메쉬 네트워크 구성, Prometheus, Loki와 같은 모니터링 컴포넌트 관리까지 다양한 업무를 담당하고 있어요. 최근에는 여러 팀이 함께 사용하는 데이터 파이프라인 플랫폼도 만들어 운영하고 있어요.

당근에는 그동안 여러 팀이 함께 쓰는 공용 데이터 파이프라인 플랫폼이 없었어요. 그러다 보니 데이터 파이프라인 관련 요구사항이 종종 SRE팀으로 들어왔고, 그 무렵 Dagster를 운영해 달라는 제안도 받았어요. 다만 데이터 파이프라인 분야에서는 Airflow가 사실상 표준이다 보니, 저희는 Airflow를 우선순위에 두고 Dagster를 함께 검토했는데요. 검토 결과 Dagster가 기능뿐 아니라 운영 관점에서도 큰 이점이 있다고 판단해서 Dagster를 선택하게 됐어요.

이번 글에서는 저희가 Airflow가 아니라 Dagster를 선택한 이유를, 데이터 파이프라인을 작성하는 사람의 관점이 아니라 데이터 파이프라인 플랫폼을 제공하는 사람의 관점에서 소개하려고 해요.

## 왜 Airflow가 아니었을까요?

검토는 Airflow를 우선순위에 두고 시작했어요. 데이터 파이프라인 분야에서 사실상 표준이라 레퍼런스도, 경험자도 가장 많으니까요. 솔직히 처음부터 플랫폼에 바라는 기준이 명확하게 정리되어 있던 것은 아니었고, 이때는 운영 편의성보다 "가장 많이 쓰는 도구"에 더 무게를 두고 있었어요. 선택지는 두 가지였는데요. EKS 위에 직접 올리는 Airflow on EKS와, AWS의 매니지드 서비스인 MWAA였어요.

그런데 검토하면서 사례를 찾아볼수록, 하나의 Airflow를 여러 조직이 함께 쓸 때의 운영 어려움이 많다는 것을 알게 됐어요. Airflow는 Scheduler와 Worker가 DAG 코드를 직접 import하는 구조라서, 모든 팀의 코드와 Python 의존성이 하나의 런타임을 공유하게 돼요. 한 팀의 패키지 업그레이드가 다른 팀의 파이프라인을 깨뜨릴 수 있는 거예요. <!-- TODO: KubernetesPodOperator 등 우회책과 그 한계(결국 Operator 레벨 격리일 뿐, DAG 파싱은 공유) 한 문단 --> 그렇다고 팀마다 Airflow를 따로 띄우면 격리는 되지만, 운영해야 하는 Airflow가 팀 수만큼 늘어나요. 적은 인원으로 여러 팀의 파이프라인을 받치려는 저희에게는 맞지 않는 선택지였어요.

{{< figure caption="(그림) 여러 팀이 Airflow를 쓰는 두 가지 방법과 각각의 문제" src="images/airflow-multi-tenant.png" width="900px" >}}
<!-- 초안 그림: images/generate_figures.py로 생성. Medium 발행시 디자인 다듬기 -->

MWAA는 운영 부담은 줄여주지만, 앞서 말씀드린 Airflow의 구조적인 한계는 그대로 남아요. 여기에 DAG 코드를 S3 버킷에 업로드해서 배포하는 방식이라 코드와 배포 형상을 모두 Git으로 관리하는 GitOps 흐름을 만들 수 없었고, 비용도 비싼 편이었어요.

반면 Dagster는 하나의 클러스터를 여러 조직이 함께 쓰는 데 Airflow보다 유리한 구조였어요. 여기에 당근의 환경도 Dagster와 잘 맞았는데요. 당근에서는 대부분의 워크로드가 EKS 위에서 동작하고, 워크로드의 배포와 권한, 비용 관리는 사내 IDP(Internal Developer Platform)인 Kontrol이 담당하고 있어요. Dagster를 검토할수록, 이 체계 위에 그대로 올려서 이미 운영하고 있는 자산을 레버리징하면 손쉽게 운영할 수 있겠다는 생각이 들었어요.

이 과정을 거치면서 저희가 플랫폼에 바라는 것도 명확해졌는데요. 여러 팀이 하나의 플랫폼을 함께 쓰되 팀 사이의 격리(코드, 의존성, 권한)가 보장될 것, 이미 운영 중인 EKS와 Kontrol 자산을 최대한 재사용할 것, 그리고 사용하는 팀이 늘어나도 운영 부담이 팀 수에 비례해 늘어나지 않을 것이에요. 이어지는 두 섹션에서 Dagster가 이 기준을 어떻게 만족하는지 하나씩 설명할게요.

## Dagster는 Control Plane과 Code Server가 분리되어 있어요

<!-- 핵심 1. 이 글에서 가장 중요한 섹션 -->

Dagster는 스케줄링과 UI를 담당하는 Control Plane(webserver, daemon)과, 각 팀의 파이프라인 코드를 담는 Code Server가 완전히 분리된 프로세스로 동작하고, 둘은 gRPC로만 통신해요. 덕분에 팀별 Code Server는 서로 다른 Python 패키지와 의존성을 가질 수 있고, 한 팀이 올린 패키지가 다른 팀과 Control Plane에는 아무 영향을 주지 않아요.

{{< figure caption="(그림) Dagster의 Control Plane과 팀별 Code Server 분리 구조" src="images/dagster-code-server.png" width="900px" >}}

버전도 마찬가지예요. Code Server와 Control Plane은 Dagster 버전을 서로 다르게 가져갈 수 있어요. gRPC 인터페이스의 하위 호환이 보장되는 것은 아니지만, 일반적으로 인터페이스가 잘 바뀌지 않아서 실제 운영에서 문제가 되지 않았어요. <!-- TODO: 운영 중 경험한 버전 조합 예시 --> Control Plane 업그레이드와 팀별 코드 배포가 서로를 막지 않는 것도 같은 이유예요.

Airflow에서 가장 걱정했던 "모든 팀이 하나의 런타임을 공유하는 문제"가 Dagster에서는 구조적으로 존재하지 않는 셈이에요.

## 모든 것이 EKS 파드로 동작해요

<!-- 핵심 2. 기존 운영 자산 레버리징 -->

Dagster의 Control Plane, Code Server, 그리고 실제 파이프라인 실행까지 전부 EKS 위의 파드로 동작해요. Dagster에서는 파이프라인의 1회 실행을 Run이라고 부르는데, Airflow의 DAG Run에 해당하는 개념이에요. 이 Run도 실행될 때마다 쿠버네티스 Job 파드로 만들어졌다가 끝나면 사라져요.

{{< figure caption="(그림) 상시로 동작하는 Control Plane, Code Server 파드와 Run마다 생성되는 Run 파드" src="images/dagster-all-pods.png" width="950px" >}}

Run 안을 들여다보면, 데이터를 처리하는 개별 작업(Op)과 그 결과물(Asset)을 만드는 단계인 Step들로 이루어져 있어요(Airflow의 Task에 해당해요). 이 Step들을 어떻게 실행할지는 Executor 설정으로 선택할 수 있는데, Multiprocess Executor를 선택하면 하나의 Run 파드 안에서 Step들을 프로세스로 병렬 실행하고, K8s Job Executor를 선택하면 Step마다 별도의 파드를 만들어 실행해요. 어느 쪽이든 상시로 떠 있는 것은 Control Plane과 팀별 Code Server뿐이고, 실제 연산은 전부 필요한 순간에만 생겼다 사라지는 파드인 거예요.

{{< figure caption="(그림) Executor 선택에 따른 Step 실행 방식" src="images/dagster-executors.png" width="950px" >}}

덕분에 저희가 이미 가지고 있던 운영 자산을 그대로 레버리징할 수 있었어요. 앞서 소개한 것처럼 당근 대부분의 워크로드는 Kontrol을 통해 워크로드 권한과 비용을 관리하고 있는데, Dagster도 EKS에서 파드로 동작하기 때문에 이 체계를 그대로 적용할 수 있었고, 덕분에 데이터 파이프라인 플랫폼용 권한, 비용 체계를 따로 만들지 않았어요. Kontrol의 기능이 발전하면 Dagster 플랫폼도 함께 좋아지는 구조가 된 거예요. 모니터링도 마찬가지로, 모든 것이 파드라서 기존 Prometheus, Loki 기반 모니터링에 자연스럽게 편입됐어요. <!-- TODO: Kontrol 권한 모델과 Dagster(팀/Code Location 단위)가 어떻게 매핑되는지 구체화 -->

실행과 배포도 쿠버네티스 환경에서 일반적인 형태로 이루어져요. Run이 평범한 쿠버네티스 Job이라서 그동안 Job 워크로드를 위해 다듬어온 노드 그룹 오토스케일링과 네트워크 구성을 그대로 물려받고, Code Server는 쿠버네티스 Deployment로 배포돼서, ArgoCD 기반의 GitOps 흐름으로 배포하고 있어요. 파이프라인 코드는 이미지로, 배포 형상은 매니페스트로 모두 Git에서 관리되니 변경 이력 추적과 롤백이 수월하고, Airflow처럼 DAG 파일을 별도 경로로 동기화하는 체계를 따로 만들 필요가 없었어요. <!-- 내부 링크: "Job 워크로드를 위한 EKS Node Group 오토스케일링 도입기", "쿠버네티스 파드에 Host Network 도입기" --> <!-- TODO: 팀별 배포 흐름(코드 push → 이미지 빌드 → ArgoCD sync) 한 문장 구체화 -->

정리하면, Dagster가 절대적으로 Airflow보다 운영하기 쉽다기보다는, **Kontrol과 EKS 위라는 저희 환경에서는 Dagster가 운영에 가장 유리한 선택**이었어요. 저희가 가진 자산과 Dagster의 구조가 잘 맞물렸던 거예요.

## 사용하는 팀 입장에서는 어땠을까요?

운영 편의성을 보고 선택했지만, 파이프라인을 올리는 팀 입장에서도 이점이 있었어요. 먼저 배포가 익숙한 Git과 ArgoCD 기반 흐름이에요. 파이프라인 코드와 배포 형상이 모두 Git으로 관리되니, 코드를 push하면 빌드를 거쳐 ArgoCD 배포로 이어지는 흐름 그대로 파이프라인을 배포할 수 있고, 파이프라인이라고 특별한 배포 방법을 새로 배울 필요가 없어요.

로컬 개발 환경도 간단해요. Airflow는 로컬에서도 Scheduler, Webserver, 메타데이터 DB 같은 구성 요소를 함께 띄워야 해서 docker-compose 같은 별도 구성이 필요한 경우가 많은데, Dagster는 `dagster dev` 명령 하나로 웹 UI까지 포함한 전체 환경을 로컬에 띄울 수 있어요. 운영 환경에 올라가는 것과 같은 코드를 로컬에서 그대로 실행하고 확인하며 빠르게 개발을 반복할 수 있어요. <!-- TODO: 사용 팀의 실제 피드백이 있으면 한 문장 인용 -->

사실 사용하는 팀 관점에서 가장 우려했던 것은 러닝 커브였어요. Airflow는 사실상 표준이라 경험자도 많고 레퍼런스도 풍부한데, Dagster는 파이프라인을 바라보는 방식부터 달라요. Airflow가 어떤 작업을 어떤 순서로 실행할지를 중심으로 파이프라인을 정의한다면, Dagster는 파이프라인이 만들어내는 테이블, 파일, 모델 같은 데이터, 즉 Asset을 중심으로 파이프라인을 정의하거든요. 대부분의 팀이 이 Asset 중심 개념부터 새로 배워야 하는 상황이었어요.

그런데 다행히 Claude Code와 같은 AI 코딩 도구가 자리 잡으면서 이 우려는 생각보다 크지 않았어요. 새로운 프레임워크의 문법과 관례를 익히는 비용을 AI 도구가 상당 부분 덜어줘서, 처음 Dagster를 접하는 팀도 빠르게 파이프라인을 올릴 수 있었어요.

## 최종 아키텍처

저희는 Dagster Control Plane과 각 팀의 Code Server를 서로 다른 Namespace에 배치했어요. 팀 단위 격리(리소스, 권한, 네트워크 정책)를 Namespace 경계에 맞추기 위해서인데요. 이런 구성은 Dagster 공식 문서에 잘 정리되어 있지 않아서, 저희가 구성한 방식을 공유해요. <!-- TODO: helm 차트 구성 방식, workspace.yaml/code location 등록 흐름 -->

{{< figure caption="(그림) EKS 위의 전체 아키텍처 — Namespace 분리와 Kontrol, 모니터링 연동" src="images/eks-architecture.png" width="1000px" >}}

운영 관점에서 가장 중요하게 보는 컴포넌트는 Dagster DB예요. 스케줄 상태, Run 이력, 이벤트 로그가 모두 여기에 쌓이기 때문에 사실상 플랫폼의 단일 장애점인데요. 저희는 DB팀의 도움을 받아 운영하고 있어요. <!-- TODO: DB 구성(인스턴스/백업/모니터링) 공개 가능한 수준에서 -->

### Run은 이렇게 실행돼요

파이프라인 실행(Run)은 K8s Run Launcher를 통해 Run마다 쿠버네티스 Job으로 만들어져요. Run 안에서 Step을 어떻게 실행할지는 팀이 Executor로 선택할 수 있어요.

- **K8s Job Launcher + Multiprocess Executor**: 하나의 Run 파드 안에서 Step들을 프로세스로 병렬 실행해요. 가볍고 빠르게 시작할 수 있어요.
- **K8s Job Launcher + K8s Job Executor**: Step마다 별도의 쿠버네티스 Job을 만들어요. Step 단위로 리소스를 다르게 주거나 격리가 필요할 때 사용해요.
- **CeleryK8sRunLauncher**: Celery 기반 실행 방식도 지원하고 있어요. <!-- TODO: Celery 방식을 어떤 경우에 쓰는지(큐 기반 우선순위/동시성 제어 등) 한 문장 -->

### 팀 온보딩은 이렇게 진행돼요

(그림 자리: Dagster Deployment > Code Locations 화면 스크린샷)

1. 팀은 Workflow를 작성하고, Dockerfile로 Code Server를 컨테이너화해요. 이미지 빌드는 일반적으로 GitHub Actions로 진행해요.
2. SRE팀이 Code Server를 Dagster와 ArgoCD에 등록해요. Code Server 이름은 프로젝트 이름을 권장하고, 기존 Code Server와 충돌하지 않아야 해요. 등록되는 리소스는 `<이름>-dagster` 형태의 규칙을 따라요.
3. 등록 이후의 배포는 앞서 설명한 GitOps 흐름 그대로예요. 팀이 코드를 push하면 이미지가 빌드되고 ArgoCD가 배포해요.

<!-- 사내 전용 정보 (공개 글에서 제외): 등록 요청은 #_infra_sre 채널에서 @sre-cluster 호출,
기존 Code Server 목록: dagster.alpha.kr.krmt.io/deployment/locations (Alpha), dagster.kr.krmt.io/deployment/locations (Prod) -->

### 책임 범위를 나눴어요

플랫폼을 안정적이고 비용 효율적으로 운영하려면 SRE팀만 노력해서 되는 게 아니라, 사용하는 팀과 책임을 나눠야 해요(Shared Responsibility). 저희는 역할을 이렇게 구분하고 있어요.

| 구분 | 책임 |
| --- | --- |
| 사용하는 팀 | Workflow 작성과 디버깅 / Workflow 리소스(CPU, Memory) Right Sizing / Asset Prefix 등 Meta 정보 설정(필수) / CI 유지보수(GitHub Actions 이미지 빌드) / CD 유지보수(SRE팀이 구축한 ArgoCD 파이프라인 기반) / Workflow 권한 설정(Kontrol IAM Policy) / Code Server 재시작 이슈 대응 |
| SRE팀 | Control Plane 관리(WebServer, Daemon, 파드 관점의 Code Server와 Run 파드) / Data Plane 관리 <!-- TODO: Data Plane 항목 원문 확인(DB, 스토리지 등) --> / 플랫폼 공통 배포 파이프라인과 권한 체계 제공 |

<!-- Medium은 표 지원이 약하므로 발행 시 표는 이미지 또는 리스트로 변환 -->

## 운영하며 만난 한계와 다루는 방법

<!-- 한계 → 대응 서사. Dagster가 멀티테넌트 플랫폼용으로 모든 걸 주지는 않지만, 관례 강제와 upstream 기여로 메울 수 있었다는 메시지 -->

Dagster가 멀티테넌트 플랫폼에 필요한 모든 것을 기본으로 제공하지는 않아요. 운영하면서 만난 한계와, 저희가 다루고 있는 방법을 공유해요.

**Asset Key Prefix는 플랫폼이 강제해야 해요.** Dagster의 Asset Key는 배포 전체에서 하나의 네임스페이스를 쓰는데, Code Location별로 Prefix를 강제하는 기능은 없어요. 팀별 Prefix를 플랫폼 차원에서 강제하지 않으면 팀 간 Asset Key 충돌이 발생할 수 있어요. 그리고 Prefix를 나중에 바꾸면 Dagster는 기존 Asset의 이름이 바뀐 것이 아니라 새로운 Asset이 생긴 것으로 취급해요. Materialization 이력과 Partition 상태가 모두 초기화되기 때문에, Prefix 체계는 처음부터 바뀌지 않을 식별자로 설계해야 해요. <!-- TODO: 플랫폼에서 Prefix를 강제하는 방식(로딩 래퍼/검증) 코드 스니펫 -->

**팀 단위 동시 Run 제한은 직접 기여해서 해결했어요.** 여러 팀이 한 플랫폼을 쓰면 한 팀의 Run이 몰릴 때 다른 팀에 영향이 가지 않도록 팀(Code Location) 단위의 동시 실행 제한이 필요한데요. Dagster의 Tag 기반 Run 동시성 제한을 쓰려면 모든 Run에 팀을 식별하는 Tag가 있어야 하는데, 당시에는 Code Location Tag가 자동으로 붙지 않아서 팀마다 Tag를 수동으로 달아야 했어요. 그래서 Run에 `dagster/code_location` 시스템 Tag가 자동으로 붙도록 [upstream에 직접 기여](https://github.com/dagster-io/dagster/pull/32715)했고 ([문서](https://github.com/dagster-io/dagster/pull/33158)도 함께요), 지금은 이 Tag에 동시성 제한을 걸어 팀 단위로 동시 Run 수를 제어하고 있어요. 오픈소스 위에 플랫폼을 만들면 이렇게 한계를 우회하는 대신 직접 고칠 수 있다는 것도 큰 장점이에요.

<!-- TODO: 추가 한계/노하우 (예: Code Server 헬스체크/배포 전략, DB 용량 관리 등) -->

## 마치며

<!-- 성과 요약 + 가장 큰 이점 한 가지 강조 + 향후 계획. 기존 글들의 마무리 패턴 -->

현재 이 플랫폼에는 여러 팀의 파이프라인이 9개의 Code Location으로 올라와 있고, Alpha와 Prod 환경에서 하루 약 2,000개의 Run이 실행되고 있어요. 저희 파트도 직접 사용자로서 파이프라인 하나를 올려 운영하고 있고요. Dagster의 Control Plane과 Code Server 분리 구조 덕분에 팀이 늘어나도 운영 부담이 팀 수만큼 늘어나지 않았고, EKS와 Kontrol 위에 올린 덕분에 플랫폼을 처음부터 끝까지 새로 만들지 않고도 여기까지 올 수 있었어요. <!-- TODO: 가장 크게 체감한 이점 한 가지로 다듬기 -->

<!-- 참고용 원본 목록 (공개 시 비공개 유지):
ads-data-dagster (Ads/데이터플랫폼), local-business-place-dagster (Local Business/Place),
local-business-map-dagster (Local Business/S&D), location-pii-dagster, boundary-dagster (Service Core/Location Intelligence),
shortform-dagster (CSO/Shortform), article-inference-pipeline-dagster (Feed/ML Data Platform),
event-store-dagster (SRE/Cluster), search-index-pipeline-dagster (Search Platform) — 전부 Alpha, Prod -->

앞으로는 Kontrol을 통한 권한 관리를 넘어서 배포까지 연결하려고 해요. 지금은 권한 관리만 Kontrol에 연동되어 있고 배포는 Kontrol의 배포 기능 대신 ArgoCD로 하고 있는데, IRSA와 GCP ADC 기반의 자격 증명 연동과 함께 Kontrol에서 파이프라인 배포까지 이어지면, 파이프라인을 올리는 팀의 경험이 한층 더 단순해질 거예요.

이번 글이 데이터 파이프라인 플랫폼을 고민하고 계신 분들께 조금이나마 도움이 되었으면 해요. 긴 글 읽어주셔서 감사해요.
