# Architecture Kubernetes, Argo CD et pipeline CI/CD

Projet NoSQL DataOps — documentation technique

## 1. Vue d'ensemble

Notre projet est une base de données documentaire NoSQL développée en Python, exposée par une API FastAPI. Les documents sont stockés dans des fichiers JSONL, les index utilisent des BTrees et la réplication repose sur une architecture Leader–Followers en mode Pull asynchrone.

L'objectif du déploiement est de fournir un point d'entrée unique aux clients, de répartir les lectures entre plusieurs répliques, de conserver les données lors des redémarrages des Pods et d'automatiser la livraison des nouvelles versions du logiciel.

```mermaid
flowchart TD
    Client[Client / Swagger] --> GatewayService[Service gateway - NodePort]
    subgraph K8s[Cluster Kubernetes Kind]
        GatewayService --> Nginx[Pod Gateway - Nginx]
        Nginx -->|Écritures et autres routes| LS[Service leader - Headless]
        Nginx -->|Routes GET de lecture| FS[Service followers - ClusterIP]
        LS --> L[leader-0]
        FS --> F0[follower-0]
        FS --> F1[follower-1]
        F0 -.->|Pull du journal| LS
        F1 -.->|Pull du journal| LS
        L --- VL[(PVC data-leader-0)]
        F0 --- V0[(PVC data-follower-0)]
        F1 --- V1[(PVC data-follower-1)]
    end
```

La Gateway décide si une requête doit être envoyée au Leader ou aux Followers. Kubernetes réalise ensuite la répartition des connexions entre les Followers disponibles. La réplication des données est assurée par le code Python, et non par Kubernetes.

## 2. Organisation des fichiers

```text
projet_dataops/
├── .github/
│   └── workflows/
│       └── ci.yml
├── argocd/
│   ├── project.yaml
│   └── application.yaml
├── k8s/
│   ├── cluster.yaml
│   ├── leader-service.yaml
│   ├── leader.yaml
│   ├── followers.yaml
│   ├── gateway.yaml
│   └── kustomization.yaml
├── deploy.sh
├── deploy.ps1
├── Dockerfile
├── requirements.txt
├── src/
└── tests/
```

| Fichier | Responsabilité |
|---|---|
| `cluster.yaml` | Définir les nœuds du cluster Kind. |
| `leader-service.yaml` | Fournir un accès réseau stable au Leader. |
| `leader.yaml` | Déployer le Leader et son stockage persistant. |
| `followers.yaml` | Déployer les Followers, leurs volumes et leurs Services. |
| `gateway.yaml` | Configurer et déployer Nginx et son Service externe. |
| `kustomization.yaml` | Regrouper les manifests et centraliser le tag de l'image. |
| `argocd/project.yaml` | Définir les sources et destinations autorisées. |
| `argocd/application.yaml` | Définir l'application à synchroniser avec Git. |
| `ci.yml` | Tester, construire, publier et mettre à jour le tag dans Git. |
| `deploy.sh` / `deploy.ps1` | Initialiser le cluster et les ressources nécessaires. |

## 3. Le cluster Kubernetes avec Kind

### 3.1. Création du cluster

Kind (Kubernetes IN Docker) permet de créer un cluster Kubernetes dont les nœuds sont des conteneurs Docker.

Le fichier `k8s/cluster.yaml` définit trois nœuds :

```yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
  - role: worker
```

```bash
kind create cluster --name nosql --config k8s/cluster.yaml
```

Le cluster est composé de :

- `nosql-control-plane` : nœud chargé de l'administration du cluster ;
- `nosql-worker` : nœud d'exécution des applications ;
- `nosql-worker2` : second nœud d'exécution.

### 3.2. Control Plane et Workers

| Composant | Rôle |
|---|---|
| API Server | Interface centrale de consultation et modification des ressources Kubernetes. |
| etcd | Stocke l'état et la configuration du cluster, pas les documents NoSQL. |
| Scheduler | Choisit le nœud sur lequel placer un nouveau Pod. |
| Controller Manager | Fait converger les ressources vers l'état souhaité. |
| Kubelet | S'assure que les conteneurs demandés fonctionnent sur son nœud. |
| Containerd | Runtime chargé notamment de récupérer et exécuter les images. |
| kube-proxy | Met en œuvre une partie du routage réseau des Services. |

Le Leader de la base de données n'est pas le Control Plane : le premier est un rôle applicatif, le second un rôle d'infrastructure.

```mermaid
flowchart TD
    subgraph Host[Un VPS - Docker]
        CP[Control Plane]
        W1[Worker 1]
        W2[Worker 2]
        CP --- W1
        CP --- W2
        W1 --- P1[Pods applicatifs / Argo CD]
        W2 --- P2[Pods applicatifs / Argo CD]
    end
```

Le placement exact des Pods dépend du Scheduler et des contraintes de stockage. Aucune règle d'anti-affinité n'impose actuellement de séparer toutes les répliques sur des nœuds différents. Les trois nœuds partagent le même VPS : il s'agit d'une simulation multi-nœuds, pas d'une protection contre une panne de la machine hôte.

## 4. Déploiement du Leader

### 4.1. `leader-service.yaml` : accès réseau

```yaml
apiVersion: v1
kind: Service
metadata:
  name: leader
spec:
  clusterIP: None
  selector:
    app: nosql
    role: leader
  ports:
    - name: http
      port: 8000
      targetPort: 8000
```

Le Service sélectionne les Pods qui possèdent simultanément les labels `app: nosql` et `role: leader`.

`clusterIP: None` crée un **Headless Service** : il n'a pas d'adresse IP virtuelle. Le DNS Kubernetes renvoie directement les adresses IP des Pods éligibles. Avec un unique Leader, les Followers peuvent utiliser `http://leader:8000` sans connaître l'adresse IP du Pod.

Le nom DNS complet du Service est `leader.default.svc.cluster.local`. Le StatefulSet associé fournit également une identité DNS individuelle, `leader-0.leader.default.svc.cluster.local`, lorsque le Pod est disponible dans le DNS.

### 4.2. `leader.yaml` : StatefulSet

```yaml
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: leader
spec:
  serviceName: leader
  replicas: 1
  selector:
    matchLabels:
      app: nosql
      role: leader
  template:
    metadata:
      labels:
        app: nosql
        role: leader
    # Configuration du conteneur
```

Le StatefulSet maintient une instance appelée `leader-0`. Le champ `serviceName` référence le Headless Service qui gouverne son identité réseau. Le `selector` identifie les Pods gérés par le StatefulSet, tandis que `template` définit les Pods à créer.

La configuration du conteneur utilise :

```yaml
image: ghcr.io/tristanlabonde/projet_dataops:latest
imagePullPolicy: Always
ports:
  - containerPort: 8000
env:
  - name: ROLE
    value: leader
  - name: REPLICATION_TOKEN
    valueFrom:
      secretKeyRef:
        name: replication-secret
        key: REPLICATION_TOKEN
```

La variable `ROLE` détermine le comportement de l'application Python. Le token est partagé avec les Followers et récupéré depuis un Secret créé par le script de déploiement.

`imagePullPolicy: Always` demande au Kubelet de résoudre l'image auprès du registre lors du démarrage du conteneur. Les couches déjà disponibles peuvent être réutilisées. Cette politique ne déclenche pas à elle seule une mise à jour des Pods déjà en cours d'exécution.

Le Leader reçoit les écritures clientes, met à jour les documents et les index, puis enregistre les opérations dans le journal de réplication.

**Différence entre le StatefulSet et le Service :** le StatefulSet crée et maintient le Pod ; le Service fournit un mécanisme d'accès réseau à ce Pod. Les deux ressources sont distinctes et peuvent porter le même nom.

## 5. Déploiement des Followers

`followers.yaml` contient trois ressources séparées par `---` :

| Ressource | Utilité |
|---|---|
| Service `followers-headless` | Identité DNS stable de chaque Pod du StatefulSet. |
| Service `followers` | IP virtuelle et répartition des connexions entre les Followers. |
| StatefulSet `follower` | Création et maintien des répliques avec stockage individuel. |

Les deux Services sélectionnent les labels `app: nosql` et `role: follower`.

Le StatefulSet est configuré avec :

```yaml
spec:
  serviceName: followers-headless
  replicas: 2
```

Il crée donc `follower-0` et `follower-1`. Ils utilisent la même image Docker que le Leader, mais des variables d'environnement différentes :

```yaml
env:
  - name: ROLE
    value: follower
  - name: LEADER_URL
    value: http://leader:8000
  - name: REPLICATION_TOKEN
    valueFrom:
      secretKeyRef:
        name: replication-secret
        key: REPLICATION_TOKEN
```

### 5.1. Headless Service et ClusterIP

| Caractéristique | Headless Service | ClusterIP classique |
|---|---|---|
| Adresse IP virtuelle | Non | Oui |
| Résolution DNS | IP des Pods éligibles | IP virtuelle du Service |
| Répartition des connexions par le Service | Non | Oui |
| Identité DNS individuelle d'un StatefulSet | Oui, avec le Service gouvernant | Non, pas à lui seul |
| Utilisation | Leader et `followers-headless` | `followers` |

La Gateway contacte `followers:8000` sans connaître le nombre ni les IP des répliques. Kubernetes répartit les connexions TCP entre les endpoints disponibles ; cela ne garantit pas une alternance stricte des requêtes HTTP.

### 5.2. Ajout d'un Follower et réplication

Quand on augmente le nombre de répliques, Kubernetes crée les nouveaux Pods et leurs PVC. Le moteur Python réalise ensuite le rattrapage des données.

```mermaid
sequenceDiagram
    participant F as Nouveau Follower
    participant L as Leader
    Note over F: Volume neuf, last_seq = 0
    F->>L: GET /replication/log?after=0 + token
    L-->>F: Snapshot initial et opérations du journal
    loop Chaque opération dans l'ordre
        F->>F: Appliquer l'opération et sauvegarder last_seq
    end
    F->>L: GET /replication/log?after=last_seq
    L-->>F: Nouvelles opérations éventuelles
```

Un Follower neuf reçoit le snapshot initial puis tout l'historique conservé. Un Follower redémarré retrouve normalement son fichier `replication_state.json` et ne demande que les opérations manquantes. La boucle de synchronisation attend deux secondes entre les cycles.

Les écritures clientes sont réservées au Leader, tandis que les Followers mettent à jour localement leurs documents et index en rejouant le journal. La cohérence est **éventuelle** : une lecture sur un Follower peut être en retard sur une écriture récente.

Sans `readinessProbe` adaptée, Kubernetes peut envoyer des lectures à un nouveau Follower avant qu'il ait terminé sa synchronisation initiale.

## 6. Stockage persistant et choix du StatefulSet

Le Leader et les Followers montent un volume dans `/app/data` :

```yaml
volumeMounts:
  - name: data
    mountPath: /app/data
```

Le StatefulSet crée un PVC pour chaque réplique à partir du modèle :

```yaml
volumeClaimTemplates:
  - metadata:
      name: data
    spec:
      accessModes:
        - ReadWriteOnce
      resources:
        requests:
          storage: 1Gi
```

| Pod | PVC | Contenu principal |
|---|---|---|
| `leader-0` | `data-leader-0` | Documents, index, journal de réplication. |
| `follower-0` | `data-follower-0` | Documents, index, dernière séquence appliquée. |
| `follower-1` | `data-follower-1` | Documents, index, dernière séquence appliquée. |

- **PV (PersistentVolume)** : ressource représentant le stockage disponible.
- **PVC (PersistentVolumeClaim)** : demande de stockage associée à un PV.
- **VolumeMount** : emplacement où le stockage est accessible dans le conteneur.
- **ReadWriteOnce** : volume montable en lecture/écriture depuis un seul nœud à la fois (pas nécessairement un seul Pod).

La demande de 1 Gio n'est pas forcément un quota physique strict avec le provisionnement local de Kind. Les PVC sont indépendants : les instances ne partagent pas leurs fichiers. Elles partagent toutefois les ressources physiques de la machine hôte.

### StatefulSet ou Deployment ?

| Propriété | StatefulSet | Deployment |
|---|---|---|
| Maintien et scaling des répliques | Oui | Oui |
| Identité stable des Pods | Oui | Non, par défaut |
| PVC individuel créé automatiquement | Oui, via `volumeClaimTemplates` | Non, pas de mécanisme équivalent intégré |
| Réassociation du PVC individuel après recréation | Oui | À organiser séparément |
| Usage dans notre projet | Leader, Followers | Gateway Nginx |

Un Deployment peut utiliser un PVC. La raison principale du StatefulSet est la gestion automatique de l'identité et du stockage propres à chaque réplique. Si `follower-0` est recréé, il retrouve son PVC et peut reprendre sa réplication. Si la Gateway est recréée, elle n'a aucun état applicatif à restaurer.

Les volumes locaux ne garantissent pas la récupération des données si le nœud ou le cluster est détruit.

## 7. Gateway Nginx

`gateway.yaml` contient une ConfigMap, un Deployment et un Service NodePort.

### 7.1. ConfigMap : routage HTTP

La ConfigMap `gateway-config` contient le fichier `default.conf` :

```nginx
map "$request_method:$uri" $backend {
    default leader.default.svc.cluster.local:8000;
    ~^GET:/documents(/[^/]+)?$ followers.default.svc.cluster.local:8000;
    ~^GET:/indexes$ followers.default.svc.cluster.local:8000;
    ~^GET:/search$ followers.default.svc.cluster.local:8000;
}

server {
    listen 8080;
    resolver kube-dns.kube-system.svc.cluster.local valid=5s ipv6=off;

    location / {
        proxy_pass http://$backend;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Connection close;
    }
}
```

Le `map` associe la méthode HTTP et l'URI au backend. `$uri` ne contient pas la query string, ce qui permet notamment à `GET /search?champ=Score&valeur=29` de correspondre à `GET:/search`.

| Requête | Destination |
|---|---|
| `GET /documents` | Followers |
| `GET /documents/42` | Followers |
| `GET /indexes` | Followers |
| `GET /search?champ=Score&valeur=29` | Followers |
| `POST /documents` | Leader |
| `PATCH /documents/42` | Leader |
| `DELETE /documents/42` | Leader |
| `POST /indexes/Score` | Leader |
| `POST /compact` | Leader |
| `POST /compact/indexes` | Leader |
| `GET /docs`, `GET /health` | Leader (règle par défaut) |

Le `resolver` utilise le DNS du cluster avec une validité de cache de cinq secondes. Il permet de résoudre dynamiquement les backends, notamment si l'IP du Pod Leader change. `proxy_pass` transmet la requête au backend choisi puis renvoie sa réponse au client : Nginx agit comme reverse proxy et non comme redirection HTTP.

Les headers `X-Real-IP`, `X-Forwarded-For` et `X-Forwarded-Proto` propagent des informations sur la connexion. Derrière un autre proxy (comme Caddy), ils ne garantissent pas à eux seuls l'identification du véritable client ou du protocole d'origine.

`Connection close` empêche la réutilisation de la connexion HTTP vers le backend, ce qui favorise une nouvelle sélection du Follower par connexion TCP, au prix d'ouvertures de connexions supplémentaires.

### 7.2. Deployment : exécution de Nginx

Le Deployment `gateway` maintient une réplique de l'image `nginx:stable-alpine`. Il monte la ConfigMap dans le conteneur :

```yaml
volumeMounts:
  - name: config
    mountPath: /etc/nginx/conf.d/default.conf
    subPath: default.conf
    readOnly: true
# Au niveau de la spec du Pod :
volumes:
  - name: config
    configMap:
      name: gateway-config
```

Le volume est issu d'une ConfigMap, non d'un PVC. `subPath` sélectionne le fichier précis à monter. Une modification de la ConfigMap montée ainsi ne se propage pas automatiquement au conteneur existant ; un redémarrage de la Gateway est nécessaire pour prendre en compte la nouvelle configuration.

### 7.3. Service NodePort : accès extérieur

```yaml
apiVersion: v1
kind: Service
metadata:
  name: gateway
spec:
  type: NodePort
  selector:
    app: gateway
  ports:
    - name: http
      port: 8080
      targetPort: 8080
      nodePort: 30080
```

- `nodePort: 30080` : port d'accès sur les nœuds dont le réseau est joignable.
- `port: 8080` : port du Service à l'intérieur du cluster.
- `targetPort: 8080` : port du Pod Nginx ciblé.

Sur le poste local, les nœuds Kind étant des conteneurs Docker, on utilise un port-forward :

```bash
kubectl --context kind-nosql port-forward service/gateway 8080:8080
```

Swagger est alors accessible sur `http://localhost:8080/docs`.

Sur le VPS, Caddy est connecté au réseau Docker de Kind et transmet les requêtes vers `nosql-worker:30080`. Le NodePort ne publie pas automatiquement un port sur la machine hôte de Kind.

### 7.4. Limite concernant le compactage

Les Followers ne sont pas directement exposés aux clients extérieurs. Le compactage passant par la Gateway atteint uniquement le Leader, puisque les deux routes sont des POST et que leur destination est définie par la règle par défaut. Le compactage n'est pas répliqué : il modifie le stockage physique, pas les documents logiques.

Un administrateur Kubernetes peut accéder à un Follower précis :

```bash
kubectl --context kind-nosql port-forward pod/follower-0 8081:8000
```

Puis, dans un autre terminal :

```bash
curl -X POST http://localhost:8081/compact
```

Le compactage automatique local des Followers est une amélioration possible, pas une fonctionnalité actuellement mise en place.

## 8. Kustomize : génération des manifests

Le fichier `k8s/kustomization.yaml` regroupe les ressources et centralise la version de l'image NoSQL :

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - leader-service.yaml
  - leader.yaml
  - followers.yaml
  - gateway.yaml
images:
  - name: ghcr.io/tristanlabonde/projet_dataops
    newTag: "702f8d2e081bdf59b94bb921aea6dc596432b9b5"
```

Le SHA ci-dessus est celui de l'exemple étudié ; il évolue avec les livraisons.

Kustomize lit les fichiers référencés dans `resources` et remplace le tag des images dont le nom correspond à celui indiqué dans `images`.

```yaml
# Manifest source (leader.yaml et followers.yaml)
image: ghcr.io/tristanlabonde/projet_dataops:latest

# Manifest généré par Kustomize
image: ghcr.io/tristanlabonde/projet_dataops:702f8d2e081bdf59b94bb921aea6dc596432b9b5
```

Kustomize ne modifie ni les fichiers source ni les ressources en cours d'exécution. Il génère des manifests personnalisés. L'image Nginx n'est pas modifiée.

```bash
# Visualiser les manifests générés, sans les appliquer
kubectl kustomize k8s/

# Appliquer les manifests générés
kubectl --context kind-nosql apply -k k8s/
```

`cluster.yaml` ne figure pas dans `resources`, car il sert à configurer Kind, et non à créer une ressource Kubernetes dans un cluster existant.

**Pourquoi ne pas utiliser uniquement `latest` ?** Publier une nouvelle image sous le même tag ne change pas le manifest. Argo CD ne détecte donc pas de différence à partir du seul changement de contenu de `latest`. Utiliser un tag correspondant au SHA du commit rend le changement de version visible dans Git et dans le template des Pods. Ce tag est stable tant qu'il n'est pas réécrit dans le registre.

## 9. Argo CD et GitOps

### 9.1. Principe

Le GitOps consiste à utiliser Git comme source de vérité de l'état souhaité de l'application. Argo CD compare cet état avec celui du cluster et applique les changements nécessaires.

Argo CD est une application déployée **dans** le cluster Kubernetes, dans le namespace `argocd`. Ce n'est pas un quatrième nœud, ni un composant du Control Plane. Il n'a pas besoin d'un Pod par nœud : ses composants communiquent avec l'API Server de Kubernetes, qui possède une vision globale du cluster.

Nous avons choisi Argo CD Core pour limiter la consommation de ressources sur le VPS. Cette installation n'inclut pas le serveur d'interface web habituel.

### 9.2. Les composants d'Argo CD Core

| Composant | Responsabilité |
|---|---|
| `argocd-repo-server` | Récupère les configurations du dépôt Git et génère les manifests, notamment avec Kustomize. |
| `argocd-application-controller` | Compare les manifests souhaités avec les ressources réelles et orchestre leur synchronisation. |
| `argocd-redis` | Fournit un cache interne pour réduire les opérations redondantes. |

Redis ne contient pas les documents de notre base NoSQL. Argo CD ne participe ni au traitement des requêtes clientes ni à la réplication des données.

```mermaid
flowchart TD
    Git[GitHub - branche main]
    subgraph Argo[Namespace argocd]
        Repo[Repo Server]
        Controller[Application Controller]
        Redis[(Redis - cache)]
        Controller -->|Demande de manifests| Repo
        Repo -->|Manifests générés| Controller
        Repo <--> Redis
    end
    Repo -->|Récupération Git| Git
    Controller <-->|Consultation et application| API[API Server Kubernetes]
    API --> Resources[StatefulSets / Deployment / Services / ConfigMap]
```

Une panne d'Argo CD peut interrompre les mises à jour automatiques, mais les Pods de notre base déjà déployés peuvent continuer à fonctionner indépendamment de lui.

### 9.3. AppProject : autorisations

Le fichier `argocd/project.yaml` définit le périmètre autorisé :

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: nosql
  namespace: argocd
spec:
  description: Projet NoSQL DataOps
  sourceRepos:
    - https://github.com/tristanlabonde/projet_dataops.git
  destinations:
    - namespace: default
      server: https://kubernetes.default.svc
```

`sourceRepos` autorise notre dépôt Git. `destinations` autorise le déploiement des ressources dans le namespace `default` du cluster où Argo CD est installé.

L'AppProject ne surveille aucun dépôt à lui seul et ne déclenche aucun déploiement. Il définit les contraintes auxquelles les Applications du projet doivent se conformer.

### 9.4. Application : synchronisation effective

Le fichier `argocd/application.yaml` définit ce qu'Argo CD doit maintenir :

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: nosql
  namespace: argocd
spec:
  project: nosql
  source:
    repoURL: https://github.com/tristanlabonde/projet_dataops.git
    targetRevision: main
    path: k8s
  destination:
    server: https://kubernetes.default.svc
    namespace: default
  syncPolicy:
    automated:
      prune: false
      selfHeal: true
```

| Champ | Signification |
|---|---|
| `project: nosql` | Référence l'AppProject et ses autorisations. |
| `repoURL` | Dépôt Git à surveiller. |
| `targetRevision: main` | Branche à utiliser. |
| `path: k8s` | Dossier contenant les manifests. |
| `destination` | Cluster et namespace de destination. |
| `automated` | Active la synchronisation automatique. |
| `prune: false` | Ne supprime pas automatiquement les ressources retirées de Git. |
| `selfHeal: true` | Corrige les écarts introduits manuellement dans le cluster. |

Argo CD détecte automatiquement la présence de `kustomization.yaml` dans le dossier `k8s` et demande au Repo Server de générer les manifests avec Kustomize. Il n'est donc pas nécessaire de lui indiquer explicitement le champ `newTag`.

**Exemple de self-healing :** si Git définit deux Followers et que l'on passe manuellement à cinq avec `kubectl scale`, Argo CD peut rétablir les deux répliques souhaitées. Pour modifier durablement le nombre de Followers dans le cluster géré par Argo CD, il faut modifier `followers.yaml` dans Git.

### 9.5. Installation et configuration réalisées sur le VPS

Les commandes ci-dessous reprennent les étapes utilisées pour installer Argo CD Core, une fois le cluster Kind et le Secret de réplication créés. Elles ne sont pas à réexécuter si Argo CD est déjà installé.

```bash
kubectl --context kind-nosql create namespace argocd

kubectl --context kind-nosql apply \
  --server-side \
  --force-conflicts \
  -n argocd \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/core-install.yaml
```

`--server-side` utilise le mécanisme Server-Side Apply ; `--force-conflicts` force la résolution de conflits de propriété des champs. L'URL `stable` est celle utilisée lors de notre installation : elle peut évoluer. Pour une installation strictement reproductible, il faudrait épingler une version précise d'Argo CD.

Après l'installation des CRD et des composants :

```bash
kubectl --context kind-nosql apply -f argocd/project.yaml
kubectl --context kind-nosql apply -f argocd/application.yaml
```

Nous avons créé explicitement l'AppProject `nosql` car notre installation Core ne disposait pas du projet `default` attendu initialement.

Pour accélérer la détection des modifications Git, nous avons modifié la ConfigMap `argocd-cm` :

```bash
kubectl --context kind-nosql patch configmap argocd-cm -n argocd \
  --type merge \
  -p '{"data":{"timeout.reconciliation":"30s","timeout.reconciliation.jitter":"0s"}}'

kubectl --context kind-nosql rollout restart statefulset argocd-application-controller -n argocd
kubectl --context kind-nosql rollout restart deployment argocd-repo-server -n argocd
```

L'intervalle de réconciliation configuré est de 30 secondes, sans jitter supplémentaire. Cela ne garantit pas une durée totale de déploiement de 30 secondes : la récupération Git, la génération des manifests, le téléchargement des images et le redémarrage des Pods peuvent prendre plus de temps.

### 9.6. États de l'application

```bash
kubectl --context kind-nosql get applications -n argocd
```

| État | Signification |
|---|---|
| `Synced` | Les ressources correspondent à l'état souhaité. |
| `OutOfSync` | Une différence est détectée. |
| `Healthy` | Les ressources sont considérées saines par Argo CD. |
| `Progressing` | Des ressources sont en cours de déploiement. |
| `Degraded` | Une ressource présente un problème. |

La synchronisation et la santé sont deux notions distinctes. Dans notre projet, `Healthy` ne garantit pas que tous les Followers sont à jour : aucun contrôle de santé spécifique au retard de réplication n'est configuré.

## 10. Pipeline GitHub Actions (CI/CD)

Le workflow `.github/workflows/ci.yml` est organisé autour de trois jobs : `test`, `build` et `deploy`.

### 10.1. Job `test` : intégration continue

Le runner GitHub Actions récupère le code, installe Python 3.12 et les dépendances de `requirements.txt`, puis lance pytest.

Les tests vérifient notamment le CRUD, les index et la réplication. Le chemin Python inclut le dossier `src` pour permettre l'import des modules.

```bash
python -m pip install -r requirements.txt
PYTHONPATH=src python -m pytest -v
```

Le job `build` dépend de la réussite de `test` (`needs: test`). Une modification qui échoue aux tests ne poursuit donc pas cette chaîne de publication.

### 10.2. Job `build` : construction et publication de l'image

GitHub Actions construit l'image depuis le `Dockerfile`. Notre image contient Python, les dépendances, le code source et la commande de démarrage d'Uvicorn/FastAPI sur le port 8000.

Le build associe deux tags à l'image : le SHA du commit et `latest`.

```bash
docker build \
  --label org.opencontainers.image.source=https://github.com/${{ github.repository }} \
  -t "$IMAGE_NAME:${{ github.sha }}" \
  -t "$IMAGE_NAME:latest" .
```

Dans le workflow, `IMAGE_NAME` vaut `ghcr.io/tristanlabonde/projet_dataops`. Sur un push vers `main`, le runner s'authentifie auprès de GitHub Container Registry (GHCR) avec le `GITHUB_TOKEN` et publie les deux tags. L'autorisation `packages: write` est nécessaire, ainsi que l'accès du workflow au package.

GHCR stocke les images Docker ; GitHub stocke le code source et les manifests. Ce sont deux rôles distincts.

### 10.3. Job `deploy` : mise à jour de la configuration Git

Ce job s'exécute après `build`, sur un push vers `main`, avec l'autorisation `contents: write`. Il ne se connecte pas au VPS et n'exécute pas de commande Kubernetes.

Son rôle est de modifier `newTag` dans `k8s/kustomization.yaml` afin que le cluster utilise précisément l'image qui vient d'être publiée.

Extrait de la logique du job :

```bash
if [ "$(git rev-parse HEAD)" != "$GITHUB_SHA" ]; then
    echo "A newer commit exists, skipping deployment."
    exit 0
fi

sed -i "s/newTag:.*/newTag: \"$GITHUB_SHA\"/" k8s/kustomization.yaml

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add k8s/kustomization.yaml

if git diff --cached --quiet; then
    exit 0
fi

git commit -m "Deploy image $GITHUB_SHA"
git push origin main
```

Explications :

- Le job récupère la branche `main` et vérifie que son dernier commit correspond toujours à celui qu'il vient de construire. Cela évite de déployer une version devenue obsolète avant cette vérification ; un push concurrent ultérieur peut toutefois faire échouer le push Git.
- `sed` remplace la ligne `newTag` par le SHA du commit.
- Git est configuré pour que le commit de déploiement soit attribué au bot GitHub Actions.
- `git diff --cached --quiet` évite de créer un commit vide.
- Le commit et le push enregistrent la nouvelle version souhaitée dans Git.

Le push réalisé avec le `GITHUB_TOKEN` du workflow ne déclenche normalement pas un nouveau workflow `push`, ce qui évite une boucle de builds dans notre configuration.

Il faut également tenir compte de ce commit automatique lorsqu'on travaille en local : la branche distante peut contenir un commit supplémentaire à récupérer avant un nouveau push.

## 11. Déroulement complet d'une mise à jour

```mermaid
sequenceDiagram
    participant Dev as Développeur
    participant Git as GitHub
    participant CI as GitHub Actions
    participant Reg as GHCR
    participant Repo as Argo CD Repo Server
    participant Ctrl as Argo CD Controller
    participant API as Kubernetes API
    participant Nodes as Kubelet / Containerd

    Dev->>Git: Push du code sur main
    Git->>CI: Déclenchement du workflow
    CI->>CI: Job test - pytest
    CI->>CI: Job build - docker build
    CI->>Reg: Push image SHA et latest
    CI->>Git: Job deploy - commit du nouveau newTag
    Ctrl->>Repo: Demande de génération des manifests
    Repo->>Git: Récupération de main / k8s
    Repo->>Repo: Kustomize - remplacement du tag
    Repo-->>Ctrl: Manifests souhaités
    Ctrl->>API: Lecture des ressources actuelles
    API-->>Ctrl: État réel des StatefulSets
    Note over Ctrl: Différence d'image détectée
    Ctrl->>API: Synchronisation des manifests
    Note over API: Le StatefulSet Controller organise le rolling update
    API-->>Nodes: Nouveaux Pods à exécuter
    Nodes->>Reg: Récupération de l'image du SHA demandé
    Nodes->>Nodes: Démarrage avec les PVC existants
```

### Exemple concret

Supposons que le cluster utilise actuellement le tag `702f8d2e...` et qu'un développeur pousse une nouvelle version du code dont le SHA est `a831f240...` (exemple fictif).

1. GitHub Actions teste et construit le code.
2. L'image `a831f240...` est publiée sur GHCR.
3. Le job `deploy` remplace `newTag` dans Git par `a831f240...`.
4. Argo CD détecte le changement lors de la réconciliation. Il peut aussi avoir observé le premier push, mais celui-ci ne déclenche pas à lui seul une mise à jour d'image si les manifests restent inchangés.
5. Le Repo Server exécute Kustomize, qui génère les manifests avec le nouveau tag.
6. L'Application Controller compare ces manifests avec les StatefulSets du cluster et constate que leur template de Pod contient une image différente.
7. Argo CD applique les manifests via l'API Kubernetes.
8. Le StatefulSet Controller organise le remplacement des Pods ; le Scheduler place les nouveaux Pods selon leurs contraintes.
9. Le Kubelet demande au runtime de récupérer l'image et de démarrer les conteneurs. Les PVC sont réutilisés.
10. Les Followers reprennent leur synchronisation à partir de leur dernière séquence appliquée, si leurs fichiers sont intacts.

### Qui modifie quoi ?

| Composant | Action | Ce qu'il ne fait pas |
|---|---|---|
| GitHub Actions | Construit l'image et écrit `newTag` dans Git. | Ne déploie pas directement sur le VPS. |
| Kustomize | Transforme les manifests en mémoire. | Ne modifie pas les fichiers YAML sources ni le cluster. |
| Argo CD | Compare et applique les manifests au cluster. | Ne construit pas et ne télécharge pas lui-même l'image. |
| StatefulSet Controller | Orchestre la mise à jour des Pods. | Ne construit pas l'image Docker. |
| Kubelet / Containerd | Récupèrent l'image et exécutent les conteneurs. | Ne choisissent pas la version dans Git. |

**Kustomize prépare, Argo CD applique, Kubernetes exécute.**

Pour reproduire conceptuellement les deux étapes de génération et d'application :

```bash
kubectl kustomize k8s/ > manifests.yaml
kubectl --context kind-nosql apply -f manifests.yaml
```

Argo CD réalise cette logique via ses composants et l'API Kubernetes, sans avoir besoin d'exécuter littéralement ces deux commandes.

Une mise à jour de l'image entraîne un changement du template de Pod et donc un rolling update. Le Leader n'ayant qu'une réplique, une interruption temporaire des écritures est possible. La persistance des PVC ne garantit pas la compatibilité des données avec une nouvelle version du code.

## 12. Initialisation, arrêt et reconstruction du cluster

### 12.1. Scripts de déploiement

`deploy.ps1` sert au déploiement local sous Windows et `deploy.sh` au déploiement sous Linux/VPS. Leur logique initiale est la suivante :

1. Vérifier si le cluster Kind `nosql` existe, et le créer si nécessaire.
2. Créer le Secret `replication-secret` s'il n'existe pas, avec un token partagé aléatoire.
3. Appliquer les manifests du Leader, des Followers et de la Gateway.
4. Redémarrer les workloads et attendre la fin de leur déploiement.
5. Afficher les Pods, les PVC et les Services. En local, le script ouvre également le port-forward de la Gateway.

Les scripts étudiés utilisaient `kubectl apply -f` sur les fichiers individuels, donc le tag `latest`. L'utilisation de `kubectl apply -k k8s/` permettrait de prendre en compte le tag de Kustomize. Sur un cluster géré par Argo CD, il est préférable de laisser Git définir durablement la version déployée pour éviter des changements concurrents.

### 12.2. Arrêt ou suppression

```bash
# Arrêt des conteneurs Kind, sans les supprimer
docker stop nosql-control-plane nosql-worker nosql-worker2

# Redémarrage
docker start nosql-control-plane nosql-worker nosql-worker2
```

Lors d'un arrêt normal, les conteneurs des nœuds et leurs données locales sont conservés. Après le redémarrage, les Pods et Argo CD peuvent reprendre leur fonctionnement.

La commande suivante est en revanche destructive :

```bash
kind delete cluster --name nosql
```

Elle supprime le cluster et ses nœuds. Avec notre stockage local Kind, les données persistantes hébergées dans ces nœuds sont perdues. Il faut recréer le cluster, le Secret et Argo CD, puis réappliquer l'AppProject et l'Application. Git permet de reconstruire les manifests, mais ne contient pas les données de la base.

Une sauvegarde externe est nécessaire pour restaurer les documents et leur historique après la destruction du cluster. La réplication locale n'est pas une sauvegarde externe.

### 12.3. Commandes de vérification utiles

```bash
# Nœuds et répartition des Pods
kubectl --context kind-nosql get nodes
kubectl --context kind-nosql get pods -A -o wide

# Ressources de la base
kubectl --context kind-nosql get statefulsets,deployments,services -n default
kubectl --context kind-nosql get pvc -n default

# Composants et état d'Argo CD
kubectl --context kind-nosql get pods -n argocd -o wide
kubectl --context kind-nosql get applications -n argocd

# Manifests que Kustomize générera
kubectl kustomize k8s/

# Image réellement demandée par le StatefulSet Leader
kubectl --context kind-nosql get statefulset leader -n default \
  -o jsonpath='{.spec.template.spec.containers[0].image}'
```

L'API ajoute des headers `X-Pod-Name` et `X-Role` aux réponses, ce qui permet d'identifier le Pod qui a traité une requête et de vérifier expérimentalement la répartition des lectures.

## 13. Limites et pistes d'amélioration

| Limite actuelle | Conséquence | Amélioration possible |
|---|---|---|
| Leader unique | Goulot d'étranglement des écritures ; pas de failover automatique. | Élection de Leader et protocole de réplication adapté. |
| Réplication asynchrone | Une lecture peut retourner un état ancien. | Exposer et contrôler le retard des Followers. |
| Absence de readinessProbe de synchronisation | Un nouveau Follower peut recevoir du trafic avant son rattrapage. | Vérifier l'état de synchronisation avant son admission dans le Service. |
| Historique complet du journal conservé | Croissance de l'espace disque et de la mémoire, rattrapage coûteux. | Snapshots périodiques et rétention avec gestion des séquences. |
| Compactage uniquement accessible sur le Leader via la Gateway | Pas de maintenance automatique des Followers. | Compactage périodique local sur chaque instance. |
| Une seule Gateway | Point de défaillance du point d'entrée applicatif. | Plusieurs répliques de Gateway. |
| ConfigMap montée avec `subPath` | Pas de rechargement automatique lors d'un changement de configuration Nginx. | Déclencher un rollout lors d'un changement de configuration. |
| Stockage local et VPS unique | Vulnérabilité à la perte d'un nœud ou du VPS. | Sauvegardes externes et infrastructure sur plusieurs machines. |
| Déploiement Core et Secret initialisés manuellement | Argo CD ne peut pas reconstruire seul un cluster détruit. | Automatiser le bootstrap de l'infrastructure. |
| Données et journal non transactionnels | Une panne entre l'écriture locale et la journalisation peut créer une divergence. | Mécanisme de persistance et de récupération atomique. |

Ces pistes ne sont pas des fonctionnalités déjà implémentées.

## 14. Synthèse pour la soutenance

Notre architecture repose sur trois niveaux distincts :

- **Applicatif :** un Leader reçoit les écritures ; les Followers récupèrent le journal par Pull asynchrone et servent les lectures. Nginx fournit un point d'entrée commun.
- **Infrastructure :** Kubernetes orchestre les Pods et leurs volumes. Les StatefulSets maintiennent les identités et le stockage individuel ; les Services fournissent la découverte réseau et le load balancing. Kind permet d'exécuter cette architecture multi-nœuds sur un même VPS.
- **CI/CD et GitOps :** GitHub Actions teste le code, construit et publie une image versionnée, puis modifie le tag dans Git. Argo CD détecte cette nouvelle configuration, utilise Kustomize pour générer les manifests et les applique au cluster. Kubernetes orchestre la mise à jour des conteneurs.

Le principal intérêt est de séparer la logique de la base de données, l'orchestration Kubernetes et le déploiement continu. Une nouvelle version peut être livrée sans connexion SSH manuelle au VPS, tandis que le stockage individuel des instances est conservé lors des mises à jour normales.

---

*Documentation établie à partir des fichiers YAML et des choix de configuration étudiés ensemble. Les extraits de la pipeline et les commandes d'installation reprennent les étapes discutées ; le dépôt distant et l'état réel du VPS n'ont pas été réinspectés pour cette rédaction. Les diagrammes Mermaid décrivent l'architecture logique, non le placement exact des Pods à un instant donné.*
