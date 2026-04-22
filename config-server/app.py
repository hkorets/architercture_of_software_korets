from flask import Flask, request, jsonify
import threading
from datetime import datetime

app = Flask(__name__)

registry_lock = threading.Lock()
registry = {}


def _utc_now_iso():
    return datetime.utcnow().isoformat()


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200


@app.route('/register', methods=['POST'])
def register_service():
    data = request.get_json(silent=True) or {}

    service_name = data.get('service_name')
    service_url = data.get('service_url')
    instance_id = data.get('instance_id') or service_url

    if not service_name or not service_url:
        return jsonify({'error': 'Missing service_name or service_url'}), 400

    with registry_lock:
        service_instances = registry.setdefault(service_name, {})
        service_instances[instance_id] = {
            'service_url': service_url,
            'registered_at': _utc_now_iso()
        }
        count = len(service_instances)

    print(f"[CONFIG-SERVER] Registered {service_name}:{instance_id} -> {service_url}")

    return jsonify({
        'status': 'registered',
        'service_name': service_name,
        'instance_id': instance_id,
        'service_url': service_url,
        'instances_count': count
    }), 200


@app.route('/services/<service_name>', methods=['GET'])
def get_service_instances(service_name):
    with registry_lock:
        service_instances = registry.get(service_name, {})
        instance_urls = [item['service_url'] for item in service_instances.values()]

    return jsonify({
        'service_name': service_name,
        'instances': instance_urls,
        'count': len(instance_urls)
    }), 200


@app.route('/services', methods=['GET'])
def get_all_services():
    with registry_lock:
        payload = {
            service_name: [item['service_url'] for item in instances.values()]
            for service_name, instances in registry.items()
        }

    return jsonify(payload), 200


@app.route('/reset', methods=['POST'])
def reset_registry():
    with registry_lock:
        registry.clear()
    print('[CONFIG-SERVER] Registry reset')
    return jsonify({'status': 'reset'}), 200


if __name__ == '__main__':
    print('[CONFIG-SERVER] Starting on port 5003...')
    app.run(host='0.0.0.0', port=5003, debug=False)
