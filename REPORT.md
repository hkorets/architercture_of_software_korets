

## 1. Архітектура системи

### Опис мікросервісів

#### **Facade Service** (Port 5000)
- **Призначення**: Основна точка входу для клієнтів, оркестрація інших сервісів
- **Функціональність**:
  - Приймає POST запити з транзакціями
  - Генерує унікальний transaction_id (мікросекунди від епохи)
  - Пересилає дані логування та обробки балансу
  - Відповідає на GET запити для отримання інформації
  - Відслідковує час обробки в logging-service та counter-service
  
#### **Logging Service** (Port 5001)
- **Призначення**: Zbереження усіх транзакцій у пам'яті
- **Функціональність**:
  - Зберігає транзакції у хеш-таблиці (transaction_id як ключ)
  - Повертає історію транзакцій для конкретного користувача
  - Виводить інформацію про нові транзакції до консолі
  
#### **Counter Service** (Port 5002)
- **Призначення**: Розрахунок та зберігання балансів рахунків
- **Функціональність**:
  - Зберігає баланси у хеш-таблиці (user_id як ключ)
  - Виконує операції додавання/віднімання сум
  - Повертає баланс конкретного користувача або всіх рахунків
  - Виводить інформацію про зміни балансу до консолі

---

## 2. Протокол комунікації

### REST API Endpoints

#### **POST /transaction**
Створення нової транзакції

**Request:**
```json
{
  "user_id": "alice",
  "amount": 1000
}
```

**Response:**
```json
{
  "transaction_id": "1771759080691300",
  "timestamp": "2026-02-22T11:18:00.691673",
  "user_id": "alice",
  "amount": 1000,
  "balance": 1000
}
```

#### **GET /user/{user_id}**
Отримання інформації про користувача (баланс + транзакції)

**Response:**
```json
{
  "user_id": "alice",
  "balance": 1500,
  "transaction_count": 2,
  "transactions": [
    {
      "transaction_id": "1771759080691300",
      "user_id": "alice",
      "amount": 1000,
      "timestamp": "2026-02-22T11:18:00.696045"
    },
    {
      "transaction_id": "1771759080859989",
      "user_id": "alice",
      "amount": 500,
      "timestamp": "2026-02-22T11:18:00.862888"
    }
  ]
}
```

#### **GET /accounts**
Отримання балансів всіх рахунків

**Response:**
```json
{
  "total_accounts": 3,
  "balances": {
    "alice": 1500,
    "bob": 500,
    "charlie": -200
  }
}
```

#### **GET /metrics**
Отримання метрик продуктивності

**Response:**
```json
{
  "logging_service_time_ms": 25.55,
  "counter_service_time_ms": 28.93,
  "total_time_ms": 54.48
}
```

---

## 3. Демонстрація функціональності

### Тест 1: Створення транзакцій для різних користувачів

**Транзакція 1: Alice депозит 1000**
```bash
curl -X POST "http://localhost:5000/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "alice", "amount": 1000}'
```

**Результат:**
```json
{
  "transaction_id": "1771759080691300",
  "timestamp": "2026-02-22T11:18:00.691673",
  "user_id": "alice",
  "amount": 1000,
  "balance": 1000
}
```

**Транзакція 2: Bob депозит 500**
```bash
curl -X POST "http://localhost:5000/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "bob", "amount": 500}'
```

**Результат:**
```json
{
  "transaction_id": "1771759080764891",
  "timestamp": "2026-02-22T11:18:00.764903",
  "user_id": "bob",
  "amount": 500,
  "balance": 500
}
```

**Транзакція 3: Charlie вивід 200**
```bash
curl -X POST "http://localhost:5000/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "charlie", "amount": -200}'
```

**Результат:**
```json
{
  "transaction_id": "1771759080814004",
  "timestamp": "2026-02-22T11:18:00.814023",
  "user_id": "charlie",
  "amount": -200,
  "balance": -200
}
```

**Транзакція 4: Alice депозит 500 ще**
```bash
curl -X POST "http://localhost:5000/transaction" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "alice", "amount": 500}'
```

**Результат:**
```json
{
  "transaction_id": "1771759080859989",
  "timestamp": "2026-02-22T11:18:00.860031",
  "user_id": "alice",
  "amount": 500,
  "balance": 1500
}
```

### Тест 2: Отримання інформації користувача

**Запит інформації Alice:**
```bash
curl -X GET "http://localhost:5000/user/alice"
```

**Результат:**
```json
{
  "user_id": "alice",
  "balance": 1500,
  "transaction_count": 2,
  "transactions": [
    {
      "transaction_id": "1771759080691300",
      "user_id": "alice",
      "amount": 1000,
      "timestamp": "2026-02-22T11:18:00.696045"
    },
    {
      "transaction_id": "1771759080859989",
      "user_id": "alice",
      "amount": 500,
      "timestamp": "2026-02-22T11:18:00.862888"
    }
  ]
}
```

**Запит інформації Bob:**
```bash
curl -X GET "http://localhost:5000/user/bob"
```

**Результат:** Balance: 500, Transaction count: 1

**Запит інформації Charlie:**
```bash
curl -X GET "http://localhost:5000/user/charlie"
```

**Результат:** Balance: -200, Transaction count: 1

### Тест 4: Отримання всіх рахунків

```bash
curl -X GET "http://localhost:5000/accounts"
```

**Результат:**
```json
{
  "total_accounts": 3,
  "balances": {
    "alice": 1500,
    "bob": 500,
    "charlie": -200
  }
}
```

**Висновок**: Всі баланси обчислені правильно! 
- Alice: 1000 + 500 = 1500 ✓
- Bob: 500 ✓
- Charlie: -200 ✓

---

### Скріншоти запитів

#### Скріншот 1: Перші POST запити (Alice, Bob, Charlie)
![Скріншот 1 - POST запити](images/photo_2026-02-22_06-36-27.jpg)

#### Скріншот 2: GET запити (Отримання інформації користувачів та всіх рахунків)
![Скріншот 2 - GET запити](images/photo_2026-02-22_06-38-36.jpg)

---

## 4. Результати тестування продуктивності

### Сценарій 1: 5 клієнтів × 100 транзакцій до власних рахунків

**Очікуваний результат**: Кожен з 5 рахунків повинен мати баланс 100

```
============================================================
SCENARIO 1 RESULTS
============================================================
Total time: 2.55 seconds
Total transactions: 500
Requests/second: 196.03
Logging service time: 4127.26 ms
Counter service time: 4045.90 ms

Final balances:
  ✓ user_1: 100 (expected 100)
  ✓ user_2: 100 (expected 100)
  ✓ user_3: 100 (expected 100)
  ✓ user_4: 100 (expected 100)
  ✓ user_5: 100 (expected 100)
Accuracy: PASS ✓
============================================================
```

### Сценарій 2: 5 клієнтів × 100 транзакцій до ОДНОГО рахунку

**Очікуваний результат**: Один спільний рахунок повинен мати баланс 500

```
============================================================
SCENARIO 2 RESULTS
============================================================
Total time: 2.56 seconds
Total transactions: 500
Requests/second: 195.54
Logging service time: 4205.49 ms
Counter service time: 4152.30 ms

Final balance for shared_account: 500 (expected 500)
Accuracy: PASS 
============================================================
```

---

## 5. Аналіз результатів

### Пропускна спроможність
- **Сценарій 1**: 196.03 запитів/сек
- **Сценарій 2**: 195.54 запитів/сек
- **Висновок**: Система стабільна, продуктивність однакова при розподіленому та сконцентрованому навантаженні

### Розподіл часу обробки
- **Logging Service**: ~4150 ms на 500 запитів (~8.3 ms на запит)
- **Counter Service**: ~4100 ms на 500 запитів (~8.2 ms на запит)
- **Висновок**: Час виконання збалансований, обидва сервіси беруть приблизно однак много часу

### Коректність
- **Сценарій 1**: PASS - Всі баланси правильні
- **Сценарій 2**: PASS - Спільний рахунок має правильний баланс

### Ключові спостереження
1. **Синхронна обробка**: Система обробляє транзакції послідовно, чекаючи на обидва сервіси (logging та counter)
2. **Стабільність**: Не було втрати даних чи неправильних розрахунків
3. **Масштабованість**: Система проходить обидва сценарії без помилок
4. **Переваги розподіленої архітектури**: Сервіси можна масштабувати незалежно

---

## 6. Консоль сервісів

### Facade Service Log (вирізка)
```
[FACADE-SERVICE] Starting on port 5000...
 * Running on http://127.0.0.1:5000
...
127.0.0.1 - - [22/Feb/2026 06:18:00] "POST /transaction HTTP/1.1" 200 -
127.0.0.1 - - [22/Feb/2026 06:18:00] "GET /user/alice HTTP/1.1" 200 -
127.0.0.1 - - [22/Feb/2026 06:18:00] "GET /accounts HTTP/1.1" 200 -
127.0.0.1 - - [22/Feb/2026 06:18:01] "GET /metrics HTTP/1.1" 200 -
```

### Counter Service Log (вирізка)
```
[COUNTER-SERVICE] Starting on port 5002...
 * Running on http://127.0.0.1:5002
...
127.0.0.1 - - [22/Feb/2026 06:18:00] "POST /update HTTP/1.1" 200 -
127.0.0.1 - - [22/Feb/2026 06:18:00] "GET /balance/alice HTTP/1.1" 200 -
127.0.0.1 - - [22/Feb/2026 06:18:01] "GET /accounts HTTP/1.1" 200 -
```

### Logging Service Log (вирізка)
```
[LOGGING-SERVICE] Starting on port 5001...
 * Running on http://127.0.0.1:5001
...
127.0.0.1 - - [22/Feb/2026 06:18:00] "POST /log HTTP/1.1" 200 -
127.0.0.1 - - [22/Feb/2026 06:18:00] "GET /transactions/alice HTTP/1.1" 200 -
127.0.0.1 - - [22/Feb/2026 06:18:50] "POST /reset HTTP/1.1" 200 -
```
---

## 7. Запуск системи

### Використання Docker Compose
```bash
docker-compose up --build
```

### Запуск локально (розробка)
```bash
# Terminal 1: Counter Service
cd counter-service
pip install -r requirements.txt
python app.py

# Terminal 2: Logging Service
cd logging-service
pip install -r requirements.txt
python app.py

# Terminal 3: Facade Service
cd facade-service
pip install -r requirements.txt
python app.py
```

### Запуск тестів продуктивності
```bash
cd client
pip install -r requirements.txt
python load_test.py
```


