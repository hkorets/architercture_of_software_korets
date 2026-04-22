#!/bin/bash
set -e

BASE_URL="http://localhost:18000"

echo "1) POST 10 transactions msg1-msg10"
for i in {1..10}; do
  curl -s -X POST "$BASE_URL/transaction" \
    -H "Content-Type: application/json" \
    -d "{\"user_id\": \"alice\", \"amount\": $i}" | jq .
done

echo "2) GET user state (before failure)"
curl -s "$BASE_URL/user/alice" | jq .

echo "3) Pause counter-service"
docker pause counter-service

echo "4) POST while counter is paused (should still be accepted and queued)"
for i in {11..15}; do
  curl -s -X POST "$BASE_URL/transaction" \
    -H "Content-Type: application/json" \
    -d "{\"user_id\": \"alice\", \"amount\": $i}" | jq .
done

echo "5) GET while counter paused (balance should be null / unavailable)"
curl -s "$BASE_URL/user/alice" | jq .

echo "6) Resume counter-service and wait for queue drain"
docker unpause counter-service
sleep 8

echo "7) GET after recovery (balance should be correct)"
curl -s "$BASE_URL/user/alice" | jq .
