from flask import Flask, request, jsonify
import os
import time
import psycopg2
from psycopg2.extras import RealDictCursor

app = Flask(__name__)

# Postgres configuration (use env vars)
PG_HOST = os.getenv('POSTGRES_HOST', 'postgres')
PG_PORT = int(os.getenv('POSTGRES_PORT', 5432))
PG_DB = os.getenv('POSTGRES_DB', 'appdb')
PG_USER = os.getenv('POSTGRES_USER', 'appuser')
PG_PASSWORD = os.getenv('POSTGRES_PASSWORD', 'apppassword')

conn = None

def init_db():
    global conn
    dsn = f"host={PG_HOST} port={PG_PORT} dbname={PG_DB} user={PG_USER} password={PG_PASSWORD}"
    attempts = 0
    while attempts < 10:
        try:
            conn = psycopg2.connect(dsn)
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute("""
                CREATE TABLE IF NOT EXISTS balances (
                    user_id TEXT PRIMARY KEY,
                    balance BIGINT NOT NULL
                )
                """)
            print(f"[COUNTER-SERVICE] Connected to Postgres at {PG_HOST}:{PG_PORT}, DB={PG_DB}")
            return
        except Exception as e:
            attempts += 1
            print(f"[COUNTER-SERVICE] Postgres connection failed (attempt {attempts}): {e}")
            time.sleep(2)
    raise RuntimeError('Unable to connect to Postgres')


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200


@app.route('/update', methods=['POST'])
def update_balance():
    """Update balance for a user (persisted in Postgres)"""
    data = request.get_json()

    user_id = data.get('user_id')
    amount = data.get('amount')

    if not user_id or amount is None:
        return jsonify({'error': 'Missing user_id or amount'}), 400

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO balances (user_id, balance)
                VALUES (%s, %s)
                ON CONFLICT (user_id) DO UPDATE
                SET balance = balances.balance + EXCLUDED.balance
                RETURNING balance
                """,
                (user_id, int(amount))
            )
            row = cur.fetchone()
            new_balance = row['balance'] if row else None

        print(f"[COUNTER-SERVICE] Balance updated: User={user_id}, Amount={amount:+}, New Balance={new_balance}")

        return jsonify({
            'user_id': user_id,
            'balance': new_balance,
            'change': amount
        }), 200
    except Exception as e:
        print(f"[COUNTER-SERVICE] DB update failed: {e}")
        return jsonify({'error': 'DB update failed', 'detail': str(e)}), 500


@app.route('/balance/<user_id>', methods=['GET'])
def get_balance(user_id):
    """Get balance for a specific user"""
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT balance FROM balances WHERE user_id = %s", (user_id,))
            row = cur.fetchone()
            balance = row['balance'] if row else 0

        print(f"[COUNTER-SERVICE] Balance retrieved: User={user_id}, Balance={balance}")

        return jsonify({
            'user_id': user_id,
            'balance': balance
        }), 200
    except Exception as e:
        print(f"[COUNTER-SERVICE] DB read failed: {e}")
        return jsonify({'error': 'DB read failed', 'detail': str(e)}), 500


@app.route('/accounts', methods=['GET'])
def get_all_balances():
    """Get all account balances"""
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT user_id, balance FROM balances")
            rows = cur.fetchall()
            balances = {r['user_id']: r['balance'] for r in rows}

        print(f"[COUNTER-SERVICE] Retrieved all {len(balances)} account balances")

        return jsonify({
            'total_accounts': len(balances),
            'balances': balances
        }), 200
    except Exception as e:
        print(f"[COUNTER-SERVICE] DB read failed: {e}")
        return jsonify({'error': 'DB read failed', 'detail': str(e)}), 500


@app.route('/reset', methods=['POST'])
def reset():
    """Reset all balances (for testing)"""
    try:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE balances")
        print("[COUNTER-SERVICE] Balances reset")
        return jsonify({'status': 'reset'}), 200
    except Exception as e:
        print(f"[COUNTER-SERVICE] DB reset failed: {e}")
        return jsonify({'error': 'DB reset failed', 'detail': str(e)}), 500


if __name__ == '__main__':
    init_db()
    port = int(os.getenv('PORT', 5002))
    print(f"[COUNTER-SERVICE] Starting on port {port}...")
    app.run(host='0.0.0.0', port=port, debug=False)
