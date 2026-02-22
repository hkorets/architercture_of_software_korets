# Banking Microservices System

A distributed banking system implemented with three microservices communicating via HTTP REST API.

## Architecture Overview

The system consists of three independent microservices:

### 1. **Facade Service** (Port 5000)
- Main entry point for clients
- Orchestrates communication between logging and counter services
- Handles transaction processing and account queries
- Tracks performance metrics for logging and counter services

### 2. **Logging Service** (Port 5001)
- Stores all transactions in memory using a hash table (transaction_id as key)
- Provides transaction history retrieval
- Responds to logging requests from facade service

### 3. **Counter Service** (Port 5002)
- Maintains account balances in memory using a hash table (user_id as key)
- Performs deposit/withdrawal operations
- Returns current balance for specific users or all accounts

## System Requirements

- Docker
- Docker Compose
- Python 3.11+ (for direct testing without Docker)
- curl (for manual API testing)

## Installation & Setup

### Option 1: Using Docker Compose (Recommended)

```bash
docker-compose up --build
```

This will start all services on:
- Facade Service: http://localhost:5000
- Logging Service: http://localhost:5001
- Counter Service: http://localhost:5002

### Option 2: Running Locally (Development)

```bash
# Start each service in separate terminals
cd facade-service && pip install -r requirements.txt && python app.py
cd logging-service && pip install -r requirements.txt && python app.py
cd counter-service && pip install -r requirements.txt && python app.py
```

## API Endpoints

### POST /transaction
Create a transaction

Request: `{"user_id": "alice", "amount": 1000}`

Response: `{"transaction_id": "...", "timestamp": "...", "user_id": "alice", "amount": 1000, "balance": 1000}`

### GET /user/{user_id}
Get user balance and transactions

### GET /accounts
Get all account balances

### GET /metrics
Get performance metrics

### POST /metrics/reset
Reset performance metrics

### POST /reset
Reset entire system

## Manual Testing

```bash
# Create transaction
curl -X POST "http://localhost:5000/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "alice", "amount": 1000}'

# Get user info
curl -X GET "http://localhost:5000/user/alice"

# Get all accounts
curl -X GET "http://localhost:5000/accounts"

# Get metrics
curl -X GET "http://localhost:5000/metrics"
```

## Performance Testing

Install test requirements:

```bash
cd client
pip install -r requirements.txt
python load_test.py
```

This runs:
1. **Quick Functionality Test**: 3 users with sample transactions
2. **Scenario 1**: 10 clients × 10,000 transactions each to their own accounts
   - Expected: Each account has balance of 10,000
3. **Scenario 2**: 10 clients × 10,000 transactions each to the same account
   - Expected: Shared account has balance of 100,000

The test measures:
- Total execution time
- Requests per second
- Time spent in logging-service and counter-service

## Service Communication Flow

**POST Transaction Flow:**
- Client → Facade Service
- Facade Service generates transaction_id and timestamp
- Sends POST to Logging Service (stores in memory)
- Sends POST to Counter Service (updates balance)
- Waits for both responses
- Returns {transaction_id, balance} to client

**GET Request Flow:**
- Client → Facade Service
- Facade Service queries Logging Service (gets transactions)
- Facade Service queries Counter Service (gets balance)
- Aggregates responses and returns to client

## Key Design Decisions

- **In-Memory Storage**: Dictionary hash tables for fast access
- **Stateless Services**: Can be restarted independently
- **HTTP REST API**: Synchronous communication between services
- **Transaction ID**: Microseconds since epoch for uniqueness
- **Performance Tracking**: Facade service accumulates timing metrics

## Project Structure

```
├── facade-service/          # Main orchestrator service
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── logging-service/         # Transaction logging service
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── counter-service/         # Balance tracking service
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── client/                  # Testing utilities
│   ├── load_test.py        # Automated performance testing
│   ├── test_commands.sh    # Manual curl test commands
│   └── requirements.txt
├── docker-compose.yml       # Container orchestration
└── README.md               # This file
```

## Troubleshooting

### Services won't start
```bash
docker-compose down
docker-compose up --build
```

### Check service health
```bash
curl http://localhost:5000/health
curl http://localhost:5001/health
curl http://localhost:5002/health
```

### View service logs
```bash
docker-compose logs facade-service
docker-compose logs logging-service
docker-compose logs counter-service
```

## Cleanup

```bash
docker-compose down
docker-compose down --rmi all  # Remove images too
```

---

**Author**: Software Architecture Course  
**Date**: 2024
