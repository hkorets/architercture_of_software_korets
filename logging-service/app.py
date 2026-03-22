from flask import Flask, request, jsonify
import os
import time
from datetime import datetime

import hazelcast

app = Flask(__name__)

# Instance name (configurable)
SERVICE_INSTANCE_NAME = os.getenv('SERVICE_INSTANCE_NAME', 'logging-service-1')

# Hazelcast cluster members (comma-separated host:port)
HAZELCAST_MEMBERS = os.getenv('HAZELCAST_MEMBERS', 'hazelcast-1:5701,hazelcast-2:5701,hazelcast-3:5701')
members = [m.strip() for m in HAZELCAST_MEMBERS.split(',') if m.strip()]

# Connect to Hazelcast with simple retry logic
client = None
transactions_map = None
max_retries = 6
for attempt in range(1, max_retries + 1):
    try:
        print(f"[{SERVICE_INSTANCE_NAME}] Connecting to Hazelcast cluster, attempt {attempt} -> {members}")
        client = hazelcast.HazelcastClient(cluster_name="dev", cluster_members=members)
        transactions_map = client.get_map("transactions_map").blocking()
        # quick test to ensure connectivity
        _ = transactions_map.size()
        print(f"[{SERVICE_INSTANCE_NAME}] Connected to Hazelcast and obtained transactions_map")
        break
    except Exception as e:
        print(f"[{SERVICE_INSTANCE_NAME}] Hazelcast connection failed (attempt {attempt}): {e}")
        if attempt == max_retries:
            print(f"[{SERVICE_INSTANCE_NAME}] Unable to connect to Hazelcast after {max_retries} attempts, exiting.")
            raise
        time.sleep(2)


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy', 'instance': SERVICE_INSTANCE_NAME}), 200


@app.route('/log', methods=['POST'])
def log_transaction():
    """Store transaction in Hazelcast distributed map"""
    data = request.get_json()

    transaction_id = data.get('transaction_id')
    user_id = data.get('user_id')
    amount = data.get('amount')

    if not transaction_id:
        return jsonify({'error': 'Missing transaction_id'}), 400

    tx = {
        'transaction_id': transaction_id,
        'user_id': user_id,
        'amount': amount,
        'timestamp': datetime.utcnow().isoformat()
    }

    try:
        transactions_map.put(transaction_id, tx)
        print(f"[{SERVICE_INSTANCE_NAME}] Transaction logged: ID={transaction_id}, User={user_id}, Amount={amount}")
        return jsonify({'status': 'logged', 'transaction_id': transaction_id, 'instance': SERVICE_INSTANCE_NAME}), 200
    except Exception as e:
        print(f"[{SERVICE_INSTANCE_NAME}] Hazelcast put failed: {e}")
        return jsonify({'error': 'Hazelcast put failed', 'detail': str(e)}), 500


@app.route('/transactions/<user_id>', methods=['GET'])
def get_user_transactions(user_id):
    """Get all transactions for a specific user from Hazelcast map"""
    try:
        all_values = transactions_map.values()
        user_transactions = [tx for tx in all_values if tx.get('user_id') == user_id]
        print(f"[{SERVICE_INSTANCE_NAME}] Retrieved {len(user_transactions)} transactions for user {user_id}")
        return jsonify({
            'user_id': user_id,
            'transactions': user_transactions,
            'count': len(user_transactions),
            'instance': SERVICE_INSTANCE_NAME
        }), 200
    except Exception as e:
        print(f"[{SERVICE_INSTANCE_NAME}] Hazelcast read failed: {e}")
        return jsonify({'error': 'Hazelcast read failed', 'detail': str(e)}), 500


@app.route('/all', methods=['GET'])
def get_all_transactions():
    """Get all transactions"""
    try:
        all_values = transactions_map.values()
        print(f"[{SERVICE_INSTANCE_NAME}] Retrieved all {len(all_values)} transactions")
        return jsonify({
            'total': len(all_values),
            'transactions': list(all_values),
            'instance': SERVICE_INSTANCE_NAME
        }), 200
    except Exception as e:
        print(f"[{SERVICE_INSTANCE_NAME}] Hazelcast read failed: {e}")
        return jsonify({'error': 'Hazelcast read failed', 'detail': str(e)}), 500


@app.route('/reset', methods=['POST'])
def reset():
    """Reset all transactions (for testing) by clearing the distributed map"""
    try:
        transactions_map.clear()
        print(f"[{SERVICE_INSTANCE_NAME}] Transactions reset")
        return jsonify({'status': 'reset', 'instance': SERVICE_INSTANCE_NAME}), 200
    except Exception as e:
        print(f"[{SERVICE_INSTANCE_NAME}] Hazelcast clear failed: {e}")
        return jsonify({'error': 'Hazelcast clear failed', 'detail': str(e)}), 500


if __name__ == '__main__':
    port = int(os.getenv('PORT', 5001))
    print(f"[{SERVICE_INSTANCE_NAME}] Starting on port {port}...")
    app.run(host='0.0.0.0', port=port, debug=False)
