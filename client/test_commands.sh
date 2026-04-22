#!/bin/bash

# Example curl commands for manual testing

BASE_URL="http://localhost:18000"

echo "=== Banking System API Test Commands ==="
echo ""

echo "1. Creating transactions..."
echo ""

echo "Transaction 1: Alice deposits 1000"
curl -X POST "$BASE_URL/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "alice", "amount": 1000}'
echo -e "\n"

echo "Transaction 2: Bob deposits 500"
curl -X POST "$BASE_URL/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "bob", "amount": 500}'
echo -e "\n"

echo "Transaction 3: Charlie withdraws 200"
curl -X POST "$BASE_URL/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "charlie", "amount": -200}'
echo -e "\n"

echo "Transaction 4: Alice deposits 500"
curl -X POST "$BASE_URL/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "alice", "amount": 500}'
echo -e "\n"

echo "2. Retrieving user information..."
echo ""

echo "Get Alice's information:"
curl -X GET "$BASE_URL/user/alice" | python -m json.tool
echo -e "\n"

echo "Get Bob's information:"
curl -X GET "$BASE_URL/user/bob" | python -m json.tool
echo -e "\n"

echo "Get Charlie's information:"
curl -X GET "$BASE_URL/user/charlie" | python -m json.tool
echo -e "\n"

echo "3. Retrieving all accounts..."
echo ""

curl -X GET "$BASE_URL/accounts" | python -m json.tool
echo -e "\n"

echo "4. Getting performance metrics..."
echo ""

curl -X GET "$BASE_URL/metrics" | python -m json.tool
echo -e "\n"
