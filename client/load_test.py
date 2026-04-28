#!/usr/bin/env python3
import requests
import time
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

class SimpleBankingTester:
    def __init__(self, facade_url='http://localhost:18000'):
        self.facade_url = facade_url
        self.results_lock = Lock()
        self.successful_requests = 0
        self.failed_requests = 0
    
    def reset_system(self):
        """Reset all services"""
        try:
            response = requests.post(f'{self.facade_url}/reset', timeout=10)
            print(f"[TESTER] System reset: {response.status_code}")
            return True
        except Exception as e:
            print(f"[TESTER] Error resetting system: {e}")
            return False
    
    def create_transaction(self, user_id, amount):
        """Create a single transaction"""
        try:
            response = requests.post(
                f'{self.facade_url}/transaction',
                json={'user_id': user_id, 'amount': amount},
                timeout=30
            )
            if response.status_code in (200, 202):
                with self.results_lock:
                    self.successful_requests += 1
                return response.json()
            else:
                with self.results_lock:
                    self.failed_requests += 1
                return None
        except Exception as e:
            with self.results_lock:
                self.failed_requests += 1
            return None
    
    def scenario_1(self, num_clients=10, transactions_per_client=10000):
        """
        Scenario 1: 10 clients, 10K transactions each to their own accounts
        Expected: Each account has balance of 10K
        """
        print(f"\n{'='*70}")
        print(f"SCENARIO 1: {num_clients} clients, {transactions_per_client} transactions each")
        print(f"Expected: Each of {num_clients} accounts should have balance of {transactions_per_client}")
        print(f"{'='*70}\n")
        
        self.reset_system()
        time.sleep(1)
        
        self.successful_requests = 0
        self.failed_requests = 0
        start_time = time.time()
        
        with ThreadPoolExecutor(max_workers=num_clients) as executor:
            futures = []
            for user_id in range(1, num_clients + 1):
                for _ in range(transactions_per_client):
                    future = executor.submit(
                        self.create_transaction,
                        f"user_{user_id}",
                        1
                    )
                    futures.append(future)
            
            # Monitor progress
            completed = 0
            for future in as_completed(futures):
                completed += 1
                if completed % 10000 == 0:
                    print(f"[TESTER] Progress: {completed}/{num_clients * transactions_per_client} transactions")
                future.result()
        
        total_time = time.time() - start_time
        total_transactions = num_clients * transactions_per_client
        requests_per_second = total_transactions / total_time
        
        # Get metrics
        try:
            metrics_response = requests.get(f'{self.facade_url}/metrics', timeout=10)
            metrics = metrics_response.json()
        except:
            metrics = {}
        
        # Get final balances
        print(f"\nVerifying final balances...")
        try:
            accounts_response = requests.get(f'{self.facade_url}/accounts', timeout=10)
            balances = accounts_response.json().get('balances', {})
        except:
            balances = {}
        
        all_correct = True
        for user_id in range(1, num_clients + 1):
            user_key = f"user_{user_id}"
            balance = balances.get(user_key, 0)
            status = "✓" if balance == transactions_per_client else "✗"
            if balance != transactions_per_client:
                all_correct = False
            if user_id <= 3 or balance != transactions_per_client:  # Print first 3 and any incorrect
                print(f"  {status} {user_key}: {balance}")
        
        print(f"\n{'='*70}")
        print(f"SCENARIO 1 RESULTS")
        print(f"{'='*70}")
        print(f"Total time: {total_time:.2f} seconds")
        print(f"Total transactions: {total_transactions:,}")
        print(f"Requests/second: {requests_per_second:,.2f}")
        print(f"Successful: {self.successful_requests:,} | Failed: {self.failed_requests:,}")
        print(f"Logging service time: {metrics.get('logging_service_time_ms', 0):.2f} ms")
        print(f"Counter service time: {metrics.get('counter_service_time_ms', 0):.2f} ms")
        print(f"Accuracy: {'PASS ✓' if all_correct else 'FAIL ✗'}")
        print(f"{'='*70}\n")
        
        return {
            'scenario': 1,
            'total_time': total_time,
            'requests_per_second': requests_per_second,
            'accuracy': all_correct
        }
    
    def scenario_2(self, num_clients=10, transactions_per_client=10000):
        """
        Scenario 2: 10 clients, 10K transactions each to same account
        Expected: Shared account has balance of 100K
        """
        print(f"\n{'='*70}")
        print(f"SCENARIO 2: {num_clients} clients, {transactions_per_client} transactions each")
        print(f"All transactions to SAME account")
        print(f"Expected: One account should have balance of {num_clients * transactions_per_client:,}")
        print(f"{'='*70}\n")
        
        self.reset_system()
        time.sleep(1)
        
        self.successful_requests = 0
        self.failed_requests = 0
        start_time = time.time()
        
        shared_user = "shared_account"
        
        with ThreadPoolExecutor(max_workers=num_clients) as executor:
            futures = []
            for _ in range(num_clients * transactions_per_client):
                future = executor.submit(
                    self.create_transaction,
                    shared_user,
                    1
                )
                futures.append(future)
            
            # Monitor progress
            completed = 0
            for future in as_completed(futures):
                completed += 1
                if completed % 10000 == 0:
                    print(f"[TESTER] Progress: {completed}/{num_clients * transactions_per_client} transactions")
                future.result()
        
        total_time = time.time() - start_time
        total_transactions = num_clients * transactions_per_client
        expected_balance = total_transactions
        requests_per_second = total_transactions / total_time
        
        # Get metrics
        try:
            metrics_response = requests.get(f'{self.facade_url}/metrics', timeout=10)
            metrics = metrics_response.json()
        except:
            metrics = {}
        
        # Get final balance
        print(f"\nVerifying final balance...")
        try:
            accounts_response = requests.get(f'{self.facade_url}/accounts', timeout=10)
            balances = accounts_response.json().get('balances', {})
        except:
            balances = {}
        
        actual_balance = balances.get(shared_user, 0)
        is_correct = actual_balance == expected_balance
        
        print(f"Final balance for {shared_user}: {actual_balance:,}")
        print(f"Expected balance: {expected_balance:,}")
        print(f"Status: {'✓ CORRECT' if is_correct else '✗ INCORRECT (Possible race condition)'}")
        
        print(f"\n{'='*70}")
        print(f"SCENARIO 2 RESULTS")
        print(f"{'='*70}")
        print(f"Total time: {total_time:.2f} seconds")
        print(f"Total transactions: {total_transactions:,}")
        print(f"Requests/second: {requests_per_second:,.2f}")
        print(f"Successful: {self.successful_requests:,} | Failed: {self.failed_requests:,}")
        print(f"Logging service time: {metrics.get('logging_service_time_ms', 0):.2f} ms")
        print(f"Counter service time: {metrics.get('counter_service_time_ms', 0):.2f} ms")
        print(f"Accuracy: {'PASS ✓' if is_correct else 'FAIL ✗'}")
        print(f"{'='*70}\n")
        
        return {
            'scenario': 2,
            'total_time': total_time,
            'requests_per_second': requests_per_second,
            'accuracy': is_correct
        }
    
    def quick_test(self):
        """Quick functionality test"""
        print(f"\n{'='*70}")
        print("QUICK FUNCTIONALITY TEST")
        print(f"{'='*70}\n")
        
        self.reset_system()
        time.sleep(1)
        
        print("[TEST] Creating transactions for 3 users...")
        transactions = [
            {'user': 'alice', 'amount': 1000},
            {'user': 'bob', 'amount': 500},
            {'user': 'charlie', 'amount': -200},
            {'user': 'alice', 'amount': 500},
        ]
        
        for tx in transactions:
            result = self.create_transaction(tx['user'], tx['amount'])
            if result:
                print(
                    f"  ✓ {tx['user']:10} {tx['amount']:+6} "
                    f"→ status={result.get('status')} delivery={result.get('delivery')}"
                )
        
        print("\n[TEST] Retrieving all accounts...")
        try:
            accounts_response = requests.get(f'{self.facade_url}/accounts', timeout=10)
            data = accounts_response.json()
            balances = data.get('balances', {})
            print(f"  Total accounts: {len(balances)}")
            for user, balance in sorted(balances.items()):
                print(f"    - {user}: {balance}")
        except:
            print("  Error retrieving accounts")
        
        print(f"\n{'='*70}\n")

def main():
    import sys
    
    facade_url = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:18000'
    print(f"[TESTER] Using facade URL: {facade_url}")
    
    tester = SimpleBankingTester(facade_url)
    
    # Quick test
    try:
        tester.quick_test()
    except Exception as e:
        print(f"[TESTER] Quick test failed: {e}")
        print("[TESTER] Make sure services are running!")
        return
    
    # Scenario 1
    try:
        result1 = tester.scenario_1(num_clients=10, transactions_per_client=10000)
    except Exception as e:
        print(f"[TESTER] Scenario 1 failed: {e}")
        result1 = None
    
    time.sleep(2)
    
    # Scenario 2
    try:
        result2 = tester.scenario_2(num_clients=10, transactions_per_client=10000)
    except Exception as e:
        print(f"[TESTER] Scenario 2 failed: {e}")
        result2 = None
    
    # Summary
    if result1 or result2:
        print(f"\n{'='*70}")
        print("FINAL SUMMARY")
        print(f"{'='*70}")
        if result1:
            print(f"\nScenario 1 (Individual Accounts):")
            print(f"  Time: {result1['total_time']:.2f}s")
            print(f"  Throughput: {result1['requests_per_second']:,.2f} req/sec")
            print(f"  Accuracy: {'PASS' if result1['accuracy'] else 'FAIL'}")
        if result2:
            print(f"\nScenario 2 (Shared Account):")
            print(f"  Time: {result2['total_time']:.2f}s")
            print(f"  Throughput: {result2['requests_per_second']:,.2f} req/sec")
            print(f"  Accuracy: {'PASS' if result2['accuracy'] else 'FAIL'}")
        print(f"{'='*70}\n")

if __name__ == '__main__':
    main()
