from flask import Flask, request, jsonify
import requests
import time
import os
import random
from datetime import datetime

import consul
import hazelcast

app = Flask(__name__)

SERVICE_NAME = os.getenv('SERVICE_NAME', 'facade-service')
SERVICE_INSTANCE_NAME = os.getenv('SERVICE_INSTANCE_NAME', 'facade-service')
SERVICE_HOST = os.getenv('SERVICE_HOST', SERVICE_INSTANCE_NAME)
PORT = int(os.getenv('PORT', 5000))
SERVICE_URL = os.getenv('SERVICE_URL', f'http://{SERVICE_HOST}:{PORT}')

CONSUL_HOST = os.getenv('CONSUL_HOST', 'consul')
CONSUL_PORT = int(os.getenv('CONSUL_PORT', 8500))

CONSUL_KV_MQ_MEMBERS = os.getenv('CONSUL_KV_MQ_MEMBERS', 'config/mq/hazelcast_members')
CONSUL_KV_MQ_CLUSTER = os.getenv('CONSUL_KV_MQ_CLUSTER', 'config/mq/cluster_name')
CONSUL_KV_MQ_QUEUE = os.getenv('CONSUL_KV_MQ_QUEUE', 'config/mq/queue_name')

consul_client = consul.Consul(host=CONSUL_HOST, port=CONSUL_PORT)

client = None
transaction_queue = None

logging_service_time = 0.0
counter_service_time = 0.0


def get_kv_value(key, default_value):
    _, data = consul_client.kv.get(key)
    if not data or data.get('Value') is None:
        return default_value
    return data['Value'].decode('utf-8')


def init_hazelcast():
    global client, transaction_queue

    hazelcast_members_raw = get_kv_value(CONSUL_KV_MQ_MEMBERS, 'hazelcast-1:5701,hazelcast-2:5701,hazelcast-3:5701')
    hazelcast_members = [m.strip() for m in hazelcast_members_raw.split(',') if m.strip()]
    cluster_name = get_kv_value(CONSUL_KV_MQ_CLUSTER, 'dev')
    queue_name = get_kv_value(CONSUL_KV_MQ_QUEUE, 'counter_updates')

    max_retries = 10
    for attempt in range(1, max_retries + 1):
        try:
            print(
                f"[FACADE-SERVICE] Connecting to Hazelcast, attempt {attempt} "
                f"-> members={hazelcast_members}, cluster={cluster_name}, queue={queue_name}"
            )
            client = hazelcast.HazelcastClient(cluster_name=cluster_name, cluster_members=hazelcast_members)
            transaction_queue = client.get_queue(queue_name).blocking()
            print(f'[FACADE-SERVICE] Connected to Hazelcast queue {queue_name}')
            return
        except Exception as e:
            print(f"[FACADE-SERVICE] Hazelcast connection failed (attempt {attempt}): {e}")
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
            print(f"[FACADE-SERVICE] Registered in Consul as {SERVICE_INSTANCE_NAME}")
            return
        except Exception as e:
            print(f"[FACADE-SERVICE] Consul registration error (attempt {attempt}): {e}")
            time.sleep(2)

    raise RuntimeError('Unable to register in Consul')


def get_service_endpoints(service_name):
    _, services = consul_client.health.service(service_name, passing=True)
    endpoints = []
    for item in services:
        svc = item.get('Service', {})
        address = svc.get('Address') or item.get('Node', {}).get('Address')
        port = svc.get('Port')
        if address and port:
            endpoints.append(f'http://{address}:{port}')

    if not endpoints:
        raise RuntimeError(f'No healthy instances for {service_name} in Consul')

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
    register_on_consul()
    init_hazelcast()

    print(f"[FACADE-SERVICE] Starting on port {PORT}...")
    app.run(host='0.0.0.0', port=PORT, debug=False)
