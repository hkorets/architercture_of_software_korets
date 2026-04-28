# Lab 5 Report - Microservices with Consul (Service Discovery + Config KV)

## 1. GitHub repository

- Repository: `https://github.com/hkorets/architercture_of_software_korets`
- Branch: `micro_consul`


## 2. Реалізація вимог Lab 5

- Всі мікросервіси (`facade-service`, `logging-service`, `counter-service`) динамічно реєструються у Consul при старті.
- `facade-service` отримує адреси `logging-service` та `counter-service` через Consul API (`health.service(..., passing=True)`), без статичних адрес у коді.
- Налаштування Hazelcast для `logging-service` читаються з Consul KV (`config/hazelcast/*`).
- Налаштування Message Queue (Hazelcast queue) для `facade-service` і `counter-service` читаються з Consul KV (`config/mq/*`).
- Продемонстровано зміну статусу інстансу при відключенні і перенаправлення запитів на працюючі інстанси.

## 3. Підняття системи (термінальний вивід)

```bash
docker-compose up --build -d
docker-compose ps
```

```text
NAME                IMAGE                                                STATUS                  PORTS
consul              hashicorp/consul:1.21                                Up 5 minutes            0.0.0.0:18500->8500/tcp
counter-service     architercture_of_software_korets-counter-service     Up Less than a second   0.0.0.0:18002->5002/tcp
facade-service      architercture_of_software_korets-facade-service      Up Less than a second   0.0.0.0:18000->5000/tcp
logging-service-1   architercture_of_software_korets-logging-service-1   Up Less than a second   5001/tcp
logging-service-2   architercture_of_software_korets-logging-service-2   Up Less than a second   5001/tcp
logging-service-3   architercture_of_software_korets-logging-service-3   Up Less than a second   5001/tcp
hazelcast-1         hazelcast/hazelcast:5.2.1                            Up 5 minutes            5701/tcp
hazelcast-2         hazelcast/hazelcast:5.2.1                            Up 3 days               5701/tcp
hazelcast-3         hazelcast/hazelcast:5.2.1                            Up 4 days               5701/tcp
postgres            postgres:15                                          Up 6 days               5432/tcp
```

## 4. Реєстрація сервісів і KV у Consul (термінальний вивід)

```bash
curl -s http://localhost:18500/v1/catalog/services
curl -s http://localhost:18500/v1/health/service/logging-service
curl -s http://localhost:18500/v1/health/service/counter-service
curl -s 'http://localhost:18500/v1/kv/config/?recurse'
```

```text
=== CONSUL SERVICES ===
{
    "consul": [],
    "counter-service": [],
    "facade-service": [],
    "logging-service": []
}

=== CONSUL LOGGING HEALTH ===
... "ID": "logging-service-1", "Address": "logging-service-1", "Port": 5001, ... "Status": "passing" ...
... "ID": "logging-service-2", "Address": "logging-service-2", "Port": 5001, ... "Status": "passing" ...
... "ID": "logging-service-3", "Address": "logging-service-3", "Port": 5001, ... "Status": "passing" ...

=== CONSUL COUNTER HEALTH ===
... "ID": "counter-service", "Address": "counter-service", "Port": 5002, ... "Status": "passing" ...

=== CONSUL KV CONFIG ===
"Key": "config/hazelcast/cluster_name", "Value": "ZGV2"
"Key": "config/hazelcast/members", "Value": "aGF6ZWxjYXN0LTE6NTcwMSxoYXplbGNhc3QtMjo1NzAxLGhhemVsY2FzdC0zOjU3MDE="
"Key": "config/mq/cluster_name", "Value": "ZGV2"
"Key": "config/mq/hazelcast_members", "Value": "aGF6ZWxjYXN0LTE6NTcwMSxoYXplbGNhc3QtMjo1NzAxLGhhemVsY2FzdC0zOjU3MDE="
"Key": "config/mq/queue_name", "Value": "Y291bnRlcl91cGRhdGVz"
```

## 5. POST/GET експеримент (термінальний вивід)

```bash
curl -s -X POST http://localhost:18000/reset
for i in {1..10}; do
  curl -s -X POST http://localhost:18000/transaction \
    -H 'Content-Type: application/json' \
    -d "{\"user_id\":\"alice\",\"amount\":$i}"
done
curl -s http://localhost:18000/user/alice
curl -s http://localhost:18000/accounts
curl -s http://localhost:18000/metrics
```

```text
=== RESET ===
{"status":"reset"}

=== POST x10 ===
{"amount":1,"delivery":"queued","status":"accepted",...,"user_id":"alice"}
...
{"amount":10,"delivery":"queued","status":"accepted",...,"user_id":"alice"}

=== GET /user/alice ===
{"balance":55,"counter_available":true,"transaction_count":10,...,"user_id":"alice"}

=== GET /accounts ===
{"balances":{"alice":55},"counter_available":true,"total_accounts":1}

=== METRICS ===
{"counter_service_time_ms":28.912782669067383,"logging_service_time_ms":129.6999454498291,"total_time_ms":158.61272811889648}
```

## 6. Відмовостійкість (відключення інстансу) - термінальний вивід

```bash
docker stop logging-service-2
sleep 12
curl -s http://localhost:18500/v1/health/checks/logging-service | jq -r '.[] | select(.ServiceID=="logging-service-2") | .Status + " | " + .Output'
curl -s 'http://localhost:18500/v1/health/service/logging-service?passing=1' | jq -r '.[].Service.ID'

# POST/GET while instance is down
for i in {11..15}; do
  curl -s -X POST http://localhost:18000/transaction \
    -H 'Content-Type: application/json' \
    -d "{\"user_id\":\"alice\",\"amount\":$i}"
done
curl -s http://localhost:18000/user/alice | jq '{user_id,balance,transaction_count,counter_available}'

docker start logging-service-2
sleep 12
curl -s 'http://localhost:18500/v1/health/service/logging-service?passing=1' | jq -r '.[].Service.ID'
```

```text
=== CONSUL CHECK STATUS while stopped ===
critical | Get "http://logging-service-2:5001/health": dial tcp: lookup logging-service-2 on 127.0.0.11:53: no such host

=== PASSING instances only ===
logging-service-1
logging-service-3

=== POST after stop ===
{"amount":11,"delivery":"queued","status":"accepted",...,"user_id":"alice"}
...
{"amount":15,"delivery":"queued","status":"accepted",...,"user_id":"alice"}

=== GET /user/alice after stop ===
{
  "user_id": "alice",
  "balance": 120,
  "transaction_count": 15,
  "counter_available": true
}

=== PASSING instances after restart ===
logging-service-1
logging-service-2
logging-service-3
```

Висновок: при падінні одного інстансу `logging-service` Consul переводить його в `critical`, а `facade-service` продовжує роботу через `passing` інстанси.

## 7. Вміст консолі сервісів (термінальний вивід)

Команда:

```bash
docker-compose logs --tail=25 facade-service
docker-compose logs --tail=20 logging-service-1
docker-compose logs --tail=20 logging-service-2
docker-compose logs --tail=20 logging-service-3
docker-compose logs --tail=25 counter-service
docker-compose logs --tail=20 consul
```

Фрагменти виводу:

```text
facade-service  | ... "GET /health HTTP/1.1" 200 -
logging-service-1  | ... "GET /health HTTP/1.1" 200 -
logging-service-2  | ... "GET /health HTTP/1.1" 200 -
logging-service-3  | ... "GET /health HTTP/1.1" 200 -
counter-service  | ... "GET /health HTTP/1.1" 200 -
consul  | ... Check status updated: check=service:logging-service-2 status=passing
consul  | ... Check status updated: check=service:counter-service status=passing
consul  | ... Check status updated: check=service:facade-service status=passing
```

## 8. Тестування продуктивності (реальний запуск)

Запуск:

```bash
cd client
python3 load_test.py http://localhost:18000
```

Ключовий вивід:

```text
SCENARIO 1: 10 clients, 10000 transactions each
...
SCENARIO 1 RESULTS
Total time: 236.11 seconds
Total transactions: 100,000
Requests/second: 423.54
Successful: 100,000 | Failed: 0
Logging service time: 1089812.12 ms
Counter service time: 580019.21 ms
Accuracy: PASS

SCENARIO 2: 10 clients, 10000 transactions each (same account)
...
SCENARIO 2 RESULTS
Total time: 254.49 seconds
Total transactions: 100,000
Requests/second: 392.94
Successful: 100,000 | Failed: 0
Logging service time: 1286058.76 ms
Counter service time: 580246.43 ms
Accuracy: PASS
```

## 9. Порівняльна таблиця (Task 1 vs Task 3 vs Task 5)

Примітка: у репозиторії відсутні підтверджені числові виміри Task 1, а в `LAB3_REPORT.md` наведені демонстраційні приклади. Тому нижче вказані доступні фактичні значення для Task 5 і прикладові значення для Task 3.

| Test scenarios | Task 1 (in-mem) | Task 3 (DB) | Task 5 (final, Consul) |
|---|---:|---:|---:|
| 10 accounts - Total time | N/A | 12.34 s (example from LAB3 report) | **236.11 s** |
| 10 accounts - logging-service contribution | N/A | 123.45 ms (example) | **1,089,812.12 ms** |
| 10 accounts - counter-service contribution | N/A | 456.78 ms (example) | **580,019.21 ms** |
| 1 account - Total time | N/A | 10.12 s (example from LAB3 report) | **254.49 s** |
| 1 account - logging-service contribution | N/A | N/A | **1,286,058.76 ms** |
| 1 account - counter-service contribution | N/A | N/A | **580,246.43 ms** |

## 10. Підсумок

Lab 5 виконано на базі **Consul**:
- Service Register/Discovery працює динамічно.
- Відсутні статичні адреси для взаємодії мікросервісів у `facade-service`.
- KV-конфіг для Hazelcast/MQ читається з Consul.
- Продемонстровано зміну статусу інстансу та відмовостійкість при його відключенні.
- Обидва performance-сценарії завершились з `Accuracy: PASS`.
