---
title: 데이터 파이프라인 플랫폼, Airflow가 아니라 Dagster를 선택한 이유
draft: true
---

<!-- 당근 기술블로그(Medium) 초안. Hugo 발행용 아님. 그림은 (그림 자리)로 표시, 수치/사실 확인 필요한 곳은 TODO. -->

{{< figure src="images/dagster-airflow.png" width="1000px" >}}

안녕하세요. SRE팀 클러스터 파트에서 근무하고 있는 Ssup(썹)이에요. 저희 클러스터 파트는 AWS EKS 클러스터 운영부터 Istio 기반의 서비스 메쉬 네트워크 구성, Prometheus, Loki와 같은 모니터링 컴포넌트 관리까지 다양한 업무를 담당하고 있어요.

그런 저희 파트가 최근에는 여러 팀이 함께 쓰는 데이터 파이프라인 플랫폼도 만들어 운영하고 있어요. 당근에는 그동안 공용 데이터 파이프라인 플랫폼이 없어서 데이터 파이프라인 관련 요구사항이 종종 SRE팀으로 들어왔거든요. 그러던 중 Dagster를 운영해 달라는 제안을 받았고, 이를 계기로 데이터 파이프라인 플랫폼 검토를 시작했어요.

다만 데이터 파이프라인 분야에서는 Airflow가 사실상 표준이다 보니, 저희는 Airflow를 우선순위에 두고 Dagster를 함께 검토했는데요. 검토 결과 Dagster가 기능뿐 아니라 운영 관점에서도 큰 이점이 있다고 판단해서, 결국 처음 제안받은 대로 Dagster를 선택하게 됐어요.

이번 글에서는 저희가 Airflow가 아니라 Dagster를 선택한 이유를, 데이터 파이프라인을 작성하는 팀의 관점이 아니라 데이터 파이프라인 플랫폼을 제공하는 팀의 관점에서 소개하려고 해요.

## 왜 Airflow가 아니었을까요?

앞서 말씀드린 것처럼 검토는 Airflow를 우선순위에 두고 시작했어요. 레퍼런스도, 경험자도 가장 많은 도구니까요. 솔직히 처음부터 플랫폼에 바라는 기준이 명확하게 정리되어 있던 것은 아니었고, 이때는 운영 편의성보다 "가장 많이 쓰는 도구"에 더 무게를 두고 있었어요.

선택지는 두 가지였는데요. EKS 위에 직접 올리는 Airflow on EKS와, AWS의 매니지드 서비스인 MWAA였어요. 그런데 검토하면서 사례를 찾아볼수록, 하나의 Airflow를 여러 프로젝트가 함께 쓰는 Multi-tenant 환경에서는 운영 어려움이 많다는 것을 알게 됐어요.

{{< figure caption="(그림) 여러 프로젝트가 Airflow를 쓰는 두 가지 방법과 각각의 문제" src="images/airflow-multi-tenant.png" width="900px" >}}

위 그림처럼 여러 프로젝트가 Airflow를 쓰는 첫 번째 방법은 하나의 Airflow를 함께 쓰는 거예요. 그런데 Airflow는 DAG의 실행 시점을 결정하는 Scheduler와 Task를 실제로 실행하는 Worker가 DAG 코드를 직접 import하는 구조라서, 모든 프로젝트의 코드와 Python 의존성이 Scheduler와 Worker가 사용하는 하나의 Python 환경에 함께 설치돼요. 한 프로젝트의 패키지 업그레이드가 다른 프로젝트의 파이프라인을 깨뜨릴 수 있는 거예요. <!-- TODO: KubernetesPodOperator 등 우회책과 그 한계(결국 Operator 레벨 격리일 뿐, DAG 파싱은 공유) 한 문단 -->

두 번째 방법처럼 프로젝트마다 Airflow를 따로 띄우면 격리는 되지만, 운영해야 하는 Airflow가 프로젝트 수만큼 늘어나요. 적은 인원으로 여러 팀의 파이프라인을 받치려는 저희에게는 어느 쪽도 맞지 않는 선택지였어요.

MWAA는 운영 부담은 줄여주지만, 앞서 말씀드린 Airflow의 구조적인 한계는 그대로 남아요. 여기에 DAG 코드를 S3 버킷에 업로드해서 배포하는 방식이라 코드와 배포 형상을 모두 Git으로 관리하는 GitOps 흐름을 만들 수 없었고, 비용도 비싼 편이었어요.

반면 Dagster는 하나의 클러스터를 여러 조직이 함께 쓰는 데 Airflow보다 유리한 구조였어요. 여기에 당근의 환경도 Dagster와 잘 맞았는데요. 당근에서는 대부분의 워크로드가 EKS 위에서 동작하고, 워크로드의 배포와 권한, 비용 관리는 사내 IDP(Internal Developer Platform)인 Kontrol이 담당하고 있어요. ArgoCD 기반의 GitOps 배포 환경도 갖춰져 있고요. Dagster를 검토할수록, 이 체계 위에 그대로 올려서 이미 운영하고 있는 기반을 레버리징하면 손쉽게 운영할 수 있겠다는 생각이 들었어요.

이 과정을 거치면서 저희가 플랫폼에 바라는 것도 명확해졌는데요.

- 여러 프로젝트가 하나의 플랫폼을 함께 쓰되, 프로젝트 사이의 격리(코드, 의존성, 권한)가 보장될 것
- 이미 운영 중인 EKS, ArgoCD, Kontrol을 최대한 재사용할 것
- 프로젝트가 늘어나도 운영 부담이 프로젝트 수에 비례해 늘어나지 않을 것

이어지는 두 섹션에서 Dagster가 이 기준을 어떻게 만족하는지 하나씩 설명할게요.

## Dagster는 Control Plane과 Code Server가 분리되어 있어요

<!-- 핵심 1. 이 글에서 가장 중요한 섹션 -->

{{< figure caption="(그림) Dagster의 Control Plane과 프로젝트별 Code Server 분리 구조" src="images/dagster-code-server.png" width="900px" >}}

위 그림처럼 Dagster는 API Server와 Web UI를 제공하는 Webserver와 스케줄링을 담당하는 Daemon으로 이루어진 Control Plane과, 각 프로젝트의 파이프라인 코드를 담는 Code Server가 완전히 분리된 프로세스로 동작하고, 둘은 gRPC로만 통신해요. Dagster 공식 문서에서는 Code Server가 담고 있는 코드 묶음을 Code Location이라고 부르는데, 이 글에서는 구분 없이 Code Server로 통일해서 쓸게요.

이런 분리 구조 덕분에 프로젝트별 Code Server는 서로 다른 Python 패키지와 의존성을 가질 수 있고, 한 프로젝트가 올린 패키지가 다른 프로젝트와 Control Plane에는 아무 영향을 주지 않아요.

Python 패키지뿐 아니라 Dagster 버전도 마찬가지예요. Code Server와 Control Plane은 Dagster 버전을 서로 다르게 가져갈 수 있어요. gRPC 인터페이스의 하위 호환이 보장되는 것은 아니지만, 일반적으로 인터페이스가 잘 바뀌지 않아서 실제 운영에서 문제가 되지 않아요. <!-- TODO: 운영 중 경험한 버전 조합 예시 --> 덕분에 Control Plane 업그레이드와 프로젝트별 코드 배포도 서로를 기다릴 필요 없이 독립적으로 진행할 수 있어요.

Airflow에서 가장 걱정했던 "모든 프로젝트가 하나의 Python 환경을 공유하는 문제"가 Dagster에서는 구조적으로 존재하지 않는 셈이에요.

## 모든 것이 K8s Pod로 동작해요

<!-- 핵심 2. 기존 운영 기반 레버리징 -->

Dagster를 저희 환경에 올리면서 가장 마음에 들었던 점은, 플랫폼의 모든 구성 요소가 K8s 위의 Pod로 동작한다는 거예요. 실행 구조가 전부 Pod라는 것이 어떤 의미인지, 그리고 그 덕분에 무엇을 아낄 수 있었는지 차례로 소개할게요.

### Run과 Step까지 전부 Pod로 실행돼요

{{< figure caption="(그림) 상시로 동작하는 Control Plane, Code Server Pod와 Run마다 생성되는 Run Pod, 그리고 Executor 선택에 따른 Step 실행 방식" src="images/dagster-pods-executors.png" width="950px" >}}

위 그림처럼 Dagster의 Control Plane, Code Server, 그리고 실제 파이프라인 실행까지 전부 K8s 위의 Pod로 동작해요. Dagster에서는 파이프라인의 1회 실행을 Run이라고 부르는데, Airflow의 DAG Run에 해당하는 개념이에요. 이 Run도 실행될 때마다 Kubernetes Job Pod로 만들어졌다가 끝나면 사라져요.

Run 안을 들여다보면, 데이터를 처리하는 개별 작업(Op)과 그 결과물(Asset)을 만드는 단계인 Step들로 이루어져 있어요. Step은 Airflow의 Task에 해당해요. 이 Step들을 어떻게 실행할지는 위 그림처럼 Executor 설정으로 선택할 수 있는데, Multiprocess Executor를 선택하면 하나의 Run Pod 안에서 Step들을 프로세스로 병렬 실행하고, K8s Job Executor를 선택하면 Step마다 별도의 Pod를 만들어 실행해요.

어느 쪽이든 상시로 떠 있는 것은 Control Plane과 프로젝트별 Code Server뿐이고, 실제 연산은 전부 필요한 순간에만 생겼다 사라지는 Pod인 거예요.

### 기존 운영 기반을 그대로 레버리징했어요

모든 것이 Pod로 동작하니 이미 가지고 있던 운영 기반을 그대로 레버리징하기 쉽겠다는 것이 검토 당시 저희의 판단이었어요. 그리고 실제 운영에서도 이 판단은 그대로 맞아떨어졌어요.

앞서 소개한 것처럼 당근 대부분의 워크로드는 Kontrol을 통해 워크로드 권한과 비용을 관리하고 있는데, Dagster도 EKS에서 Pod로 동작하기 때문에 이 체계를 그대로 적용할 수 있었고, 덕분에 데이터 파이프라인 플랫폼용 권한, 비용 체계를 따로 만들지 않았어요.

Kontrol의 기능이 발전하면 Dagster 플랫폼도 함께 좋아지는 구조가 된 거예요. 모니터링도 마찬가지로, 모든 것이 Pod라서 기존 Prometheus, Loki 기반 모니터링에 자연스럽게 편입됐어요. <!-- TODO: Kontrol 권한 모델과 Dagster(프로젝트/Code Server 단위)가 어떻게 매핑되는지 구체화 -->

실행과 배포도 Kubernetes 환경에서 일반적인 형태로 이루어져요. Run이 평범한 Kubernetes Job이라서 그동안 Job 워크로드를 위해 다듬어온 Node Group 오토스케일링과 네트워크 구성을 그대로 물려받고, Code Server는 Kubernetes Deployment로 배포돼서, ArgoCD 기반의 GitOps 흐름으로 배포하고 있어요.

파이프라인 코드는 이미지로, 배포 형상은 Manifest로 모두 Git에서 관리되니 변경 이력 추적과 롤백이 수월하고, Airflow처럼 DAG 파일을 별도 경로로 동기화하는 체계를 따로 만들 필요가 없었어요. <!-- 내부 링크: "Job 워크로드를 위한 EKS Node Group 오토스케일링 도입기", "쿠버네티스 파드에 Host Network 도입기" --> <!-- TODO: 팀별 배포 흐름(코드 push → 이미지 빌드 → ArgoCD sync) 한 문장 구체화 -->

정리하면, Dagster가 절대적으로 Airflow보다 운영하기 쉽다기보다는, **Kontrol과 EKS 위라는 저희 환경에서는 Dagster가 운영에 가장 유리한 선택**이었어요. 저희가 가진 운영 기반과 Dagster의 구조가 잘 맞물렸던 거예요.

## 파이프라인을 만드는 팀 입장에서는 어땠을까요?

운영 편의성을 보고 선택했지만, 파이프라인을 만드는 팀 입장에서도 이점이 있었어요. 먼저 배포가 익숙한 Git과 ArgoCD 기반 흐름이에요. 파이프라인 코드와 배포 형상이 모두 Git으로 관리되니, 코드를 push하면 빌드를 거쳐 ArgoCD 배포로 이어지는 흐름 그대로 파이프라인을 배포할 수 있고, 파이프라인이라고 특별한 배포 방법을 새로 배울 필요가 없어요.

로컬 개발 환경도 간단해요. Airflow는 로컬에서도 Scheduler, Webserver, 메타데이터 DB 같은 구성 요소를 함께 띄워야 해서 docker-compose 같은 별도 구성이 필요한 경우가 많은데, Dagster는 `dagster dev` 명령 하나로 Web UI까지 포함한 전체 환경을 로컬에 띄울 수 있어요. 운영 환경에 올라가는 것과 같은 코드를 로컬에서 그대로 실행하고 확인하며 빠르게 개발을 반복할 수 있어요. <!-- TODO: 사용 팀의 실제 피드백이 있으면 한 문장 인용 -->

사실 저희가 가장 우려했던 것은 파이프라인을 만드는 팀이 겪을 러닝 커브였어요. Airflow는 사실상 표준이라 경험자도 많고 레퍼런스도 풍부한데, Dagster는 파이프라인을 바라보는 방식부터 달라요.

Airflow가 어떤 작업을 어떤 순서로 실행할지를 중심으로 파이프라인을 정의한다면, Dagster는 파이프라인이 만들어내는 테이블, 파일, 모델 같은 데이터, 즉 Asset을 중심으로 파이프라인을 정의하거든요. 대부분의 팀이 이 Asset 중심 개념부터 새로 배워야 하는 상황이었어요.

그런데 다행히 Claude Code와 같은 AI 코딩 도구가 자리 잡으면서 이 우려는 생각보다 크지 않았어요. 새로운 프레임워크의 문법과 관례를 익히는 비용을 AI 도구가 상당 부분 덜어줘서, 처음 Dagster를 접하는 팀도 빠르게 파이프라인을 올릴 수 있었어요.

## 당근의 데이터 파이프라인 플랫폼 아키텍처

{{< figure caption="(그림) EKS 위의 전체 아키텍처 — Namespace 분리와 Kontrol, ArgoCD, 모니터링 연동" src="images/eks-architecture.png" width="1000px" >}}

위 그림은 저희 데이터 파이프라인 플랫폼의 전체 구성을 나타내고 있어요. 당근은 AWS의 관리형 K8s 서비스인 EKS로 K8s 클러스터를 운영하고 있는데요. EKS 클러스터 안에는 Dagster Control Plane과 프로젝트별 Code Server, 그리고 Run마다 생성되는 Pod들이 Namespace 단위로 나뉘어 배치되어 있고, 클러스터 밖에서는 Aurora PostgreSQL과 Kontrol, ArgoCD, 모니터링이 플랫폼을 받치고 있어요. 지금부터 이 구성을 Namespace 격리, Run 실행 방식, 운영 체계 순서로 하나씩 살펴볼게요.

### Namespace로 프로젝트를 격리해요

저희는 Dagster Control Plane과 각 Code Server를 서로 다른 Namespace에 배치했어요. Control Plane은 전용 Namespace에서 동작하고, Code Server는 프로젝트 단위로 만들어 프로젝트마다 Kontrol 프로젝트와 1:1로 대응하는 Namespace에 배치해요. Run Pod와 Step Pod도 각 프로젝트의 Namespace 안에서 실행되기 때문에, 리소스와 권한, 비용을 모두 Namespace 경계를 기준으로 프로젝트 단위로 격리하고 관리할 수 있어요.

재미있는 점은, 이 구성을 위해 Namespace에 배치해야 하는 것은 Code Server뿐이라는 거예요. Code Server를 프로젝트 Namespace에 배포하고 Code Server의 설정을 Run이 상속받도록 하면, Run Pod가 Code Server와 같은 Namespace에 생성되고 Step Pod도 Run을 따라 같은 Namespace에 생성돼요. Run과 Step의 배치를 따로 설정할 필요 없이 Code Server의 위치만으로 프로젝트 단위 구성이 자연스럽게 완성되는 거예요.

```yaml
# workspace.yaml of the control plane
# Each code server is referenced by its service DNS in the project namespace
# (<service name>.<project namespace>.svc.cluster.local)
load_from:
  - grpc_server:
      host: project-a-dagster-deployment.project-a-dagster.svc.cluster.local
      port: 3030
      location_name: project-a

  - grpc_server:
      host: project-b-dagster-deployment.project-b-dagster.svc.cluster.local
      port: 3030
      location_name: project-b
```

Control Plane에는 위와 같이 workspace.yaml에 각 프로젝트 Namespace에 있는 Code Server의 Service 주소를 등록하면 돼요. 이런 Namespace 분리 구성은 Dagster 공식 문서에서 다루지 않아서, 직접 테스트하며 알아낸 방식이에요.

### Run 실행 방식은 두 가지만 지원해요

Run 실행 방식은 두 가지 조합만 지원하고 있어요. Dagster에서는 Run을 어디서 어떻게 실행할지를 Run Launcher가 결정하고, Run 안의 Step을 어떻게 실행할지를 Executor가 결정해요. 저희는 Run Launcher로는 Run을 Kubernetes Job으로 만들어 실행하는 K8s Run Launcher 하나만 두고, Executor만 앞서 소개한 Multiprocess Executor와 K8s Job Executor 중에서 선택하도록 했어요.

Dagster에는 Step 실행을 Celery Queue를 거쳐 처리하는 Celery K8s Run Launcher도 있지만, Celery와 Message Queue까지 운영 대상에 추가하고 싶지 않아서 지원하지 않기로 했어요. Celery가 없어도 병렬성은 Dagster의 Pool 기능으로 제어할 수 있거든요. Op/Asset에 Pool이라는 이름표를 붙이고 Pool마다 동시 실행 개수를 정해두면, 같은 Pool에 속한 작업들은 그 개수를 넘지 않는 범위에서만 동시에 실행돼요.

### 권한, 배포, 모니터링은 기존 체계를 그대로 활용해요

권한 관리도 Namespace를 그대로 따라가요. Kontrol IAM Policy로 Code Server에 S3, BigQuery 같은 데이터 소스 접근 권한을 부여하면, 같은 Namespace에서 실행되는 Run Pod와 Step Pod가 그 권한을 그대로 상속받거든요.

스케줄 상태와 Run 이력 같은 플랫폼 메타데이터는 클러스터 밖의 Aurora PostgreSQL에 저장하고 있어요. 배포는 ArgoCD가 담당하는데, Dagster Control Plane은 Helm Chart로, 프로젝트별 Code Server는 Kubernetes Deployment로 정의해 둘 다 ArgoCD의 GitOps 흐름으로 배포해요. 여기에 모든 Pod를 공통으로 수집하는 Prometheus, Loki 모니터링까지 더하면 플랫폼을 둘러싼 운영 구성이 완성돼요. <!-- TODO: helm 차트 구성 방식, workspace.yaml/code location 등록 흐름 -->

이 중 모니터링은 대상을 두 층으로 나눠서 보고 있어요. Run Pod와 Step Pod는 생겼다 사라지는 평범한 Kubernetes Job이라, 기존의 Job 워크로드 모니터링 방식과 크게 다르지 않았어요. 반면 Control Plane의 Webserver, Daemon과 Dagster DB는 문제가 생기면 모든 프로젝트의 스케줄과 Run이 함께 멈추기 때문에, 별도의 모니터링 대상으로 관리해요.

## Dagster Multi-tenant 기능의 한계

<!-- 한계 → 대응 서사. Dagster가 Multi-tenant 플랫폼용으로 모든 걸 주지는 않지만, 관례 강제와 upstream 기여로 메울 수 있었다는 메시지 -->

지금까지 소개한 것처럼 Dagster는 Multi-tenant 플랫폼을 만들기 좋은 구조를 가지고 있지만, 여러 프로젝트가 하나의 플랫폼을 함께 쓰는 데 필요한 모든 것을 기본으로 제공하지는 않아요. 저희도 운영하면서 세 가지 한계를 만났는데요. 동시에 실행하는 Run 개수를 프로젝트 단위로 제한하기 어려운 문제, 프로젝트 사이의 Asset 이름 충돌, 그리고 Web UI의 인증, 인가 부재예요. 각각 어떤 문제였고 저희가 어떻게 다루고 있는지 하나씩 공유해요.

### 동시 Run 개수 제한은 upstream 기여로 해결했어요

동시에 실행하는 Run 개수를 프로젝트 단위로 제한하기 어려운 문제가 있었어요. 한 프로젝트의 Run이 몰릴 때 다른 프로젝트에 영향이 가지 않으려면 프로젝트(Code Server) 단위의 동시 실행 Run 개수 제한이 필요한데요. Dagster의 Tag 기반 Run 동시성 제한을 쓰려면 모든 Run에 프로젝트를 식별하는 Tag가 있어야 하는데, 당시에는 프로젝트를 식별할 수 있는 Tag가 자동으로 붙지 않아서 프로젝트마다 Tag를 수동으로 달아야 했어요.

그래서 Run에 `dagster/code_location` 시스템 Tag가 자동으로 붙도록 [upstream에 직접 기여](https://github.com/dagster-io/dagster/pull/32715)했고, 지금은 Dagster Daemon이 제공하는 Tag 기반 동시성 제한을 이 Tag에 걸어 프로젝트 단위로 동시 Run 수를 제어하고 있어요. Daemon이 대기열에서 Run을 꺼내 실행할 때 같은 Tag를 가진 실행 중인 Run 개수를 확인하고, 제한에 도달해 있으면 실행을 미루는 방식이에요.

### Asset 이름 충돌은 Prefix 규칙으로 막아요

```python
# Apply the project-name prefix to every asset at load time:
# each asset key becomes ["project-a", "<asset name>"]
defs = Definitions(
    assets=load_assets_from_package_module(
        assets_package,
        key_prefix=["project-a"],
    ),
)
```

Asset의 이름 충돌도 조심해야 해요. 앞서 소개한 것처럼 Asset은 파이프라인이 만들어내는 테이블, 파일, 모델 같은 데이터를 뜻하는데, Asset의 이름(Asset Key)은 Code Server 단위로 구분되지 않고 Dagster 클러스터 전역에서 유일해야 해요. 서로 다른 프로젝트가 같은 이름의 Asset을 정의하면 충돌이 발생해서 파이프라인이 제대로 동작하지 않아요.

그래서 저희는 위와 같이 모든 Asset에 프로젝트 이름으로 Prefix를 붙이는 것을 필수 규칙으로 두고 있어요. Prefix는 Asset마다 `key_prefix`로 지정할 수도 있지만, Asset을 로드하는 지점에서 일괄 적용하면 빠뜨릴 걱정 없이 프로젝트의 모든 Asset에 Prefix를 강제할 수 있어요.

다만 Prefix를 나중에 바꾸면 Dagster가 새로운 Asset으로 취급해서 기존 이력이 초기화되니, 처음부터 바뀌지 않을 이름으로 정해야 해요. 그래서 저희는 바뀔 일이 없는 Code Server 이름을 Prefix로 이용하도록 가이드하고 있어요.

### 오픈소스 Web UI에는 인증, 인가 기능이 없어요

오픈소스 버전의 Web UI에는 인증, 인가 기능이 없어요. Web UI에서는 모든 프로젝트의 Code Server, Asset, Run이 한 화면에 보이고, 누구나 다른 프로젝트의 Run을 실행하거나 중단할 수 있어요. 사용자 인증과 프로젝트 단위의 권한 분리는 오픈소스 버전에서는 지원되지 않고 유료 제품에서만 제공돼요.

그래도 모든 프로젝트가 한 화면에 보이는 불편은 Web UI의 상태 저장 기능으로 어느 정도 해소할 수 있어요. 보고 싶은 Code Server의 파이프라인 목록만 펼쳐두고 나머지는 접어둘 수 있는데, 이 펼침 상태가 저장되어 Web UI에 다시 접속해도 그대로 유지되거든요. 덕분에 평소에는 각자 자기 프로젝트만 보면서 쓸 수 있어요.

<!-- TODO: 추가 한계/노하우 (예: Code Server 헬스체크/배포 전략, DB 용량 관리 등) -->

## 마치며

<!-- 성과 요약 + 가장 큰 이점 한 가지 강조 + 향후 계획. 기존 글들의 마무리 패턴 -->

현재 Dagster 기반의 데이터 파이프라인 플랫폼에는 여러 팀의 파이프라인이 9개의 Code Server로 올라와 있고, Alpha와 Prod 환경에서 하루 약 2,000개의 Run이 실행되고 있어요. 저희 파트도 직접 사용자로서 파이프라인 하나를 올려 운영하고 있고요.

Dagster의 Control Plane과 Code Server 분리 구조 덕분에 프로젝트가 1개에서 9개로 늘어나는 동안에도 플랫폼을 운영하는 방식은 달라진 게 없었어요. 새 프로젝트 온보딩에 필요한 SRE팀의 작업도 Code Server 등록과 배포 파이프라인 구축뿐이라 반나절이면 끝나고요. 모니터링도 Dagster Control Plane만 따로 잘 지켜보면 Run 실행은 기존 Kubernetes Job 워크로드 모니터링과 함께 볼 수 있어서, 프로젝트가 늘어도 모니터링 부담이 크게 늘지 않았어요. <!-- TODO: 온보딩 소요(반나절), 프로젝트 1→9 동안 운영 방식 불변 — 사실관계 확인 -->

<!-- 참고용 원본 목록 (공개 시 비공개 유지):
ads-data-dagster (Ads/데이터플랫폼), local-business-place-dagster (Local Business/Place),
local-business-map-dagster (Local Business/S&D), location-pii-dagster, boundary-dagster (Service Core/Location Intelligence),
shortform-dagster (CSO/Shortform), article-inference-pipeline-dagster (Feed/ML Data Platform),
event-store-dagster (SRE/Cluster), search-index-pipeline-dagster (Search Platform) — 전부 Alpha, Prod -->

한 가지 지켜보고 있는 변화도 있어요. 2026년 7월에 Prefect가 Dagster Labs를 인수했는데, Dagster는 이름과 오픈소스 라이선스를 유지하고 독립된 제품으로 계속 지원된다고 발표했지만, Dagster 오픈소스가 지금 같은 속도로 발전할지는 지켜봐야 할 부분이에요. 다행히 아직까지는 릴리스와 커뮤니티 활동 모두 문제없이 이어지고 있고, 필요한 기능을 upstream에 직접 기여하며 운영해온 만큼 오픈소스라는 사실 자체가 플랫폼의 연속성을 지켜줄 대비책이 된다고 생각해요.

지금까지 당근이 Airflow가 아니라 Dagster를 선택한 이유와, Dagster 위에 데이터 파이프라인 플랫폼을 만들어 운영하는 방식을 소개했어요. 데이터 파이프라인 플랫폼을 고민하고 계신 분들께 조금이나마 도움이 되었으면 해요. 긴 글 읽어주셔서 감사해요.
