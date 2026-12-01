#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")"

kube() {
    kubectl --context kind-nosql --namespace default "$@"
}

# Création du cluster s'il n'existe pas

if ! kind get clusters | grep -qx nosql; then
    kind create cluster --name nosql --config k8s/cluster.yaml
fi

# Création du secret de réplication

if ! kube get secret replication-secret >/dev/null 2>&1; then
    TOKEN=$(openssl rand -hex 32)

    kube create secret generic replication-secret \
        --from-literal=REPLICATION_TOKEN="$TOKEN"
fi

# Déploiement Kubernetes

kube apply -f k8s/leader-service.yaml
kube apply -f k8s/leader.yaml
kube apply -f k8s/followers.yaml
kube apply -f k8s/gateway.yaml

# Redémarrage pour récupérer les dernières images

kube rollout restart statefulset/leader
kube rollout restart statefulset/follower
kube rollout restart deployment/gateway

# Attente du démarrage

kube rollout status statefulset/leader --timeout=300s
kube rollout status statefulset/follower --timeout=300s
kube rollout status deployment/gateway --timeout=300s

# Affichage de l'état du cluster

kube get pods -o wide
kube get pvc
kube get services

echo "Deploiement termine."