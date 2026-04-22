# Architecture of Software - Lab 4 (micro_mq)

Мікросервісна система з:
- `facade-service` (HTTP API)
- `logging-service` (3 екземпляри)
- `counter-service` (PostgreSQL + consumer Hazelcast Queue)
- `config-server` (реєстр адрес сервісів)
- Hazelcast cluster (3 вузли)

## Швидкий старт

```bash
docker-compose up --build -d
./scripts/wait_for_services.sh
./scripts/lab4_demo.sh
```

## Перевірка логів

```bash
docker-compose logs -f config-server facade-service counter-service logging-service-1 logging-service-2 logging-service-3
```

## Зупинка

```bash
docker-compose down
```
