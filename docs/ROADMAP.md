# Roadmap — MyAssisstantBot

Cette feuille de route suit l'architecture local-first décrite dans [ARCHITECTURE.md](./ARCHITECTURE.md). Les phases sont séquentielles par dépendance, mais certaines tâches de documentation et d'interface peuvent se dérouler en parallèle.

## Phase 0 — Fondation du dépôt

- [ ] Ajouter un package Python sous `src/myassistant`.
- [ ] Déplacer progressivement la logique actuellement située dans `MyBot.py`, sans casser le prototype.
- [ ] Déclarer le projet dans `pyproject.toml` et générer un `uv.lock`.
- [ ] Ajouter une configuration typée et une validation au démarrage.
- [ ] Ajouter un logging structuré avec redaction et sans prompts/réponses.
- [ ] Ajouter Ruff, contrôle de types, pytest et GitHub Actions.
- [ ] Ajouter `.gitignore`, exemple de configuration sans secret et guide de développement.
- [ ] Garder `MyBot.py` comme point d'entrée de compatibilité jusqu'à la migration du CLI.

**Sortie attendue :** package installable, contrôles locaux reproductibles, CI verte, prototype toujours lançable.

## Phase 1 — Moteur conversationnel indépendant

- [ ] Créer les entités Conversation, Message et Turn.
- [ ] Définir le port `LLMProvider`.
- [ ] Implémenter `OllamaProvider` derrière ce port.
- [ ] Normaliser les événements de streaming.
- [ ] Ajouter limites de contexte, timeout, annulation et erreurs typées.
- [ ] Ajouter un faux provider pour les tests.

**Sortie attendue :** moteur testé sans serveur Ollama réel.

## Phase 2 — Stockage et confidentialité

- [ ] Définir le mode éphémère comme valeur par défaut.
- [ ] Créer les tables et migrations pour l'historique opt-in.
- [ ] Ajouter activation/désactivation de la persistance.
- [ ] Implémenter export, suppression d'une session et purge globale.
- [ ] Concevoir la mémoire long terme comme un module séparé, désactivé par défaut.

**Sortie attendue :** données maîtrisées et testées, sans sauvegarde implicite.

## Phase 3 — API locale

- [ ] Construire FastAPI autour des cas d'usage.
- [ ] Versionner les routes sous `/api/v1`.
- [ ] Exposer le streaming SSE et les événements typés.
- [ ] Ajouter jeton local, CORS strict, validation Host/origin et limites de débit.
- [ ] Lier le serveur à loopback en mode local.
- [ ] Ajouter tests API, contrats et scénarios de déconnexion.

**Sortie attendue :** API stable consommable par plusieurs interfaces.

## Phase 4 — CLI et desktop

- [ ] Remplacer l'accès direct au provider depuis le CLI par les cas d'usage communs.
- [ ] Construire une interface React/TypeScript.
- [ ] Intégrer la coquille Tauri 2.
- [ ] Superviser le cycle de vie du backend Python.
- [ ] Prévoir logs de diagnostic expurgés et arrêt propre.
- [ ] Préparer les packages installables pour les systèmes ciblés.

**Sortie attendue :** application desktop locale avec streaming et configuration.

## Phase 5 — Web

- [ ] Réutiliser les composants et contrats du desktop.
- [ ] Ajouter gestion des sessions, conversations, préférences et erreurs.
- [ ] Ajouter accessibilité clavier et responsive design.
- [ ] Tester les origines, permissions et flux d'authentification.
- [ ] Documenter le mode local puis le futur mode distant.

**Sortie attendue :** web app qui utilise la même API et le même moteur.

## Phase 6 — Capacités avancées

- [ ] Registre d'outils avec schémas, permissions, limites et confirmations.
- [ ] Intégration fichiers dans des répertoires autorisés.
- [ ] Mémoire long terme explicite, avec provenance et suppression.
- [ ] Recherche documentaire / RAG local après validation du modèle de données.
- [ ] Voix : transcription et synthèse via adaptateurs interchangeables.
- [ ] Automatisations limitées, auditables et désactivées par défaut.

**Sortie attendue :** assistant capable d'agir avec des garde-fous.

## Phase 7 — Durcissement et distribution

- [ ] Modèle de menace et revue OWASP.
- [ ] Tests de sécurité et dépendances.
- [ ] Sauvegarde/restauration de la mémoire locale.
- [ ] Mécanisme de mise à jour signé.
- [ ] Mode distant via TLS et authentification forte, après appairage explicite.
- [ ] Guides d'installation, migration, confidentialité et dépannage.

**Sortie attendue :** produit distribuable, maintenable et documenté.

## Règle de livraison

Chaque phase se termine par une pull request ciblée, une CI verte, une note de changement et une mise à jour de la documentation. Ne pas ajouter une fonctionnalité avancée pour compenser une fondation non testée.
