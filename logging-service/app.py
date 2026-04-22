from flask import Flask, request, jsonify
import os
import time
from datetime import datetime

import requests
import hazelcast

app = Flask(__name__)

SERVICE_INSTANCE_NAME = os.getenv('SERVICE_INSTANCE_NAME', 'logging-service-1')
SERVICE_NAME = os.getenv('SERVICE_NAME', 'logging-service')
SERVICE_URL = os.getenv('SERVICE_URL', f'http://{SERVICE_INSTANCE_NAME}:5001')
CONFIG_SERVER_URL = os.getenv('CONFIG_SERVER_URL', 'http://config-server:5003')

HAZELCAST_MEMBERS = os.getenv('HAZELCAST_MEMBERS', 'hazelcast-1:5701,hazelcast-2:5701,hazelcast-3:5701')
members = [m.strip() for m in HAZELCAST_MEMBERS.split(',') if m.strip()]

client = None
transactions_map = None


def init_hazelcast():
    global client, transactions_map

    max_retries = 12
    for attempt in range(1, max_retries + 1):
        try:
            print(f'[{SERVICE_INSTANCE_NAME}] Connecting to Hazelcast cluster, attempt {attempt} -> {members}')
            client = hazelcast.HazelcastClient(cluster_name='dev', cluster_members=members)
            transactions_map = client.get_map('transactions_map').blocking()
            _ = transactions_map.size()
            print(f'[{SERVICE_INSTANCE_NAME}] Connected to Hazelcast and obtained transactions_map')
            return
        except Exception as e:
            print(f'[{SERVICE_INSTANCE_NAME}] Hazelcast connection failed (attempt {attempt}): {e}')
            if attempt == max_retries:
                raise
            time.sleep(2)


def register_on_config_server():
    payload = {
        'service_name': SERVICE_NAME,
        'instance_id': SERVICE_INSTANCE_NAME,
        'service_url': SERVICE_URL
    }

    max_retries = 12
    for attempt in range(1, max_retries + 1):
        try:
            response = requests.post(f'{CONFIG_SERVER_URL}/register', json=payload, timeout=5)
            if response.status_code == 200:
                print(f'[{SERVICE_INSTANCE_NAME}] Registered on config-server')
                return
            print(f'[{SERVICE_INSTANCE_NAME}] Config registration failed: HTTP {response.status_code}')
        except Exception as e:
            print(f'[{SERVICE_INSTANCE_NAME}] Config registration error (attempt {attempt}): {e}')

        time.sleep(2)

    raise RuntimeError('Unable to register on config-server')


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy', 'instance': SERVICE_INSTANCE_NAME}), 200


@app.route('/log', methods=['POST'])
def log_transaction():
    data = request.get_json(silent=True) or {}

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
        print(f'[{SERVICE_INSTANCE_NAME}] Transaction logged: ID={transaction_id}, User={user_id}, Amount={amount}')
        return jsonify({'status': 'logged', 'transaction_id': transaction_id, 'instance': SERVICE_INSTANCE_NAME}), 200
    except Exception as e:
        print(f'[{SERVICE_INSTANCE_NAME}] Hazelcast put failed: {e}')
        return jsonify({'error': 'Hazelcast put failed', 'detail': str(e)}), 500


@app.route('/transactions/<user_id>', methods=['GET'])
def get_user_transactions(user_id):
    try:
        all_values = transactions_map.values()
        user_transactions = [tx for tx in all_values if tx.get('user_id') == user_id]
        print(f'[{SERVICE_INSTANCE_NAME}] Retrieved {len(user_transactions)} transactions for user {user_id}')
        return jsonify({
            'user_id': user_id,
            'transactions': user_transactions,
            'count': len(user_transactions),
            'instance': SERVICE_INSTANCE_NAME
        }), 200
    except Exception as e:
        print(f'[{SERVICE_INSTANCE_NAME}] Hazelcast read failed: {e}')
        return jsonify({'error': 'Hazelcast read failed', 'detail': str(e)}), 500


@app.route('/all', methods=['GET'])
def get_all_transactions():
    try:
        all_values = transactions_map.values()
        print(f'[{SERVICE_INSTANCE_NAME}] Retrieved all {len(all_values)} transactions')
        return jsonify({
            'total': len(all_values),
            'transactions': list(all_values),
            'instance': SERVICE_INSTANCE_NAME
        }), 200
    except Exception as e:
        print(f'[{SERVICE_INSTANCE_NAME}] Hazelcast read failed: {e}')
        return jsonify({'error': 'Hazelcast read failed', 'detail': str(e)}), 500


@app.route('/reset', methods=['POST'])
def reset():
    try:
        transactions_map.clear()
        print(f'[{SERVICE_INSTANCE_NAME}] Transactions reset')
        return jsonify({'status': 'reset', 'instance': SERVICE_INSTANCE_NAME}), 200
    except Exception as e:
        print(f'[{SERVICE_INSTANCE_NAME}] Hazelcast clear failed: {e}')
        return jsonify({'error': 'Hazelcast clear failed', 'detail': str(e)}), 500


if __name__ == '__main__':
    init_hazelcast()
    register_on_config_server()

    port = int(os.getenv('PORT', 5001))
    print(f'[{SERVICE_INSTANCE_NAME}] Starting on port {port}...')
    app.run(host='0.0.0.0', port=port, debug=False)
