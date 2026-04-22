# Lab 4 Report - Microservices with Messaging Queue

## 1. GitHub repository

- Repository: `https://github.com/hkorets/architercture_of_software_korets`
- Branch: `micro_mq`

## 2. Architecture

### Services
- `facade-service` - HTTP entrypoint (`POST /transaction`, `GET /user/<id>`, `GET /accounts`)
- `logging-service` (x3) - stores transactions in Hazelcast distributed map
- `counter-service` - consumes transaction messages from Hazelcast queue and updates PostgreSQL balances
- `config-server` - service registry (services self-register on startup)
- Hazelcast cluster (3 nodes) - map + queue data structures
- PostgreSQL - durable balances storage

### Messaging flow
1. Client sends `POST /transaction` to `facade-service`
2. Facade writes transaction to `logging-service` (via service discovery from `config-server`)
3. Facade publishes message to Hazelcast queue `counter_updates`
4. `counter-service` consumes queue messages and updates DB asynchronously

### Discovery flow
1. On startup, each microservice registers itself to `config-server` via `POST /register`
2. Before each call to `logging-service` or `counter-service`, facade requests endpoints via `GET /services/<service_name>`
3. If multiple instances exist, facade chooses instance randomly

## 3. Startup commands

```bash
docker-compose up --build -d
./scripts/wait_for_services.sh
```

## 4. Required experiment steps

### 4.1 Send 10 POST transactions (msg1-msg10)

```bash
for i in {1..10}; do
  curl -s -X POST "http://localhost:18000/transaction" \
    -H "Content-Type: application/json" \
    -d "{\"user_id\":\"alice\",\"amount\":$i}" | jq .
done
```

Expected: responses are `202 Accepted` with `delivery: "queued"`.

### 4.2 Show different logging-service instances in logs

```bash
docker-compose logs --since=2m facade-service logging-service-1 logging-service-2 logging-service-3
```

Expected:
- facade logs `Trying logging instance ...`
- logs appear in different `logging-service-*` containers

### 4.3 GET and validate balances

```bash
curl -s http://localhost:18000/user/alice | jq .
```

Expected:
- `transaction_count = 10`
- `balance = 55` (1+2+...+10)

## 5. Fault-tolerance check

### 5.1 Pause counter-service

```bash
docker pause counter-service
```

### 5.2 Continue POST requests (must succeed)

```bash
for i in {11..15}; do
  curl -s -X POST "http://localhost:18000/transaction" \
    -H "Content-Type: application/json" \
    -d "{\"user_id\":\"alice\",\"amount\":$i}" | jq .
done
```

Expected: POST still accepted (messages are queued in Hazelcast).

### 5.3 GET during counter outage

```bash
curl -s http://localhost:18000/user/alice | jq .
```

Expected: `counter_available=false` and `balance=null`.

### 5.4 Resume counter-service and verify queue drain

```bash
docker unpause counter-service
sleep 8
curl -s http://localhost:18000/user/alice | jq .
```

Expected:
- counter logs show queue message processing
- balance becomes correct (for 1..15 => `120`)

## 6. Screenshots to include in protocol

1. `docker-compose ps` with all services running
2. Console/log screenshots of:
- `config-server`
- `facade-service`
- `counter-service`
- `logging-service-1`
- `logging-service-2`
- `logging-service-3`
3. POST responses for msg1-msg10
4. GET response with correct balance
5. Fault tolerance steps:
- `docker pause counter-service`
- POST accepted while paused
- GET with `balance: null`
- GET after unpause with corrected balance

## 7. Helpful one-command demo

```bash
./scripts/lab4_demo.sh
```

## 8. Screenshots (all files from `screenshots/`)

### docker_compose_ps.png
![docker_compose_ps](screenshots/docker_compose_ps.png)

### health.png
![health](screenshots/health.png)

### config_services.png
![config_services](screenshots/config_services.png)

### reset.png
![reset](screenshots/reset.png)

### 10_post_first_part.png
![10_post_first_part](screenshots/10_post_first_part.png)

### 10_post_second_version.png
![10_post_second_version](screenshots/10_post_second_version.png)

### logging_servie_examples.png
![logging_servie_examples](screenshots/logging_servie_examples.png)

### get_check.png
![get_check](screenshots/get_check.png)

### post_with_paused_counter.png
![post_with_paused_counter](screenshots/post_with_paused_counter.png)

### get_with_paused_counter.png
![get_with_paused_counter](screenshots/get_with_paused_counter.png)

### resumed_counter.png
![resumed_counter](screenshots/resumed_counter.png)

### loggs_succesful_service_work.png
![loggs_succesful_service_work](screenshots/loggs_succesful_service_work.png)
