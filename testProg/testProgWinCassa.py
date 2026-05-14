import random
import time
from datetime import datetime

def send_check(check_number):
    # Сообщение о начале отправки
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Отправка чека...")
    time.sleep(0.5)
    
    # Номер чека
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Чек №{check_number}")
    time.sleep(0.3)
    
    # Генерация случайной суммы без НДС
    amount_without_vat = random.randint(50, 500)
    vat_rate = 22
    vat_amount = amount_without_vat * vat_rate / 100
    
    # Данные о чеке
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Данные о чеке:")
    print(f"  НДС: {vat_rate} %")
    print(f"  Сумма без НДС: {amount_without_vat}")
    print(f"  Сумма НДС: {vat_amount:.2f}")
    print(f"  Итого: {amount_without_vat + vat_amount:.2f}")
    print("-" * 40)

# Основная программа
def main():
    print("=" * 50)
    print("ИМИТАЦИЯ ОТПРАВКИ ЧЕКОВ НА КАССУ")
    print("=" * 50)
    print(f"Время запуска: {datetime.now().strftime('%H:%M:%S')}")
    print("Чеки будут отправляться каждые 5 секунд")
    print("Для остановки нажмите Ctrl+C")
    print("=" * 50)
    print()
    
    check_number = 1
    
    try:
        while True:
            print(f"\n>>> ОБРАБОТКА ЧЕКА №{check_number} <<<")
            print(f"Время: {datetime.now().strftime('%H:%M:%S')}")
            send_check(check_number)
            print(f"✅ Чек №{check_number} успешно отправлен")
            print(f"⏱️  Следующий чек через 5 секунд...\n")
            check_number += 1
            time.sleep(5)
            
    except KeyboardInterrupt:
        print("\n" + "=" * 50)
        print("⚠️  ПРОГРАММА ОСТАНОВЛЕНА ПОЛЬЗОВАТЕЛЕМ")
        print(f"📊 Всего отправлено чеков: {check_number - 1}")
        print(f"🕐 Время завершения: {datetime.now().strftime('%H:%M:%S')}")
        print("=" * 50)

if __name__ == "__main__":
    main()