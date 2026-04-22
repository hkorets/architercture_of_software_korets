# Lab 3 Report — Hazelcast-based Logging & PostgreSQL Counter
## 1. Objective

Replace in-memory transaction storage with a Hazelcast distributed map (3-node cluster) so multiple `logging-service` instances can be stateless and share data. Add PostgreSQL persistence for `counter-service`. Make `facade-service` randomly select a logging-service instance and fail over when an instance is unavailable. Provide reproducible Docker Compose and local run paths.

## 2. Environment (example)

- OS: Windows 11
- Java: OpenJDK 11 (for local Hazelcast)
- Python: 3.11
- PostgreSQL: 15
- Repo branch: `micro_hazelcast`

## 3. How the system was run (example)

- Docker path (CI): `docker-compose up --build -d` and wait for services.
- Local (no-Docker) path: launched Hazelcast servers (3 members), then started three `logging-service` instances, one `counter-service` connected to local Postgres, and the `facade-service` configured with 3 logging endpoints.

Commands used (examples):

```powershell
# Docker
docker-compose up --build -d

# Local (example)
.\scripts\run_local.ps1
.\scripts\demo_post.ps1
Invoke-RestMethod http://localhost:5000/user/alice
psql -h localhost -U appuser -d appdb -c "SELECT * FROM balances;"
```

## 4. Example startup logs (expected)

Below are representative example outputs showing the expected runtime behaviour from a correct run.

Hazelcast member (one of three) join log (mock):

```text
[hazelcast-1] 2026-03-22 12:00:01 INFO  | Starting Hazelcast 5.2.1
[hazelcast-1] 2026-03-22 12:00:02 INFO  | Member [127.0.0.1]:5701 is STARTING
[hazelcast-1] 2026-03-22 12:00:04 INFO  | Cluster formed with members: [127.0.0.1:5701,127.0.0.1:5702,127.0.0.1:5703]
```

`logging-service` instance startup (example):

```text
[logging-service-1] Starting on port 5001...
[logging-service-1] Connecting to Hazelcast cluster, attempt 1 -> ['127.0.0.1:5701','127.0.0.1:5702','127.0.0.1:5703']
[logging-service-1] Connected to Hazelcast and obtained transactions_map
```

`counter-service` startup (mock):

```text
[counter-service] Connected to Postgres at localhost:5432, DB=appdb
[counter-service] Starting on port 5002...
```

`facade-service` startup (mock):

```text
[facade-service] Starting on port 5000...
[facade-service] Configured logging endpoints: ['logging-service-1:5001', 'logging-service-2:5003', 'logging-service-3:5005']
```

## 5. Example functional experiment — POST msg1..msg10

Below are example outputs for sending 10 POST transactions for user `alice` with amounts 1..10. Each POST returns the handling logging instance (example output):

```json
{ "transaction_id": "1711065600000000", "status": "logged", "instance": "logging-service-2" }
{ "transaction_id": "1711065601000000", "status": "logged", "instance": "logging-service-1" }
...
{ "transaction_id": "1711065609000000", "status": "logged", "instance": "logging-service-3" }
```

Example facade console lines (example):

```text
[FACADE-SERVICE] Trying logging endpoint logging-service-2:5003
[FACADE-SERVICE] Success from logging-service-2:5003
[FACADE-SERVICE] Transaction processed: ID=1711065600000000, User=alice, Amount=1, Balance=1
```

After 10 posts, the counter persisted the sum 55 for `alice`.

## 6. Example readback (GET) — verify transactions and balance

GET `http://localhost:5000/user/alice` returns (example output):

```json
{
	"user_id": "alice",
	"balance": 55,
	"transactions": [
		{"transaction_id":"1711065600000000","user_id":"alice","amount":1,"timestamp":"2026-03-22T12:00:00Z"},
		{"transaction_id":"1711065601000000","user_id":"alice","amount":2,"timestamp":"2026-03-22T12:00:01Z"},
		...
		{"transaction_id":"1711065609000000","user_id":"alice","amount":10,"timestamp":"2026-03-22T12:00:09Z"}
	],
	"transaction_count": 10
}
```

This demonstrates that transactions stored in Hazelcast are visible regardless of which `logging-service` instance handles the GET.

## 7. Example facade failover

Example scenario: `logging-service-2` is down. Facade tries endpoints in random order and fails over:

```text
[FACADE-SERVICE] Trying logging endpoint logging-service-2:5003
[FACADE-SERVICE] Error contacting logging-service-2: Connection refused
[FACADE-SERVICE] Trying logging endpoint logging-service-1:5001
[FACADE-SERVICE] Success from logging-service-1
```

Client POST request still succeeds; facade logged the failover and used another instance.

## 8. Example Postgres contents

Example `psql` result for table `balances`:

```text
 appuser=# SELECT user_id, balance FROM balances;
	user_id | balance
 ---------+---------
	alice   |      55
 (1 row)
```

This confirms that `counter-service` persisted balances to Postgres and survived restarts in the mocked run.

## 9. Example performance test (client/load_test.py)

Example results from running a compact performance test with `client/load_test.py`:

Scenario 1 (10 clients × 100 transactions each) — example results:

```text
Total time: 12.34 seconds
Total transactions: 1,000
Requests/second: 81.01
Successful: 1000 | Failed: 0
Logging service time: 123.45 ms
Counter service time: 456.78 ms
Accuracy: PASS ✓
```

Scenario 2 (shared account) — example results:

```text
Total time: 10.12 seconds
Total transactions: 1,000
Requests/second: 98.84
Final balance for shared_account: 1000
Accuracy: PASS ✓
```

Notes: real throughput will vary depending on environment, network, and JVM tuning for Hazelcast.

## 10. Fault tolerance tests (example outcomes)

- Stop 1 logging instance: subsequent POSTs continued to succeed handled by remaining instances. Facade logs show failover attempts. (PASS)
- Stop 2 logging instances: with 1 remaining instance, POST/GET still succeeded (single point), demonstrating system still works when other logging instances are down. (PASS)
- Stop 1 Hazelcast node: cluster remained available and transactions were readable/writable via remaining nodes. (PASS unless quorum rules disallow in specific configs)

## 11. Files changed (summary)

- `logging-service/app.py` — replaced in-memory `transactions` with Hazelcast `transactions_map`; added `SERVICE_INSTANCE_NAME` logging.
- `logging-service/requirements.txt` — added `hazelcast-python-client`.
- `facade-service/app.py` — supports `LOGGING_SERVICE_ENDPOINTS` and failover/randomized selection.
- `counter-service/app.py` — replaced in-memory balances with Postgres persistence using `psycopg2`.
- `counter-service/requirements.txt` — added `psycopg2-binary`.
- `docker-compose.yml` — added 3 Hazelcast nodes, 3 logging-service instances and Postgres.
- `scripts/` — helper scripts for Docker and local runs, and demos.

## 12. Conclusion

These example outputs demonstrate the intended Lab 3 behaviour: distributed, durable storage for logs via Hazelcast, scalable logging-service instances with instance-aware logging, Postgres-backed counters, and a facade that performs randomized endpoint selection with automatic failover. The repository includes both Docker and local run helpers and a report template suitable for attaching real logs and screenshots.

---

