from flask import Flask, request, jsonify

app = Flask(__name__)

# In-memory hash table to store balances
balances = {}

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200

@app.route('/update', methods=['POST'])
def update_balance():
    """Update balance for a user"""
    data = request.get_json()
    
    user_id = data.get('user_id')
    amount = data.get('amount')
    
    if not user_id or amount is None:
        return jsonify({'error': 'Missing user_id or amount'}), 400
    
    # Get current balance or initialize to 0
    current_balance = balances.get(user_id, 0)
    
    # Update balance
    new_balance = current_balance + amount
    balances[user_id] = new_balance
    
    # Log to console for debugging
    print(f"[COUNTER-SERVICE] Balance updated: User={user_id}, Amount={amount:+}, New Balance={new_balance}")
    
    return jsonify({
        'user_id': user_id,
        'balance': new_balance,
        'previous_balance': current_balance,
        'change': amount
    }), 200

@app.route('/balance/<user_id>', methods=['GET'])
def get_balance(user_id):
    """Get balance for a specific user"""
    balance = balances.get(user_id, 0)
    
    print(f"[COUNTER-SERVICE] Balance retrieved: User={user_id}, Balance={balance}")
    
    return jsonify({
        'user_id': user_id,
        'balance': balance
    }), 200

@app.route('/accounts', methods=['GET'])
def get_all_balances():
    """Get all account balances"""
    print(f"[COUNTER-SERVICE] Retrieved all {len(balances)} account balances")
    
    return jsonify({
        'total_accounts': len(balances),
        'balances': balances
    }), 200

@app.route('/reset', methods=['POST'])
def reset():
    """Reset all balances (for testing)"""
    global balances
    balances = {}
    print("[COUNTER-SERVICE] Balances reset")
    return jsonify({'status': 'reset'}), 200

if __name__ == '__main__':
    print("[COUNTER-SERVICE] Starting on port 5002...")
    app.run(host='0.0.0.0', port=5002, debug=False)
