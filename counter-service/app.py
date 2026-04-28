from flask import Flask, request, jsonify
import os
import time
import threading

import consul
import hazelcast
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

app = Flask(__name__)

PG_HOST = os.getenv('POSTGRES_HOST', 'postgres')
PG_PORT = int(os.getenv('POSTGRES_PORT', 5432))
PG_DB = os.getenv('POSTGRES_DB', 'appdb')
PG_USER = os.getenv('POSTGRES_USER', 'appuser')
PG_PASSWORD = os.getenv('POSTGRES_PASSWORD', 'apppassword')

SERVICE_NAME = os.getenv('SERVICE_NAME', 'counter-service')
SERVICE_INSTANCE_NAME = os.getenv('SERVICE_INSTANCE_NAME', 'counter-service')
SERVICE_HOST = os.getenv('SERVICE_HOST', SERVICE_INSTANCE_NAME)
PORT = int(os.getenv('PORT', 5002))

CONSUL_HOST = os.getenv('CONSUL_HOST', 'consul')
CONSUL_PORT = int(os.getenv('CONSUL_PORT', 8500))
CONSUL_KV_MQ_MEMBERS = os.getenv('CONSUL_KV_MQ_MEMBERS', 'config/mq/hazelcast_members')
CONSUL_KV_MQ_CLUSTER = os.getenv('CONSUL_KV_MQ_CLUSTER', 'config/mq/cluster_name')
CONSUL_KV_MQ_QUEUE = os.getenv('CONSUL_KV_MQ_QUEUE', 'config/mq/queue_name')

consul_client = consul.Consul(host=CONSUL_HOST, port=CONSUL_PORT)

pool = None
hazelcast_client = None
transaction_queue = None


def get_kv_value(key, default_value):
    _, data = consul_client.kv.get(key)
    if not data or data.get('Value') is None:
        return default_value
    return data['Value'].decode('utf-8')


def init_db_pool():
    global pool

    dsn = f'host={PG_HOST} port={PG_PORT} dbname={PG_DB} user={PG_USER} password={PG_PASSWORD}'

    attempts = 0
    while attempts < 12:
        try:
            pool = ThreadedConnectionPool(1, 10, dsn)
            conn = pool.getconn()
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS balances (
                        user_id TEXT PRIMARY KEY,
                        balance BIGINT NOT NULL
                    )
                    """
                )
            pool.putconn(conn)

            print(f'[COUNTER-SERVICE] Connected to Postgres at {PG_HOST}:{PG_PORT}, DB={PG_DB}')
            return
        except Exception as e:
            attempts += 1
            print(f'[COUNTER-SERVICE] Postgres init failed (attempt {attempts}): {e}')
            time.sleep(2)

    raise RuntimeError('Unable to initialize Postgres connection pool')


def init_hazelcast():
    global hazelcast_client, transaction_queue

    hazelcast_members_raw = get_kv_value(CONSUL_KV_MQ_MEMBERS, 'hazelcast-1:5701,hazelcast-2:5701,hazelcast-3:5701')
    hazelcast_members = [m.strip() for m in hazelcast_members_raw.split(',') if m.strip()]
    cluster_name = get_kv_value(CONSUL_KV_MQ_CLUSTER, 'dev')
    queue_name = get_kv_value(CONSUL_KV_MQ_QUEUE, 'counter_updates')

    max_retries = 12
    for attempt in range(1, max_retries + 1):
        try:
            print(f'[COUNTER-SERVICE] Connecting to Hazelcast, attempt {attempt} -> {hazelcast_members}')
            hazelcast_client = hazelcast.HazelcastClient(cluster_name=cluster_name, cluster_members=hazelcast_members)
            transaction_queue = hazelcast_client.get_queue(queue_name).blocking()
            print(f'[COUNTER-SERVICE] Connected to Hazelcast queue {queue_name}')
            return
        except Exception as e:
            print(f'[COUNTER-SERVICE] Hazelcast connection failed (attempt {attempt}): {e}')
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
            print(f'[COUNTER-SERVICE] Registered in Consul as {SERVICE_INSTANCE_NAME}')
            return
        except Exception as e:
            print(f'[COUNTER-SERVICE] Consul registration error (attempt {attempt}): {e}')
            time.sleep(2)

    raise RuntimeError('Unable to register in Consul')


def execute_db(query, params=None, fetchone=False, fetchall=False):
    conn = pool.getconn()
    try:
        conn.autocommit = True
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            if fetchone:
                return cur.fetchone()
            if fetchall:
                return cur.fetchall()
            return None
    finally:
        pool.putconn(conn)


def apply_transaction(user_id, amount):
    row = execute_db(
        """
        INSERT INTO balances (user_id, balance)
        VALUES (%s, %s)
        ON CONFLICT (user_id) DO UPDATE
        SET balance = balances.balance + EXCLUDED.balance
        RETURNING balance
        """,
        (user_id, int(amount)),
        fetchone=True
    )
    return row['balance'] if row else None


def consume_transactions():
    print('[COUNTER-SERVICE] Consumer started. Waiting for queue messages...')
    while True:
        try:
            message = transaction_queue.take()
            user_id = message.get('user_id')
            amount = message.get('amount')
            transaction_id = message.get('transaction_id')

            if not user_id or amount is None:
                print(f'[COUNTER-SERVICE] Invalid queue message skipped: {message}')
                continue

            new_balance = apply_transaction(user_id, amount)
            print(
                '[COUNTER-SERVICE] Queue message processed: '
                f'ID={transaction_id}, User={user_id}, Amount={amount:+}, New Balance={new_balance}'
            )
        except Exception as e:
            print(f'[COUNTER-SERVICE] Consumer error: {e}')
            time.sleep(1)


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200


@app.route('/update', methods=['POST'])
def update_balance_http():
    data = request.get_json(silent=True) or {}

    user_id = data.get('user_id')
    amount = data.get('amount')

    if not user_id or amount is None:
        return jsonify({'error': 'Missing user_id or amount'}), 400

    try:
        new_balance = apply_transaction(user_id, amount)
        return jsonify({
            'user_id': user_id,
            'balance': new_balance,
            'change': amount
        }), 200
    except Exception as e:
        return jsonify({'error': 'DB update failed', 'detail': str(e)}), 500


@app.route('/balance/<user_id>', methods=['GET'])
def get_balance(user_id):
    try:
        row = execute_db(
            'SELECT balance FROM balances WHERE user_id = %s',
            (user_id,),
            fetchone=True
        )
        balance = row['balance'] if row else 0
        return jsonify({'user_id': user_id, 'balance': balance}), 200
    except Exception as e:
        return jsonify({'error': 'DB read failed', 'detail': str(e)}), 500


@app.route('/accounts', methods=['GET'])
def get_all_balances():
    try:
        rows = execute_db('SELECT user_id, balance FROM balances', fetchall=True)
        balances = {row['user_id']: row['balance'] for row in rows}
        return jsonify({'total_accounts': len(balances), 'balances': balances}), 200
    except Exception as e:
        return jsonify({'error': 'DB read failed', 'detail': str(e)}), 500


@app.route('/reset', methods=['POST'])
def reset():
    try:
        execute_db('TRUNCATE TABLE balances')
        print('[COUNTER-SERVICE] Balances reset')
        return jsonify({'status': 'reset'}), 200
    except Exception as e:
        return jsonify({'error': 'DB reset failed', 'detail': str(e)}), 500


if __name__ == '__main__':
    register_on_consul()
    init_db_pool()
    init_hazelcast()

    consumer_thread = threading.Thread(target=consume_transactions, daemon=True)
    consumer_thread.start()

    print(f'[COUNTER-SERVICE] Starting on port {PORT}...')
    app.run(host='0.0.0.0', port=PORT, debug=False)
