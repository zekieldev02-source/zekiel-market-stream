# zekiel-market-stream

Worker externe du projet Zekiel Trading Bot.

S'abonne aux prix tokens Solana via Birdeye WebSocket, évalue les conditions de sortie
des positions paper ouvertes, et ferme automatiquement via le backend FastAPI.

## Architecture

```
Birdeye WebSocket
  → birdeye_ws_client     (connexion + parsing des messages prix)
  → MarketDataCache        (snapshot mémoire par token)

refresh_loop (périodique)
  → backend_client.get_open_positions()
  → subscription_service.sync()   (abonnements delta)

monitor_loop (périodique)
  → evaluation_service.evaluate() (TP / exit MC)
  → backend_client.close_position()
```

Trois boucles asyncio concurrentes :
- **refresh_loop** : récupère les positions ouvertes + synchronise les subscriptions Birdeye
- **monitor_loop** : évalue les positions contre le cache marché, déclenche les fermetures
- **listen_loop** : maintient la connexion WebSocket avec reconnexion automatique

## Prérequis

- Python 3.12+
- Compte Birdeye avec accès WebSocket
- Backend `zekiel-trading-backend` démarré et accessible

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Remplir .env avec vos valeurs
```

## Configuration (.env)

| Variable | Description |
|---|---|
| `BACKEND_URL` | URL du backend FastAPI |
| `INTERNAL_API_KEY` | Clé partagée avec le backend (`X-Internal-API-Key`) |
| `BIRDEYE_WS_URL` | Endpoint WebSocket Birdeye |
| `BIRDEYE_API_KEY` | Clé API Birdeye |
| `OPEN_POSITIONS_REFRESH_SECONDS` | Fréquence de récupération des positions (défaut : 10) |
| `MONITOR_INTERVAL_SECONDS` | Fréquence d'évaluation des conditions de sortie (défaut : 1) |
| `WS_RECONNECT_SECONDS` | Délai avant reconnexion WebSocket (défaut : 5) |
| `HTTP_TIMEOUT_SECONDS` | Timeout HTTP vers le backend (défaut : 5) |

## Lancement

```bash
python -m app.main
```

## Conditions de sortie évaluées

| Condition | Règle | `close_reason` |
|---|---|---|
| Take Profit | `current_price >= entry_price × take_profit_multiplier` | `tp_hit` |
| Exit Market Cap | `current_market_cap >= exit_market_cap_target` | `exit_mc_hit` |

## Limitations MVP connues

- **market_cap** : non fourni par l'API WebSocket Birdeye dans la réponse standard.
  Le champ est extrait si présent (`marketCap`), sinon `None`.
  La condition `exit_mc_hit` ne se déclenchera que si Birdeye envoie ce champ.
  Enrichissement via REST Birdeye polling prévu pour une prochaine itération.

- **exit_price** : prix exact Birdeye au moment de la fermeture (pas interpolé).

## Extension future

Pour enrichir le market_cap, ajouter une quatrième boucle `_mc_enrichment_loop`
qui poll l'API REST Birdeye (`GET /defi/price`) périodiquement et injecte
les données dans le cache via `cache.update()`.
