# Architecture of Software - Lab 5 (micro_consul)

Мікросервісна система з:
- `facade-service` (HTTP API)
- `logging-service` (3 екземпляри)
- `counter-service` (PostgreSQL + consumer Hazelcast Queue)
- `consul` (service register, service discovery, KV config)
- Hazelcast cluster (3 вузли)

## Швидкий старт

```bash
docker-compose up --build -d
./scripts/wait_for_services.sh
./scripts/lab4_demo.sh
```

## Consul UI

- UI: `http://localhost:18500`
- Services API: `http://localhost:18500/v1/catalog/services`
- KV API: `http://localhost:18500/v1/kv/config/?recurse`

## Перевірка логів

```bash
docker-compose logs -f consul facade-service counter-service logging-service-1 logging-service-2 logging-service-3
```

## Зупинка

```bash
docker-compose down
```
