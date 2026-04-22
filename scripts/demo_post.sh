#!/bin/bash
set -e

# POST 10 transactions (msg1..msg10) to facade
for i in {1..10}; do
  echo "POST transaction $i"
  curl -s -X POST "http://localhost:18000/transaction" \
    -H "Content-Type: application/json" \
    -d "{\"user_id\": \"alice\", \"amount\": $i }" | jq .
  echo
done
