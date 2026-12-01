$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

function Run {
    param([string]$Program)

    & $Program @args

    if ($LASTEXITCODE -ne 0) {
        throw "Echec de la commande $Program"
    }
}

function Kube {
    Run kubectl --context kind-nosql --namespace default @args
}

# Creation du cluster si necessaire

$clusters = @(Run kind get clusters)

if ($clusters -notcontains "nosql") {
    Run kind create cluster --name nosql --config k8s/cluster.yaml
}

# Construction et importation de l'image

Run docker build -t nosql-db:v1 .

Run kind load docker-image nosql-db:v1 --name nosql

# Creation du secret si necessaire

$secret = Kube get secret replication-secret --ignore-not-found -o name

if (-not $secret) {
    $token = [guid]::NewGuid().ToString("N")

    Kube create secret generic replication-secret `
        "--from-literal=REPLICATION_TOKEN=$token"
}

# Deploiement des ressources Kubernetes

Kube apply -f k8s/leader-service.yaml
Kube apply -f k8s/leader.yaml
Kube apply -f k8s/followers.yaml
Kube apply -f k8s/gateway.yaml

# Redemarrage pour utiliser la nouvelle image

Kube rollout restart statefulset/leader
Kube rollout restart statefulset/follower
Kube rollout restart deployment/gateway

# Attente du demarrage des instances

Kube rollout status statefulset/leader --timeout=300s
Kube rollout status statefulset/follower --timeout=300s
Kube rollout status deployment/gateway --timeout=300s

# Affichage de l'etat du cluster

Kube get pods -o wide
Kube get pvc
Kube get services

# Acces local a l'API

Write-Host "API disponible sur http://localhost:8080"

Kube port-forward service/gateway 8080:8080