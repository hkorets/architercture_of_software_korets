from flask import Flask, request, jsonify
import os
import time
from datetime import datetime

import consul
import hazelcast

app = Flask(__name__)

SERVICE_INSTANCE_NAME = os.getenv('SERVICE_INSTANCE_NAME', 'logging-service-1')
SERVICE_NAME = os.getenv('SERVICE_NAME', 'logging-service')
SERVICE_HOST = os.getenv('SERVICE_HOST', SERVICE_INSTANCE_NAME)
PORT = int(os.getenv('PORT', 5001))
SERVICE_URL = os.getenv('SERVICE_URL', f'http://{SERVICE_HOST}:{PORT}')

CONSUL_HOST = os.getenv('CONSUL_HOST', 'consul')
CONSUL_PORT = int(os.getenv('CONSUL_PORT', 8500))
CONSUL_KV_HZ_MEMBERS = os.getenv('CONSUL_KV_HZ_MEMBERS', 'config/hazelcast/members')
CONSUL_KV_HZ_CLUSTER = os.getenv('CONSUL_KV_HZ_CLUSTER', 'config/hazelcast/cluster_name')

consul_client = consul.Consul(host=CONSUL_HOST, port=CONSUL_PORT)

client = None
transactions_map = None


def get_kv_value(key, default_value):
    _, data = consul_client.kv.get(key)
    if not data or data.get('Value') is None:
        return default_value
    return data['Value'].decode('utf-8')


def init_hazelcast():
    global client, transactions_map

    members_raw = get_kv_value(CONSUL_KV_HZ_MEMBERS, 'hazelcast-1:5701,hazelcast-2:5701,hazelcast-3:5701')
    members = [m.strip() for m in members_raw.split(',') if m.strip()]
    cluster_name = get_kv_value(CONSUL_KV_HZ_CLUSTER, 'dev')

    max_retries = 12
    for attempt in range(1, max_retries + 1):
        try:
            print(f'[{SERVICE_INSTANCE_NAME}] Connecting to Hazelcast cluster, attempt {attempt} -> {members}')
            client = hazelcast.HazelcastClient(cluster_name=cluster_name, cluster_members=members)
            transactions_map = client.get_map('transactions_map').blocking()
            _ = transactions_map.size()
            print(f'[{SERVICE_INSTANCE_NAME}] Connected to Hazelcast and obtained transactions_map')
            return
        except Exception as e:
            print(f'[{SERVICE_INSTANCE_NAME}] Hazelcast connection failed (attempt {attempt}): {e}')
            if attempt == max_retries:
                raise
            time.sleep(2)


def register_on_consul():
    check_url = f'http://{SERVICE_HOST}:{PORT}/health'
    max_retries = 12

    for attempt in range(1, max_retries + 1):
        try:
            consul_client.agent.service.register(
                name=SERVICE_NAME,
                service_id=SERVICE_INSTANCE_NAME,
                address=SERVICE_HOST,
                port=PORT,
                check=consul.Check.http(check_url, interval='10s', timeout='3s', deregister='1m')
            )
            print(f'[{SERVICE_INSTANCE_NAME}] Registered in Consul')
            return
        except Exception as e:
            print(f'[{SERVICE_INSTANCE_NAME}] Consul registration error (attempt {attempt}): {e}')
            time.sleep(2)

    raise RuntimeError('Unable to register in Consul')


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
        return jsonify({
            'user_id': user_id,
            'transactions': user_transactions,
            'count': len(user_transactions),
            'instance': SERVICE_INSTANCE_NAME
        }), 200
    except Exception as e:
        return jsonify({'error': 'Hazelcast read failed', 'detail': str(e)}), 500


@app.route('/all', methods=['GET'])
def get_all_transactions():
    try:
        all_values = transactions_map.values()
        return jsonify({
            'total': len(all_values),
            'transactions': list(all_values),
            'instance': SERVICE_INSTANCE_NAME
        }), 200
    except Exception as e:
        return jsonify({'error': 'Hazelcast read failed', 'detail': str(e)}), 500


@app.route('/reset', methods=['POST'])
def reset():
    try:
        transactions_map.clear()
        return jsonify({'status': 'reset', 'instance': SERVICE_INSTANCE_NAME}), 200
    except Exception as e:
        return jsonify({'error': 'Hazelcast clear failed', 'detail': str(e)}), 500


if __name__ == '__main__':
    register_on_consul()
    init_hazelcast()

    print(f'[{SERVICE_INSTANCE_NAME}] Starting on port {PORT}...')
    app.run(host='0.0.0.0', port=PORT, debug=False)
