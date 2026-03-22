from flask import Flask, request, jsonify
import requests
import time
import os
import random
from datetime import datetime

app = Flask(__name__)

# Configuration
# LOGGING_SERVICE_ENDPOINTS is a comma-separated list like
# logging-service-1:5001,logging-service-2:5001,logging-service-3:5001
LOGGING_SERVICE_ENDPOINTS = os.getenv('LOGGING_SERVICE_ENDPOINTS', 'logging-service-1:5001')
COUNTER_SERVICE_URL = os.getenv('COUNTER_SERVICE_URL', 'http://counter-service:5002')

def _parse_logging_endpoints():
    eps = [e.strip() for e in LOGGING_SERVICE_ENDPOINTS.split(',') if e.strip()]
    # ensure scheme
    full = []
    for e in eps:
        if e.startswith('http'):
            full.append(e)
        else:
            full.append('http://' + e)
    return full

def _call_with_failover(path, method='get', json=None, timeout=5):
    endpoints = _parse_logging_endpoints()
    random.shuffle(endpoints)
    last_err = None
    for ep in endpoints:
        url = f"{ep}{path}"
        try:
            print(f"[FACADE-SERVICE] Trying logging endpoint {ep}")
            if method.lower() == 'post':
                r = requests.post(url, json=json, timeout=timeout)
            else:
                r = requests.get(url, timeout=timeout)
            if r.status_code == 200:
                print(f"[FACADE-SERVICE] Success from {ep}")
                return r.json()
            else:
                last_err = (ep, r.status_code, r.text)
                print(f"[FACADE-SERVICE] Non-200 from {ep}: {r.status_code}")
        except Exception as e:
            last_err = (ep, str(e))
            print(f"[FACADE-SERVICE] Error contacting {ep}: {e}")
            continue
    # all failed
    print(f"[FACADE-SERVICE] All logging endpoints failed: {last_err}")
    raise RuntimeError(f"All logging endpoints failed: {last_err}")

# Performance metrics
logging_service_time = 0.0
counter_service_time = 0.0

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200

@app.route('/transaction', methods=['POST'])
def create_transaction():
    """
    POST /transaction
    Body: {user_id, amount}
    """
    data = request.get_json()
    
    user_id = data.get('user_id')
    amount = data.get('amount')
    
    if not user_id or amount is None:
        return jsonify({'error': 'Missing user_id or amount'}), 400
    
    # Generate transaction ID from timestamp (unique)
    transaction_id = str(int(time.time() * 1000000))  # microseconds since epoch
    timestamp = datetime.utcnow().isoformat()
    
    # Prepare transaction message
    transaction_msg = {
        'transaction_id': transaction_id,
        'user_id': user_id,
        'amount': amount
    }
    
    # Send to logging service (with failover)
    logging_start = time.time()
    try:
        logging_data = _call_with_failover('/log', method='post', json=transaction_msg, timeout=5)
    except Exception as e:
        return jsonify({'error': f'Logging service error: {str(e)}'}), 500
    finally:
        global logging_service_time
        logging_service_time += time.time() - logging_start
    
    # Send to counter service
    counter_start = time.time()
    try:
        counter_response = requests.post(
            f'{COUNTER_SERVICE_URL}/update',
            json=transaction_msg,
            timeout=5
        )
        counter_data = counter_response.json()
    except Exception as e:
        return jsonify({'error': f'Counter service error: {str(e)}'}), 500
    finally:
        global counter_service_time
        counter_service_time += time.time() - counter_start
    
    # Return response to client
    balance = counter_data.get('balance')
    
    print(f"[FACADE-SERVICE] Transaction processed: ID={transaction_id}, User={user_id}, Amount={amount}, Balance={balance}")
    
    return jsonify({
        'transaction_id': transaction_id,
        'timestamp': timestamp,
        'user_id': user_id,
        'amount': amount,
        'balance': balance
    }), 200

@app.route('/user/<user_id>', methods=['GET'])
def get_user_info(user_id):
    """
    GET /user/{user_id}
    Returns: balance and transaction history for a user
    """
    
    # Get balance from counter service
    counter_start = time.time()
    try:
        counter_response = requests.get(
            f'{COUNTER_SERVICE_URL}/balance/{user_id}',
            timeout=5
        )
        counter_data = counter_response.json()
    except Exception as e:
        return jsonify({'error': f'Counter service error: {str(e)}'}), 500
    finally:
        global counter_service_time
        counter_service_time += time.time() - counter_start
    
    # Get transactions from logging service (with failover)
    logging_start = time.time()
    try:
        logging_data = _call_with_failover(f'/transactions/{user_id}', method='get', timeout=5)
    except Exception as e:
        return jsonify({'error': f'Logging service error: {str(e)}'}), 500
    finally:
        global logging_service_time
        logging_service_time += time.time() - logging_start
    
    print(f"[FACADE-SERVICE] User info retrieved: User={user_id}, Balance={counter_data.get('balance')}, Transactions={logging_data.get('count')}")
    
    return jsonify({
        'user_id': user_id,
        'balance': counter_data.get('balance'),
        'transactions': logging_data.get('transactions'),
        'transaction_count': logging_data.get('count')
    }), 200

@app.route('/accounts', methods=['GET'])
def get_all_accounts():
    """
    GET /accounts
    Returns: balances for all accounts
    """
    
    # Get all balances from counter service
    counter_start = time.time()
    try:
        counter_response = requests.get(
            f'{COUNTER_SERVICE_URL}/accounts',
            timeout=5
        )
        counter_data = counter_response.json()
    except Exception as e:
        return jsonify({'error': f'Counter service error: {str(e)}'}), 500
    finally:
        global counter_service_time
        counter_service_time += time.time() - counter_start
    
    print(f"[FACADE-SERVICE] All accounts retrieved: Total={counter_data.get('total_accounts')}")
    
    return jsonify(counter_data), 200

@app.route('/metrics', methods=['GET'])
def get_metrics():
    """Get performance metrics"""
    return jsonify({
        'logging_service_time_ms': logging_service_time * 1000,
        'counter_service_time_ms': counter_service_time * 1000,
        'total_time_ms': (logging_service_time + counter_service_time) * 1000
    }), 200

@app.route('/metrics/reset', methods=['POST'])
def reset_metrics():
    """Reset performance metrics"""
    global logging_service_time, counter_service_time
    logging_service_time = 0.0
    counter_service_time = 0.0
    print("[FACADE-SERVICE] Metrics reset")
    return jsonify({'status': 'metrics reset'}), 200

@app.route('/reset', methods=['POST'])
def reset_all():
    """Reset all services"""
    try:
        # reset logging services (try all endpoints but do not fail if one is down)
        endpoints = _parse_logging_endpoints()
        for ep in endpoints:
            try:
                requests.post(f'{ep}/reset', timeout=3)
            except:
                print(f"[FACADE-SERVICE] Warning: reset failed for {ep}")
        requests.post(f'{COUNTER_SERVICE_URL}/reset', timeout=5)
        
        global logging_service_time, counter_service_time
        logging_service_time = 0.0
        counter_service_time = 0.0
        
        print("[FACADE-SERVICE] All services reset")
        return jsonify({'status': 'reset'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    print("[FACADE-SERVICE] Starting on port 5000...")
    app.run(host='0.0.0.0', port=5000, debug=False)
