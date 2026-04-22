from flask import Flask, request, jsonify
import requests
import time
import os
import random
from datetime import datetime

import hazelcast

app = Flask(__name__)

CONFIG_SERVER_URL = os.getenv('CONFIG_SERVER_URL', 'http://config-server:5003')
SERVICE_NAME = os.getenv('SERVICE_NAME', 'facade-service')
SERVICE_INSTANCE_NAME = os.getenv('SERVICE_INSTANCE_NAME', 'facade-service')
SERVICE_URL = os.getenv('SERVICE_URL', 'http://facade-service:5000')

HAZELCAST_MEMBERS = os.getenv('HAZELCAST_MEMBERS', 'hazelcast-1:5701,hazelcast-2:5701,hazelcast-3:5701')
hazelcast_members = [m.strip() for m in HAZELCAST_MEMBERS.split(',') if m.strip()]

client = None
transaction_queue = None

logging_service_time = 0.0
counter_service_time = 0.0


def init_hazelcast():
    global client, transaction_queue

    max_retries = 10
    for attempt in range(1, max_retries + 1):
        try:
            print(f"[FACADE-SERVICE] Connecting to Hazelcast, attempt {attempt} -> {hazelcast_members}")
            client = hazelcast.HazelcastClient(cluster_name='dev', cluster_members=hazelcast_members)
            transaction_queue = client.get_queue('counter_updates').blocking()
            print('[FACADE-SERVICE] Connected to Hazelcast queue counter_updates')
            return
        except Exception as e:
            print(f"[FACADE-SERVICE] Hazelcast connection failed (attempt {attempt}): {e}")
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
                print(f"[FACADE-SERVICE] Registered on config-server as {SERVICE_INSTANCE_NAME}")
                return
            print(f"[FACADE-SERVICE] Config registration failed: HTTP {response.status_code}")
        except Exception as e:
            print(f"[FACADE-SERVICE] Config registration error (attempt {attempt}): {e}")

        time.sleep(2)

    raise RuntimeError('Unable to register on config-server')


def get_service_endpoints(service_name):
    response = requests.get(f'{CONFIG_SERVER_URL}/services/{service_name}', timeout=5)
    response.raise_for_status()
    data = response.json()
    endpoints = data.get('instances', [])
    if not endpoints:
        raise RuntimeError(f'No registered instances for {service_name}')
    return endpoints


def call_logging_service(path, method='get', payload=None, timeout=5):
    endpoints = get_service_endpoints('logging-service')
    random.shuffle(endpoints)

    last_error = None
    for endpoint in endpoints:
        try:
            url = f'{endpoint}{path}'
            print(f"[FACADE-SERVICE] Trying logging instance {endpoint}")
            if method.lower() == 'post':
                response = requests.post(url, json=payload, timeout=timeout)
            else:
                response = requests.get(url, timeout=timeout)

            response.raise_for_status()
            return response.json()
        except Exception as e:
            last_error = f'{endpoint}: {e}'
            print(f"[FACADE-SERVICE] Logging call failed on {endpoint}: {e}")

    raise RuntimeError(f'All logging instances failed. Last error: {last_error}')


def call_counter_service(path, timeout=5):
    endpoints = get_service_endpoints('counter-service')
    endpoint = random.choice(endpoints)
    url = f'{endpoint}{path}'
    print(f"[FACADE-SERVICE] Calling counter instance {endpoint}")
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200


@app.route('/transaction', methods=['POST'])
def create_transaction():
    data = request.get_json(silent=True) or {}

    user_id = data.get('user_id')
    amount = data.get('amount')

    if not user_id or amount is None:
        return jsonify({'error': 'Missing user_id or amount'}), 400

    transaction_id = str(int(time.time() * 1000000))
    timestamp = datetime.utcnow().isoformat()

    transaction_msg = {
        'transaction_id': transaction_id,
        'user_id': user_id,
        'amount': amount,
        'timestamp': timestamp
    }

    logging_start = time.time()
    try:
        call_logging_service('/log', method='post', payload=transaction_msg, timeout=5)
    except Exception as e:
        return jsonify({'error': f'Logging service error: {str(e)}'}), 500
    finally:
        global logging_service_time
        logging_service_time += time.time() - logging_start

    counter_start = time.time()
    try:
        transaction_queue.put(transaction_msg)
    except Exception as e:
        return jsonify({'error': f'Queue publish error: {str(e)}'}), 500
    finally:
        global counter_service_time
        counter_service_time += time.time() - counter_start

    print(
        '[FACADE-SERVICE] Transaction accepted and queued: '
        f'ID={transaction_id}, User={user_id}, Amount={amount}'
    )

    return jsonify({
        'status': 'accepted',
        'transaction_id': transaction_id,
        'timestamp': timestamp,
        'user_id': user_id,
        'amount': amount,
        'delivery': 'queued'
    }), 202


@app.route('/user/<user_id>', methods=['GET'])
def get_user_info(user_id):
    counter_data = {'balance': None}
    counter_available = True

    counter_start = time.time()
    try:
        counter_data = call_counter_service(f'/balance/{user_id}', timeout=5)
    except Exception as e:
        counter_available = False
        print(f"[FACADE-SERVICE] Counter unavailable for GET /user/{user_id}: {e}")
    finally:
        global counter_service_time
        counter_service_time += time.time() - counter_start

    logging_start = time.time()
    try:
        logging_data = call_logging_service(f'/transactions/{user_id}', method='get', timeout=5)
    except Exception as e:
        return jsonify({'error': f'Logging service error: {str(e)}'}), 500
    finally:
        global logging_service_time
        logging_service_time += time.time() - logging_start

    return jsonify({
        'user_id': user_id,
        'balance': counter_data.get('balance'),
        'counter_available': counter_available,
        'transactions': logging_data.get('transactions'),
        'transaction_count': logging_data.get('count')
    }), 200


@app.route('/accounts', methods=['GET'])
def get_all_accounts():
    counter_start = time.time()
    try:
        counter_data = call_counter_service('/accounts', timeout=5)
        counter_data['counter_available'] = True
        return jsonify(counter_data), 200
    except Exception as e:
        print(f"[FACADE-SERVICE] Counter unavailable for GET /accounts: {e}")
        return jsonify({
            'total_accounts': 0,
            'balances': None,
            'counter_available': False
        }), 200
    finally:
        global counter_service_time
        counter_service_time += time.time() - counter_start


@app.route('/metrics', methods=['GET'])
def get_metrics():
    return jsonify({
        'logging_service_time_ms': logging_service_time * 1000,
        'counter_service_time_ms': counter_service_time * 1000,
        'total_time_ms': (logging_service_time + counter_service_time) * 1000
    }), 200


@app.route('/metrics/reset', methods=['POST'])
def reset_metrics():
    global logging_service_time, counter_service_time
    logging_service_time = 0.0
    counter_service_time = 0.0
    print('[FACADE-SERVICE] Metrics reset')
    return jsonify({'status': 'metrics reset'}), 200


@app.route('/reset', methods=['POST'])
def reset_all():
    try:
        logging_endpoints = get_service_endpoints('logging-service')
        for endpoint in logging_endpoints:
            try:
                requests.post(f'{endpoint}/reset', timeout=3)
            except Exception:
                print(f"[FACADE-SERVICE] Warning: reset failed for {endpoint}")

        counter_endpoints = get_service_endpoints('counter-service')
        for endpoint in counter_endpoints:
            try:
                requests.post(f'{endpoint}/reset', timeout=3)
            except Exception:
                print(f"[FACADE-SERVICE] Warning: reset failed for {endpoint}")

        global logging_service_time, counter_service_time
        logging_service_time = 0.0
        counter_service_time = 0.0

        return jsonify({'status': 'reset'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    init_hazelcast()
    register_on_config_server()
    port = int(os.getenv('PORT', 5000))
    print(f'[FACADE-SERVICE] Starting on port {port}...')
    app.run(host='0.0.0.0', port=port, debug=False)
