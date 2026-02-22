from flask import Flask, request, jsonify
import json
from datetime import datetime

app = Flask(__name__)

# In-memory hash table to store transactions
transactions = {}

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200

@app.route('/log', methods=['POST'])
def log_transaction():
    """Store transaction in memory"""
    data = request.get_json()
    
    transaction_id = data.get('transaction_id')
    user_id = data.get('user_id')
    amount = data.get('amount')
    
    if not transaction_id:
        return jsonify({'error': 'Missing transaction_id'}), 400
    
    # Store transaction
    transactions[transaction_id] = {
        'transaction_id': transaction_id,
        'user_id': user_id,
        'amount': amount,
        'timestamp': datetime.utcnow().isoformat()
    }
    
    # Log to console for debugging
    print(f"[LOGGING-SERVICE] Transaction logged: ID={transaction_id}, User={user_id}, Amount={amount}")
    
    return jsonify({'status': 'logged', 'transaction_id': transaction_id}), 200

@app.route('/transactions/<user_id>', methods=['GET'])
def get_user_transactions(user_id):
    """Get all transactions for a specific user"""
    user_transactions = [
        tx for tx in transactions.values() 
        if tx['user_id'] == user_id
    ]
    
    print(f"[LOGGING-SERVICE] Retrieved {len(user_transactions)} transactions for user {user_id}")
    
    return jsonify({
        'user_id': user_id,
        'transactions': user_transactions,
        'count': len(user_transactions)
    }), 200

@app.route('/all', methods=['GET'])
def get_all_transactions():
    """Get all transactions"""
    print(f"[LOGGING-SERVICE] Retrieved all {len(transactions)} transactions")
    
    return jsonify({
        'total': len(transactions),
        'transactions': list(transactions.values())
    }), 200

@app.route('/reset', methods=['POST'])
def reset():
    """Reset all transactions (for testing)"""
    global transactions
    transactions = {}
    print("[LOGGING-SERVICE] Transactions reset")
    return jsonify({'status': 'reset'}), 200

if __name__ == '__main__':
    print("[LOGGING-SERVICE] Starting on port 5001...")
    app.run(host='0.0.0.0', port=5001, debug=False)
