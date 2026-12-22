#!/bin/bash
# Kind(worker 2대) + Calico + Agent Sandbox + OpenShell 테스트 환경 구성 스크립트
set -euo pipefail

CALICO_VERSION=v3.33.1
OPENSHELL_CHART_VERSION=0.1.13
POD_CIDR=10.244.0.0/16
CTX=kind-openshell

# 1. Kind Cluster (기본 CNI 비활성, podSubnet은 Docker Network와 겹치지 않게)
kind create cluster --config "$(dirname "$0")/kind-cluster.yaml"

# 2. Calico (NetworkPolicy 집행용, IPPool CIDR을 podSubnet과 일치시킴)
curl -sL "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/calico.yaml" \
  | sed -e "s|# - name: CALICO_IPV4POOL_CIDR|- name: CALICO_IPV4POOL_CIDR|" \
        -e "s|#   value: \"192.168.0.0/16\"|  value: \"${POD_CIDR}\"|" \
  | kubectl --context $CTX apply -f -
kubectl --context $CTX -n kube-system rollout status ds/calico-node --timeout=300s

# 3. Agent Sandbox Controller + CRD
kubectl --context $CTX apply -f https://github.com/kubernetes-sigs/agent-sandbox/releases/latest/download/sandbox.yaml
kubectl --context $CTX -n agent-sandbox-system wait --for=condition=Available deploy --all --timeout=300s

# 4. OpenShell Helm Chart
helm upgrade --install openshell oci://quay.io/ai-openshell/charts/openshell \
  --version $OPENSHELL_CHART_VERSION --namespace openshell --create-namespace \
  --kube-context $CTX
kubectl --context $CTX -n openshell rollout status sts/openshell --timeout=600s
