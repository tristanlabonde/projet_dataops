# Commandes Kubernetes utiles — NoSQL (Debian)

Commandes à exécuter depuis la racine du projet. Le cluster Kind s'appelle `nosql` et les ressources sont dans le namespace `default`.

## 1. Déployer le projet

```bash
bash deploy.sh
```

Sélectionner le bon contexte si nécessaire :

```bash
kubectl config use-context kind-nosql
```

## 2. Consulter l'état du cluster

```bash
kind get clusters                    # Clusters Kind existants
kubectl get nodes -o wide            # Nœuds du cluster
kubectl get pods -o wide             # Pods, IP et nœuds associés
kubectl get pods -w                  # Suivre les changements d'état
kubectl get services                 # Services et ports
kubectl get statefulsets             # Leader et followers
kubectl get deployments              # Gateway Nginx
kubectl get pvc                      # Demandes de stockage persistant
kubectl get pv                       # Volumes persistants
```

## 3. Accéder à l'API

Ouvrir chaque tunnel dans un terminal séparé et le laisser actif.

```bash
kubectl port-forward service/leader 8000:8000
kubectl port-forward pod/follower-0 8001:8000
kubectl port-forward pod/follower-1 8002:8000
kubectl port-forward service/gateway 8080:8080
```

| Instance | Swagger |
| --- | --- |
| Leader | http://localhost:8000/docs |
| Follower 0 | http://localhost:8001/docs |
| Follower 1 | http://localhost:8002/docs |
| Gateway | http://localhost:8080/docs |

Tester la santé du Leader et comparer les données répliquées :

```bash
curl http://localhost:8000/health
curl http://localhost:8000/documents/1
curl http://localhost:8001/documents/1
curl http://localhost:8002/documents/1
curl -i 'http://localhost:8080/documents?limit=1'
```

Le header `X-Pod-Name` permet d'identifier le Pod qui répond via la Gateway. La réplication étant asynchrone, un follower peut avoir du retard.

Importer les 10 000 premières lignes du XML via le Leader (tunnel 8000 actif) :

```bash
python3 scripts/import_xml.py 'datasets/Posts(1).xml' --limit 10000 --url http://localhost:8000
```

## 4. Diagnostiquer un problème

```bash
kubectl logs leader-0 --tail=100
kubectl logs follower-0 --tail=100
kubectl logs -f follower-1
kubectl logs deployment/gateway --tail=100
kubectl describe pod leader-0
kubectl get events --sort-by=.metadata.creationTimestamp
```

Accéder au terminal d'un conteneur :

```bash
kubectl exec -it leader-0 -- sh
```

## 5. Redémarrer ou redéployer

```bash
kubectl rollout restart statefulset/leader
kubectl rollout restart statefulset/follower
kubectl rollout restart deployment/gateway
kubectl rollout status statefulset/leader --timeout=300s
kubectl rollout status statefulset/follower --timeout=300s
kubectl rollout status deployment/gateway --timeout=300s
```

Tester la recréation automatique d'un follower (son PVC est normalement conservé) :

```bash
kubectl delete pod follower-0
kubectl get pods -w
```

## 6. Modifier le nombre de followers

```bash
kubectl scale statefulset follower --replicas=3
kubectl rollout status statefulset/follower --timeout=300s
kubectl scale statefulset follower --replicas=2
```

Attention : si Argo CD est actif avec `selfHeal`, il peut rétablir le nombre de réplicas défini dans Git. Un nouveau follower peut nécessiter un délai pour se synchroniser.

## 7. Consulter Argo CD (sur le VPS, si installé)

```bash
kubectl get applications -n argocd
kubectl describe application nosql -n argocd
kubectl get pods -n argocd
kubectl annotate application nosql -n argocd argocd.argoproj.io/refresh=hard --overwrite
```

La dernière commande demande une actualisation de l'état de l'application ; elle ne force pas à elle seule un déploiement.

## 8. Arrêter et relancer le cluster Kind

```bash
docker stop nosql-control-plane nosql-worker nosql-worker2
docker start nosql-control-plane nosql-worker nosql-worker2
kubectl get nodes
```

Supprimer complètement le cluster (uniquement si souhaité) :

```bash
kind delete cluster --name nosql
```

**Attention :** la suppression du cluster Kind détruit ses ressources et peut supprimer les données stockées dans ses volumes locaux. Sauvegarder les données utiles avant. Ne pas supprimer les PVC pour un simple redémarrage.

https://nosql-212-227-211-85.sslip.io/docs

