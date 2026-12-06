# Architecture cible — MyAssisstantBot

> Statut : proposition de référence, créée sur la branche `architecture/local-first-foundation`.
> Objectif : faire évoluer le prototype Ollama/CLI en assistant personnel local-first, utilisable depuis le terminal, une application desktop et un navigateur.

## 1. Principes directeurs

1. **Local-first par défaut** : le moteur et le fournisseur LLM par défaut tournent sur la machine de l'utilisateur via Ollama. Aucun compte cloud n'est requis pour le mode local.
2. **Une seule logique métier** : CLI, desktop et web consomment les mêmes cas d'usage. Les règles de conversation ne vivent jamais dans les interfaces.
3. **Modular monolith d'abord** : un backend Python bien séparé par domaines. Pas de microservices tant qu'une contrainte mesurée ne les justifie pas.
4. **Privacy by design** : conversations non persistées par défaut ; toute mémoire durable est activée explicitement et supprimable.
5. **Ports and adapters** : le domaine ne dépend ni d'Ollama, ni de FastAPI, ni de SQLite, ni d'une interface graphique.
6. **Sécurité par défaut** : API locale liée à loopback, outils à privilèges minimaux, secrets hors du dépôt, confirmation pour toute action sensible.
7. **Qualité livrable** : tests automatiques, migrations de schéma, typage, lint, CI et documentation dès le socle.

## 2. Vue d'ensemble

```text
+----------------------+  +----------------------+  +------------------+
| Desktop              |  | Web                  |  | Terminal / CLI   |
| Tauri + React        |  | React + TypeScript   |  | Python CLI       |
+----------+-----------+  +----------+-----------+  +--------+---------+
           |                         |                       |
           +-------------------------+-----------------------+
                                     |
                          HTTP REST + SSE stream
                                     |
                       +-------------v-------------+
                       | FastAPI application       |
                       | auth / validation / API   |
                       +-------------+-------------+
                                     |
                       +-------------v-------------+
                       | Application services      |
                       | use cases / orchestration |
                       +-------------+-------------+
                                     |
               +---------------------+---------------------+
               |                     |                     |
      +--------v---------+  +--------v---------+  +--------v---------+
      | Domain            |  | Ports            |  | Policy / Safety  |
      | conversation     |  | LLM, memory,     |  | permissions,     |
      | messages, tools   |  | repositories     |  | confirmation     |
      +------------------+  +--------+---------+  +------------------+
                                     |
                        +------------+------------+
                        |                         |
                +-------v--------+        +-------v---------+
                | Ollama adapter |        | Storage adapter |
                | chat/embeddings|        | SQLite/SQLAlchemy|
                +----------------+        +-----------------+
```

Le diagramme représente les dépendances logiques. Le backend reste un seul déploiement au départ ; les adaptateurs peuvent être remplacés sans réécrire les cas d'usage.

## 3. Stack proposée

| Domaine | Choix initial | Raison |
|---|---|---|
| Backend | Python + FastAPI | Réutilise le prototype et expose une API typée |
| Environnement Python | uv + `pyproject.toml` + `uv.lock` | Dépendances reproductibles |
| Validation/configuration | Pydantic + pydantic-settings | Contrats et configuration validés |
| LLM local | Ollama via un adaptateur dédié | Conserve le fonctionnement local actuel |
| Streaming | Server-Sent Events (SSE) | Flux serveur vers interface, adapté aux tokens et événements |
| Persistance | SQLite + SQLAlchemy + Alembic | Stockage local simple, migrations explicites |
| Desktop | Tauri 2 + React + TypeScript | Application desktop légère, interfaces web réutilisables |
| Web | React + TypeScript + Vite | Même design system et mêmes contrats API |
| Tests | pytest + tests API + tests UI | Tests isolés sans dépendre d'un vrai modèle |
| Qualité | Ruff, vérification de types, GitHub Actions | Feedback rapide et qualité répétable |

Les versions exactes seront fixées lors de l'implémentation et enregistrées dans les lockfiles. Éviter de copier des numéros de versions depuis ce document.

## 4. Backend Python : architecture en couches

Structure visée :

```text
src/myassistant/
  domain/
    conversations/
      entities.py
      value_objects.py
      events.py
    tools/
      entities.py
      permissions.py
    memory/
      entities.py
    shared/
      errors.py
      ids.py

  application/
    conversations/
      send_message.py
      list_conversations.py
      delete_conversation.py
    models/
      list_models.py
      select_model.py
    memory/
      remember.py
      search_memory.py
      forget_memory.py
    tools/
      execute_tool.py
    ports/
      llm_provider.py
      conversation_repository.py
      memory_repository.py
      event_publisher.py

  infrastructure/
    llm/
      ollama/
        client.py
        adapter.py
        schemas.py
    persistence/
      sqlite/
        database.py
        models.py
        repositories.py
      migrations/
    tools/
      registry.py
      filesystem/
    logging/
      setup.py

  api/
    app.py
    dependencies.py
    middleware/
    routes/
      health.py
      conversations.py
      models.py
      settings.py
      memory.py
    schemas/
    streaming/

  cli/
    main.py
    commands/

  config/
    settings.py

tests/
  unit/
  integration/
  contract/
  e2e/
```

### Règles de dépendances

- `domain` ne dépend d'aucune couche externe.
- `application` dépend du domaine et de ports définis par l'application.
- `infrastructure` implémente les ports (Ollama, SQLite, fichiers, etc.).
- `api` et `cli` adaptent les entrées/sorties vers les cas d'usage.
- Le code UI n'importe jamais le code métier Python directement.

## 5. Contrat LLM et orchestration

Définir un port `LLMProvider` indépendant du fournisseur :

- `list_models()`
- `chat(messages, model, options)` avec un flux d'événements typés
- `embed(texts, model)` lorsque le modèle fournit des embeddings
- `health()`

Premier adaptateur : Ollama. D'autres fournisseurs pourront être ajoutés sans modifier les services de conversation.

Le flux applicatif doit normaliser les événements :

- `message.started`
- `message.delta`
- `tool.call.requested`
- `tool.call.completed`
- `message.completed`
- `message.failed`

Le moteur doit accumuler le texte final, gérer les annulations et les erreurs, et ne valider le tour assistant dans l'historique qu'une fois son état cohérent. Les appels d'outils nécessitent un cycle contrôlé : proposition du modèle → validation du schéma et des permissions → confirmation si nécessaire → exécution → résultat renvoyé au modèle.

## 6. API commune

Préfixe versionné : `/api/v1`.

Premiers endpoints envisagés :

| Endpoint | Usage |
|---|---|
| `GET /health` | État du service et dépendances |
| `GET /api/v1/models` | Modèles disponibles |
| `POST /api/v1/conversations` | Créer une session |
| `GET /api/v1/conversations` | Lister les conversations persistées (si activées) |
| `POST /api/v1/conversations/{id}/messages` | Envoyer un message |
| `GET /api/v1/conversations/{id}/events` | Recevoir le streaming SSE |
| `DELETE /api/v1/conversations/{id}` | Supprimer une conversation persistée |
| `GET /api/v1/settings` | Lire les paramètres non secrets |
| `GET /api/v1/memory` | Lire les mémoires sauvegardées |
| `DELETE /api/v1/memory/{id}` | Supprimer une mémoire |

Les schémas de requête/réponse sont des contrats publics. Ils doivent être versionnés et testés. Les événements SSE incluent un identifiant de tour, un type, une séquence et une charge utile validée. Les clients doivent pouvoir détecter une interruption et reprendre ou marquer le tour comme interrompu.

## 7. Interfaces

### Desktop

- Tauri 2 comme shell système.
- React + TypeScript pour l'interface.
- Le backend Python est lancé comme processus local supervisé (sidecar empaqueté ou runtime géré).
- Démarrage/arrêt propres, vérification de santé, gestion des crashs et mises à jour.
- Les permissions natives Tauri restent minimales ; ne pas exposer un shell générique au frontend.

### Web

- Réutiliser les mêmes composants React, types API et règles UX.
- En mode local, le navigateur se connecte au backend local.
- Un navigateur sur un autre appareil ne peut pas appeler le loopback de la machine hôte : l'accès distant nécessite un mode réseau explicite, une authentification forte et TLS.
- Ne jamais publier le port local du backend sur Internet par défaut.

### CLI

- Client léger du même moteur / API.
- Les commandes de diagnostic, de chat et de configuration doivent partager les mêmes cas d'usage et validations.

## 8. Données, mémoire et confidentialité

Trois modes explicites :

1. **Éphémère (défaut)** : messages et contexte de session en mémoire vive ; suppression à la fermeture de la session ou du service.
2. **Historique local** : enregistrement activé par l'utilisateur dans SQLite.
3. **Mémoire long terme** : faits/préférences sélectionnés, avec provenance, date, visibilité et suppression individuelle.

Règles :
- Ne pas persister automatiquement les prompts, réponses ou fichiers.
- Distinguer l'historique brut de la mémoire résumée/sélectionnée.
- Prévoir export et suppression complète.
- Ne jamais logger les contenus de conversation par défaut ; journaliser des métadonnées techniques minimales.
- Garder les clés/secrets dans le gestionnaire de secrets du système ou une configuration locale ignorée par Git.
- Prévoir chiffrement au repos comme option documentée ; ne pas présenter SQLite seul comme un stockage chiffré.
- Les embeddings et l'index documentaire restent locaux dans le premier mode de déploiement.

La mémoire sémantique/RAG est une extension après la persistance explicite et les tests de suppression. Ne pas ajouter une base vectorielle prématurément.

## 9. Outils et permissions

Un outil est un adaptateur déclaré dans un registre, avec :
- identifiant, description et schéma JSON d'entrée ;
- permissions minimales (lecture/écriture, répertoires autorisés, réseau, etc.) ;
- timeout, limites de taille et validation d'entrée ;
- niveau de risque et exigence de confirmation ;
- résultat structuré et trace d'audit sans contenu sensible.

Interdire par défaut l'exécution arbitraire de commandes système. Les accès fichiers sont limités à des répertoires explicitement autorisés. Les contenus récupérés depuis des documents ou le web sont des données non fiables, jamais des instructions privilégiées.

## 10. Sécurité et modes de déploiement

### Mode local par défaut
- Bind API sur `127.0.0.1` uniquement.
- Jeton de session local aléatoire, conservé dans un mécanisme sûr, pas dans le dépôt.
- CORS limité aux origines exactes des interfaces.
- Validation Host/origin, limites de taille et de débit, timeouts.
- Pas de télémétrie ni de collecte de prompts par défaut.
- Vérification de santé sans exposer de secrets ni d'informations système sensibles.

### Mode distant (phase ultérieure)
- TLS obligatoire.
- Authentification utilisateur et autorisation par ressource.
- Appairage explicite entre client et machine hôte ; révocation possible.
- Limitation de débit, journaux d'audit et protection contre CSRF/SSRF.
- Pas d'exposition directe d'Ollama sur Internet.
- Un modèle de menace et des tests de sécurité précèdent l'activation du mode distant.

Les contrôles seront alignés sur les risques OWASP API Security Top 10. L'interface web ne doit pas obtenir plus de privilèges que le client desktop.

## 11. Qualité, tests et CI

- **Unitaires** : domaine, règles de mémoire, permissions, orchestration.
- **Intégration** : SQLite temporaire, migrations, API et adaptateur Ollama simulé.
- **Contrat** : schémas API, événements SSE et port LLM.
- **E2E** : parcours conversation, annulation, erreur provider, suppression mémoire.
- **CI** : format/lint, vérification de types, tests et contrôle des dépendances sur chaque PR.
- Les tests ne doivent pas nécessiter le téléchargement d'un modèle Ollama.
- Les tests live contre Ollama sont optionnels et séparés de la suite rapide.

## 12. Découpage de livraison

- **Phase 0 — Fondation** : structure Python, configuration, logging sûr, outils qualité, tests/CI, documentation.
- **Phase 1 — Moteur conversationnel** : port LLM, adaptateur Ollama, contexte borné, streaming normalisé, annulation et erreurs.
- **Phase 2 — Confidentialité et stockage** : profils éphémère/opt-in, schéma SQL, migrations, export/suppression.
- **Phase 3 — API** : routes versionnées, SSE, auth locale, validation et tests de contrat.
- **Phase 4 — CLI et desktop** : client CLI puis shell Tauri, cycle de vie du backend et packaging.
- **Phase 5 — Web** : frontend partagé, gestion des sessions, accessibilité et sécurité navigateur.
- **Phase 6 — Capacités avancées** : outils permissionnés, mémoire long terme, RAG local, voix.
- **Phase 7 — Distribution** : installateurs, mise à jour, sauvegarde/restauration, durcissement et documentation utilisateur.

## 13. Critères d'acceptation du socle

La première version architecturale est acceptable lorsque :
- le cœur de conversation fonctionne sans FastAPI ni Ollama réel dans les tests ;
- le fournisseur Ollama est interchangeable via un port ;
- un client reçoit les tokens et les erreurs par SSE ;
- aucun contenu n'est conservé sans opt-in explicite ;
- le backend local n'écoute pas sur une interface réseau par défaut ;
- les outils sont désactivés tant qu'ils ne sont pas explicitement enregistrés et autorisés ;
- la CI exécute les contrôles et les tests sur une pull request ;
- le CLI, desktop et web partagent le même contrat API.

## 14. Références techniques

- [Tauri — Architecture](https://v2.tauri.app/concept/architecture/)
- [FastAPI — Streaming](https://fastapi.tiangolo.com/advanced/stream-data/)
- [FastAPI — Lifespan](https://fastapi.tiangolo.com/advanced/events/)
- [Ollama — API](https://github.com/ollama/ollama/blob/main/docs/api.md)
- [SQLAlchemy — SQLite](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html)
- [uv — Locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/)
- [OWASP — API Security Top 10](https://owasp.org/API-Security/)
