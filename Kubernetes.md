cluster.yaml: 
pour Kind, décrit l'infra sur laquelle tourner Kubernetes
demande à Kind de créer trois noeuds: nosql-control-plane pour administrer Kubernetes, faire tourner l'API server
les workers sont des pods

leader-service.yaml:
permet de garder un nom réseau stable
fournit une résolution DNS interne qui permet aux pods du même namespace d'accéder à ce service avec http://leader:8000
selector: permet de dire vers quel pod diriger les connexions

leader.yaml:
StatefulSet: créer un maintenir un ensemble de pods dont l'identité et le stockage doivent être conservés dans le temps
=> différent d'un Deployement car chaque pod possde une identité particulre et doit pouvoir retrouver son propre stockage

replicas: 1 = 1 seul pod pour ce statefulSet
volumeClaimTemplates: définit un modèle de demande de stockage 

followers.yaml:
Headless Service: donner une identité réseau stable à chacun des pods
Service: créer un service avec ClusterIP pour répartir les connexions entre les followers dispos
StatefulSet: 2 replicas
volumeClaimTemplates: pour chaque pod créé, Kubernetes créé une demande stockage (PVC)
puis on monte le volume correspondant dans /app/data dans chaque conteneur

ReadWriteOnce: lecture et ecriture depuis un seul noeud

gateway.yaml:
$request_method: méthode HTTP
$uri: chemin de la requête
=> permet de rediriger vers leader/follower

resolver kube-dns.kube-system.svc.cluster.local valid=5s ipv6=off; : utiliser le serveur DNS de Kubernetes

location / {
    proxy_pass http://$backend;
} => transmettre la requete au service sélectionné

GET localhost:8080/search?champ=age&valeur=22 devient GET followers:8000/search?champ=age&valeur=22

Utilise un deployement pcq pas d'état métier à conserver
