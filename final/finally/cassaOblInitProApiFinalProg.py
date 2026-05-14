import os
import sys
import json
import requests
import urllib3
import time
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta
import pymssql
import select
from typing import Dict, List, Any, Optional, Tuple, Union
from decimal import Decimal

from typing import Dict, List, Any, Optional, Tuple, Union
from decimal import Decimal



# Глобальные переменные для контроля закрытия программы
program_running = True  
processing_active = False  
processing_complete = False  
exit_confirmed = False  
console_window_handle = None
close_requested = False 

# Добавляем обработчик закрытия консольного окна для Windows
if sys.platform == 'win32':
    # Определяем константы и функции Windows API
    HWND = wintypes.HWND
    LPARAM = wintypes.LPARAM
    WPARAM = wintypes.WPARAM
    LPCSTR = ctypes.c_char_p
    UINT = ctypes.c_uint
    
    # ID для сообщений
    WM_CLOSE = 0x0010
    WM_QUIT = 0x0012
    WM_DESTROY = 0x0002
    WM_SYSCOMMAND = 0x0112
    SC_CLOSE = 0xF060
    
    # Функции Windows API
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    
    # Функция для получения дескриптора окна
    GetConsoleWindow = kernel32.GetConsoleWindow
    GetConsoleWindow.restype = HWND
    GetConsoleWindow.argtypes = []
    
    # Функция для отправки сообщения
    SendMessage = user32.SendMessageW
    SendMessage.restype = LPARAM
    SendMessage.argtypes = [HWND, UINT, WPARAM, LPARAM]
    
    # Функция для показа диалогового окна
    MessageBox = user32.MessageBoxW
    MessageBox.restype = ctypes.c_int
    MessageBox.argtypes = [HWND, ctypes.c_wchar_p, ctypes.c_wchar_p, UINT]
    
    # Функция для установки обработчика
    SetConsoleCtrlHandler = kernel32.SetConsoleCtrlHandler
    SetConsoleCtrlHandler.restype = ctypes.c_bool
    SetConsoleCtrlHandler.argtypes = [ctypes.c_void_p, ctypes.c_bool]
    
    # Функция для установки обработчика закрытия окна
    SetWindowLong = user32.SetWindowLongW
    SetWindowLong.restype = ctypes.c_long
    SetWindowLong.argtypes = [HWND, ctypes.c_int, ctypes.c_long]
    
    GWL_WNDPROC = -4
    
    # Константы для MessageBox
    MB_YESNO = 0x00000004
    MB_ICONQUESTION = 0x00000020
    MB_ICONWARNING = 0x00000030
    MB_DEFBUTTON2 = 0x00000100
    MB_SYSTEMMODAL = 0x00001000
    MB_SETFOREGROUND = 0x00010000
    MB_TOPMOST = 0x00040000
    
    IDYES = 6
    IDNO = 7
    
    # Сохраняем оригинальную процедуру окна
    original_wndproc = None
    
    # Функция для показа диалога подтверждения закрытия
    def show_close_confirmation():
        """Показывает диалог подтверждения закрытия"""
        try:
            hwnd = GetConsoleWindow()
            if hwnd:
                # Всегда показываем диалог с вопросом
                if processing_active:
                    # Если идет обработка, показываем специальное предупреждение
                    result = MessageBox(
                        hwnd,
                        "ВНИМАНИЕ! Идет загрузка чеков на кассу!\n\n"
                        "Если вы закроете программу сейчас, процесс будет прерван!\n"
                        "Отправленные чеки могут быть не сохранены в базе данных.\n\n"
                        "Вы действительно хотите прервать выполнение программы?",
                        "ПРЕДУПРЕЖДЕНИЕ - ИДЕТ ЗАГРУЗКА",
                        MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_SYSTEMMODAL | MB_TOPMOST
                    )
                elif processing_complete:
                    # Если обработка завершена
                    result = MessageBox(
                        hwnd,
                        "Обработка чеков завершена.\n\n"
                        "Вы хотите закрыть программу?",
                        "Завершение работы",
                        MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 | MB_SYSTEMMODAL | MB_TOPMOST
                    )
                else:
                    # Если программа еще не начинала обработку
                    result = MessageBox(
                        hwnd,
                        "Вы точно хотите закрыть программу?",
                        "Подтверждение закрытия",
                        MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 | MB_SYSTEMMODAL | MB_TOPMOST
                    )
                
                return result == IDYES
            return True
        except Exception as e:
            print(f"\nОшибка при показе диалога: {e}")
            return True
    
    # Определяем тип для процедуры окна
    WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_long, HWND, UINT, WPARAM, LPARAM)
    
    @WNDPROC
    def custom_wndproc(hwnd, msg, wparam, lparam):
        """Кастомная процедура обработки сообщений окна"""
        global program_running, exit_confirmed, original_wndproc, close_requested
        
        # Перехватываем сообщение о закрытии окна
        if msg == WM_CLOSE or (msg == WM_SYSCOMMAND and wparam == SC_CLOSE):
            # Показываем диалог подтверждения
            user_wants_to_exit = show_close_confirmation()
            
            if user_wants_to_exit:
                # Пользователь подтвердил закрытие
                program_running = False
                exit_confirmed = True
                close_requested = True
                # Разрешаем закрытие окна - вызываем оригинальную процедуру
                if original_wndproc:
                    return original_wndproc(hwnd, msg, wparam, lparam)
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
            else:
                # Пользователь отказался - блокируем закрытие
                return 0  # Возвращаем 0, чтобы заблокировать обработку сообщения
        
        # Для всех остальных сообщений вызываем оригинальную процедуру
        if original_wndproc:
            return original_wndproc(hwnd, msg, wparam, lparam)
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
    
    def setup_console_handler():
        """Настраивает перехват закрытия окна консоли"""
        global original_wndproc, console_window_handle
        
        try:
            # Получаем дескриптор окна консоли
            hwnd = GetConsoleWindow()
            console_window_handle = hwnd
            
            if hwnd:
                # Устанавливаем новый обработчик сообщений
                original_wndproc = SetWindowLong(hwnd, GWL_WNDPROC, custom_wndproc)
                
                if original_wndproc:
                    print("✓ Обработчик закрытия окна успешно установлен")
                    print("   При попытке закрыть окно появится диалог подтверждения")
                    return True
                else:
                    error = ctypes.get_last_error()
                    print(f"⚠ Не удалось установить обработчик окна (ошибка: {error})")
                    return False
            else:
                print("⚠ Не удалось получить дескриптор окна консоли")
                return False
                
        except Exception as e:
            print(f"Ошибка при настройке обработчика: {e}") 
            return False

    # Альтернативный метод через SetConsoleCtrlHandler
    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)
    def console_handler(ctrl_type):
        global program_running, exit_confirmed
        
        # CTRL_CLOSE_EVENT = 2 (закрытие консоли)
        if ctrl_type == 2:
            # Показываем диалог подтверждения
            user_wants_to_exit = show_close_confirmation()
            
            if user_wants_to_exit:
                # Если пользователь подтвердил выход, разрешаем закрытие
                program_running = False
                exit_confirmed = True
                return False  # False = разрешить закрытие
            else:
                # Если пользователь отказался, блокируем закрытие
                return True  # True = заблокировать закрытие
        
        return False
    
    def setup_console_ctrl_handler():
        """Устанавливает обработчик системных событий (альтернативный метод)"""
        try:
            if SetConsoleCtrlHandler(console_handler, True):
                print("✓ Системный обработчик событий установлен")
                return True
            else:
                print("Не удалось установить системный обработчик") 
                return False
        except Exception as e:
            print(f"Ошибка при установке системного обработчика: {e}") 
            return False
    
    # Пробуем оба метода
    handler_installed = setup_console_handler()
    if not handler_installed:
        setup_console_ctrl_handler()

# Функция для проверки, нужно ли продолжать выполнение
def should_continue():
    """Проверяет, должна ли программа продолжать работу"""
    global program_running
    return program_running

# Отключение предупреждений SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)



# Определяем базовую директорию (где находится исполняемый файл)
if getattr(sys, 'frozen', False):
    # Если программа запущена как .exe (собранный PyInstaller)
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # Если программа запущена как .py скрипт
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Папки для логов и результатов
LOG_DIR = os.path.join(BASE_DIR, "logs")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
DATA_DIR = os.path.join(BASE_DIR, "data")

# Путь для логов
LOG_FILE = os.path.join(LOG_DIR, "initpro_kassa.log")

# Создаем все необходимые папки
for directory in [LOG_DIR, RESULTS_DIR, DATA_DIR]:
    if not os.path.exists(directory):
        os.makedirs(directory)
        print(f"Создана папка: {directory}")


USE_PROXY = False  # True - использовать прокси, False - прямое соединение

# Настройки прокси (используются только если USE_PROXY = True)
PROXY_HOST = '192.168.1.2'
PROXY_PORT = 8080
PROXY_USER = 'kuzminiv'
PROXY_PASS = '04022026Q!'
PROXY_URL = f"http://{PROXY_USER}:{PROXY_PASS}@{PROXY_HOST}:{PROXY_PORT}"

# Настройки SQL Server
SQL_SERVER = '192.168.1.224'
SQL_PORT = 1433
SQL_DATABASE = None  # Определится автоматически
SQL_USERNAME = 'kuzmin'
SQL_PASSWORD = '76543210'

# Настройки API Инитпро-Касса согласно документации v2.1.2
INITPRO_API_BASE_URL_PRODUCTION = "https://kassa.initpro.ru/atl/api"
INITPRO_API_BASE_URL_TEST = "https://kassa-test.initpro.ru/atl/api"
INITPRO_API_BASE_URL = INITPRO_API_BASE_URL_PRODUCTION

# Версия API
API_VERSION = "v4"  # v4 для ФФД 1.05, v5 для ФФД 1.2

# Данные для авторизации
LOGIN = "zTaMfyB"
PASSWORD = "vH5Ay0awzkt2R8TP"
GROUP_CODE = "rji7156zeV" # 3nQaLk7T6x - для касс Газпрома

# Данные компании
COMPANY_CONFIG = {
    "email": "mail@oblgaz.nnov.ru",
    "inn": "5262390050",
    "payment_address": "https://shop.oblgaznnov.ru",
}



def parse_arguments():
    """Парсинг аргументов командной строки"""
    parser = argparse.ArgumentParser(description='Загрузка чеков в Инитпро-Касса за указанную дату')
    parser.add_argument('date', type=str, nargs='?', help='Дата в формате ГГГГММДД (например: 20260319)')
    
    args = parser.parse_args()
    
    # Если дата не передана, запрашиваем её интерактивно
    if not args.date:
        print("\nДата не указана в командной строке.")
        while True:
            date_input = input("Введите дату в формате ГГГГММДД (например, 20260319): ").strip()
            if len(date_input) == 8 and date_input.isdigit():
                args.date = date_input
                break
            else:
                print("Ошибка: дата должна быть в формате ГГГГММДД (8 цифр)")
    
    return args.date

def parse_date(date_str: str) -> Tuple[datetime, datetime]:
    """
    Преобразует строку с датой в формате ГГГГММДД в объекты datetime
    Возвращает (start_date, end_date) где start_date и end_date - одна и та же дата,
    но end_date используется для фильтрации с учетом времени (до конца дня)
    """
    try:
        year = int(date_str[0:4])
        month = int(date_str[4:6])
        day = int(date_str[6:8])
        
        # Начало дня (00:00:00)
        start_date = datetime(year, month, day, 0, 0, 0)
        # Конец дня (23:59:59) - для фильтрации используем следующий день
        end_date = start_date + timedelta(days=1)
        
        print(f"Период обработки: {start_date.strftime('%d.%m.%Y')} (весь день)")
        return start_date, end_date
    except (ValueError, IndexError) as e:
        print(f"Ошибка парсинга даты '{date_str}': {e}")
        print("Дата должна быть в формате ГГГГММДД (например: 20260319)")
        sys.exit(1)



class InitproKassaAPI:
    def __init__(self, login: str, password: str, group_code: str, api_version: str = "v4"):
        self.login = login
        self.password = password
        self.group_code = group_code
        self.api_version = api_version
        self.token = None
        self.token_expiry = None
        self.base_url = f"{INITPRO_API_BASE_URL}/{api_version}"
        self.sent_receipts = set()  # Храним sent external_ids
        
    def get_proxies(self):
        """Возвращает настройки прокси если они включены"""
        if USE_PROXY:
            return {"http": PROXY_URL, "https": PROXY_URL}
        return None
        
    def setup_proxy(self):
        """Настраивает переменные окружения для прокси если нужно"""
        if USE_PROXY:
            os.environ['HTTP_PROXY'] = PROXY_URL
            os.environ['HTTPS_PROXY'] = PROXY_URL
            os.environ['NO_PROXY'] = 'localhost,127.0.0.1'
            print(f"Настроен прокси: {PROXY_HOST}:{PROXY_PORT}")
        else:
            # Очищаем переменные прокси если они были установлены ранее
            os.environ.pop('HTTP_PROXY', None)
            os.environ.pop('HTTPS_PROXY', None)
            os.environ.pop('NO_PROXY', None)
            print("Прокси не используется (прямое соединение)")
        
    def get_auth_token(self, force_renew: bool = False, method: str = "GET") -> Optional[str]:
        """Получение авторизационного токена (два метода согласно документации)"""
        if not force_renew and self.token and self.token_expiry:
            if datetime.now() < self.token_expiry:
                return self.token
        
        if method.upper() == "GET":
            # Метод GET с параметрами в URL (стр. 10 документации)
            url = f"{self.base_url}/getToken?login={self.login}&pass={self.password}"
            headers = {}
            payload = None
        else:
            # Метод POST с JSON телом (стр. 9 документации)
            url = f"{self.base_url}/getToken"
            headers = {"Content-Type": "application/json; charset=utf-8"}
            payload = {"login": self.login, "pass": self.password}
        
        try:
            print(f"Попытка получения токена методом {method}...")
            print(f"URL: {url}")
            if USE_PROXY:
                print(f"Используется прокси: {PROXY_HOST}:{PROXY_PORT}")
            else:
                print(f"Используется прямое соединение")
            
            if method.upper() == "GET":
                response = requests.get(
                    url,
                    headers=headers,
                    proxies=self.get_proxies(),
                    verify=False,
                    timeout=30
                )
            else:
                response = requests.post(
                    url,
                    json=payload,
                    headers=headers,
                    proxies=self.get_proxies(),
                    verify=False,
                    timeout=30
                )
            
            print(f"Статус ответа: {response.status_code}")
            print(f"Ответ: {response.text[:200]}...")
            
            if response.status_code == 200:
                data = response.json()
                if data.get("error") is None:
                    self.token = data.get("token")
                    self.token_expiry = datetime.now() + timedelta(hours=24)
                    print(f"Токен получен успешно. Действует до: {self.token_expiry}")
                    print(f"Токен (первые 20 символов): {self.token[:20] if self.token else 'None'}...")
                    return self.token
                else:
                    error_text = data.get('error', {}).get('text', 'Неизвестная ошибка')
                    error_code = data.get('error', {}).get('code', '')
                    print(f"Ошибка получения токена (код {error_code}): {error_text}")
            else:
                print(f"Ошибка HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            print(f"Ошибка при получении токена: {e}")
            import traceback
            traceback.print_exc()
            
        return None
    
    def register_receipt(self, receipt_data: Dict, operation: str = "sell", 
                     wait_for_result: bool = True, timeout_seconds: int = 30,
                     db_manager: Optional['DatabaseManager'] = None) -> Tuple[bool, Dict]:
        """
        Регистрация чека в ККТ с опциональным ожиданием результата
        и сохранением номера чека в БД
        """
        
        external_id = receipt_data.get('external_id')
        if external_id in self.sent_receipts:
            print(f"!!! Чек с external_id={external_id} уже отправлялся ранее!")
            return False, {"error": "Дублирование external_id"}

        print(f"\n{'='*50}")
        print(f"ОТПРАВКА ЧЕКА")
        print(f"{'='*50}")
        print(f"External ID: {external_id}")
        print(f"Операция: {operation}")
        print(f"Ожидание результата: {'ДА' if wait_for_result else 'НЕТ'}")
        if wait_for_result:
            print(f"Таймаут ожидания: {timeout_seconds} сек")
        if USE_PROXY:
            print(f"Прокси: {PROXY_HOST}:{PROXY_PORT}")
        else:
            print(f"Прокси: не используется (прямое соединение)")
        print(f"{'='*50}")

        token = self.get_auth_token(method="GET")
        if not token:
            token = self.get_auth_token(method="POST")
        
        if not token:
            return False, {"error": "Не удалось получить токен авторизации"}
        
        valid_operations = ["sell", "sell_refund", "sell_correction", 
                            "buy", "buy_refund", "buy_correction",
                            "sell_refund_correction", "buy_refund_correction"]
        
        if operation not in valid_operations:
            return False, {"error": f"Недопустимая операция: {operation}"}
        
        url = f"{self.base_url}/{self.group_code}/{operation}"
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Token": token
        }
        
        # Сохраняем данные для связи с БД
        db_record_ids = receipt_data.pop('_db_record_ids', None)
        original_receipt_data = receipt_data.copy()
        
        try:
            print(f"URL: {url}")
            print(f"Group code: {self.group_code}")
            
            # Логируем основные данные чека
            receipt_sum = receipt_data.get('receipt', {}).get('total', 0)
            client_name = receipt_data.get('receipt', {}).get('client', {}).get('name', 'Не указано')
            print(f"Сумма: {receipt_sum} руб.")
            print(f"Клиент: {client_name}")
            
            start_time = time.time()
            response = requests.post(
                url,
                json=receipt_data,
                headers=headers,
                proxies=self.get_proxies(),
                verify=False,
                timeout=60
            )
            
            request_time = time.time() - start_time
            print(f"Время запроса: {request_time:.2f} сек")
            
            result = response.json() if response.text else {}
            
            if response.status_code in [200, 201]:
                success = True
                if success:
                    self.sent_receipts.add(external_id)
                
                uuid = result.get('uuid')
                status = result.get('status')
                
                print(f"✓ Чек принят сервером")
                print(f"  UUID: {uuid}")
                print(f"  Статус: {status}")
                
                # Если запрошено ожидание результата и чек в статусе ожидания
                if wait_for_result and uuid and status == "wait":
                    print(f"\n Ожидание фискализации (макс. {timeout_seconds} секунд)...")
                    receipt_result = self.wait_for_receipt_processing(
                        uuid=uuid, 
                        timeout_seconds=timeout_seconds
                    )
                    
                    # Объединяем результаты
                    if receipt_result:
                        result.update(receipt_result)
                        print(f"\nФискализация завершена")
                        
                        # Сохраняем номер чека в БД
                        if db_manager and db_record_ids:
                            self.save_receipt_number_to_db(db_manager, result, db_record_ids)
                
                return True, result
            else:
                print(f"✗ Ошибка регистрации чека")
                print(f"  Код HTTP: {response.status_code}")
                print(f"  Ответ: {result}")
                return False, result
                
        except requests.exceptions.Timeout:
            error_msg = f"Таймаут при отправке чека (60 секунд)"
            print(f"✗ {error_msg}")
            return False, {"error": error_msg}
            
        except requests.exceptions.ConnectionError:
            error_msg = f"Ошибка соединения с сервером"
            print(f"✗ {error_msg}")
            return False, {"error": error_msg}
            
        except Exception as e:
            print(f"✗ Ошибка при регистрации чека: {e}")
            import traceback
            traceback.print_exc()
            return False, {"error": str(e)}
    
    def wait_for_receipt_processing(self, uuid: str, timeout_seconds: int = 30, poll_interval: int = 2) -> Optional[Dict]:
        """
        Ожидание завершения обработки чека с периодическим опросом статуса
        """
        start_time = time.time()
        last_status = None
        poll_count = 0
        
        print(f"Начало ожидания фискализации...")
        print(f"UUID: {uuid}")
        print(f"Максимальное время ожидания: {timeout_seconds} секунд")
        print(f"Интервал опроса: {poll_interval} секунд")
        
        while time.time() - start_time < timeout_seconds:
            poll_count += 1
            success, status_result = self.get_receipt_status(uuid)
            
            if not success:
                error_msg = status_result.get('error', 'Неизвестная ошибка')
                print(f"Ошибка при запросе статуса чека (попытка {poll_count}): {error_msg}")
                time.sleep(poll_interval)
                continue
            
            current_status = status_result.get('status')
            
            # Показываем прогресс только если статус изменился
            if current_status != last_status:
                if current_status == 'done':
                    print(f" Фискализация завершена!")
                elif current_status == 'fail':
                    print(f" Фискализация завершена с ошибкой")
                else:
                    print(f"Статус: {current_status}")
                last_status = current_status
            
            if current_status == 'done':
                elapsed = time.time() - start_time
                print(f" Фискализация завершена за {elapsed:.1f} секунд")
                print(f"   Всего опросов: {poll_count}")
                
                payload = status_result.get('payload', {})
                
                # Извлекаем номер чека и другие фискальные данные
                receipt_info = {
                    'fiscal_receipt_number': payload.get('fiscal_receipt_number'),  # № чека в смене
                    'fiscal_document_number': payload.get('fiscal_document_number'),  # Номер ФД (сквозной)
                    'shift_number': payload.get('shift_number'),  # Номер смены
                    'receipt_date': payload.get('receipt_datetime'),  # Дата чека
                    'fn_number': payload.get('fn_number'),  # Номер ФН
                    'ecr_registration_number': payload.get('ecr_registration_number'),  # Рег. номер ККТ
                    'fiscal_document_attribute': payload.get('fiscal_document_attribute'),  # ФПД
                    'total': payload.get('total'),  # Сумма чека
                    'fns_site': payload.get('fns_site'),  # Сайт ФНС
                    'status': 'done'
                }
                
                print(f"\nФИСКАЛЬНЫЕ ДАННЫЕ:")
                print(f"   № чека в смене: {receipt_info['fiscal_receipt_number']}")
                print(f"   Номер ФД (СКВОЗНОЙ): {receipt_info['fiscal_document_number']}")
                print(f"   Смена: {receipt_info['shift_number']}")
                print(f"   Дата: {receipt_info['receipt_date']}")
                print(f"   ФПД: {receipt_info['fiscal_document_attribute']}")
                print(f"   Рег. номер ККТ: {receipt_info['ecr_registration_number']}")
                print(f"   Номер ФН: {receipt_info['fn_number']}")
                print(f"   Сумма: {receipt_info['total']} руб.")
                print(f"   Сайт ФНС: {receipt_info['fns_site']}")
                
                return {
                    'receipt_info': receipt_info,
                    'full_response': status_result,
                    'processing_time': elapsed,
                    'poll_count': poll_count
                }
            
            elif current_status == 'fail':
                elapsed = time.time() - start_time
                print(f"Фискализация завершена с ошибкой за {elapsed:.1f} секунд")
                error_info = status_result.get('error', {})
                print(f"   Код ошибки: {error_info.get('code')}")
                print(f"   Текст ошибки: {error_info.get('text')}")
                return {
                    'receipt_info': {'status': 'fail', 'error': error_info},
                    'full_response': status_result,
                    'processing_time': elapsed,
                    'poll_count': poll_count
                }
            
            else:
                # Статус 'wait' или другой - продолжаем ожидание
                elapsed = time.time() - start_time
                if poll_count % 5 == 0:  # Показываем прогресс каждые 5 опросов
                    print(f"Ожидание... {elapsed:.0f}/{timeout_seconds} сек (опрос {poll_count})")
                time.sleep(poll_interval)
        
        print(f" Таймаут ожидания фискализации ({timeout_seconds} секунд)") 
        print(f"   Всего опросов: {poll_count}")
        print(f"   Последний статус: {last_status}")
        return None
    
    def get_receipt_status(self, uuid: str) -> Tuple[bool, Dict]:
        """Получение статуса обработки чека"""
        token = self.get_auth_token()
        if not token:
            return False, {"error": "Не удалось получить токен авторизации"}
        
        url = f"{self.base_url}/{self.group_code}/report/{uuid}"
        headers = {"Token": token}
        
        try:
            response = requests.get(
                url,
                headers=headers,
                proxies=self.get_proxies(),
                verify=False,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                return True, result
            else:
                return False, {"error": f"HTTP {response.status_code}: {response.text}"}
            
        except Exception as e:
            print(f"Ошибка при получении статуса чека: {e}")
            return False, {"error": str(e)}
    
    def save_receipt_number_to_db(self, db_manager, result: Dict, record_ids: List[int]) -> bool:
        """
        Сохраняет СКВОЗНОЙ НОМЕР ЧЕКА (fiscal_document_number) в колонку num_doc1c
        """
        if not result or not record_ids:
            print("Нет данных для сохранения в БД")
            return False
        
        receipt_info = result.get('receipt_info', {})
        
        # ПОЛУЧАЕМ НУЖНЫЕ НОМЕРА
        fiscal_doc_number = receipt_info.get('fiscal_document_number')  # Сквозной номер
        fiscal_receipt_number = receipt_info.get('fiscal_receipt_number')  # Номер за смену
        
        print(f"\nПОЛУЧЕНЫ НОМЕРА ИЗ API:")
        print(f"   - Номер чека за смену: {fiscal_receipt_number}")
        print(f"   - СКВОЗНОЙ НОМЕР ЧЕКА: {fiscal_doc_number} (СОХРАНЯЕМ ЭТОТ)")
        
        # СОХРАНЯЕМ ИМЕННО fiscal_document_number
        receipt_number_to_save = fiscal_doc_number
        
        if not receipt_number_to_save:
            print("Сквозной номер чека не получен от API")
            return False
        
        print(f"\nСохранение СКВОЗНОГО номера чека {receipt_number_to_save} в БД для записей: {record_ids}")
        
        conn = db_manager.get_connection()
        if not conn:
            print("Не удалось подключиться к БД")
            return False
        
        try:
            cursor = conn.cursor()
            success_count = 0
            
            for record_id in record_ids:
                try:
                    record_id_str = str(record_id)
                    
                    # Обновляем num_doc1c
                    update_query = """
                    UPDATE io_check_export 
                    SET num_doc1c = %s
                    WHERE id = %s
                    """
                    
                    cursor.execute(update_query, (str(receipt_number_to_save), record_id_str))
                    
                    if cursor.rowcount > 0:
                        success_count += 1
                        print(f"  ✓ ID {record_id}: обновлен, установлен номер {receipt_number_to_save}")
                    else:
                        print(f"  ✗ ID {record_id}: запись не найдена")
                        
                except Exception as e:
                    print(f"  ✗ Ошибка при обновлении ID {record_id}: {e}")
                    conn.rollback()
                    return False
            
            # Подтверждаем транзакцию
            conn.commit()
            print(f"Сквозной номер чека {receipt_number_to_save} сохранен для {success_count} из {len(record_ids)} записей")
            return True
            
        except Exception as e:
            print(f"Ошибка при сохранении в БД: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()


# ==============================================
# КЛАСС ДЛЯ РАБОТЫ С БАЗОЙ ДАННЫХ
# ==============================================

class DatabaseManager:
    def __init__(self):
        self.connection = None
        self.database_name = None


    def fix_encoding(self, value: Any) -> Any:
        """
        Исправляет кодировку для строк, полученных из MSSQL на Windows
        Пробует различные варианты декодирования
        """
        if not isinstance(value, str):
            return value
        
        try:
            # Проверяем, есть ли в строке не-ascii символы
            if any(ord(c) > 127 for c in value):
                # Пробуем разные варианты перекодировки
                try:
                    # Вариант 1: latin-1 -> cp1251 (самый частый случай)
                    return value.encode('latin-1').decode('cp1251')
                except UnicodeEncodeError:
                    try:
                        # Вариант 2: cp1252 -> utf-8
                        return value.encode('cp1252').decode('utf-8')
                    except UnicodeEncodeError:
                        try:
                            # Вариант 3: прямой decode из cp1251
                            return value.encode('utf-8').decode('cp1251')
                        except UnicodeEncodeError:
                            # Если ничего не помогло, возвращаем как есть
                            return value
        except Exception:
            pass
        
        return value
        
    def setup_proxy(self):
        """Настраивает переменные окружения для прокси если нужно"""
        if USE_PROXY:
            os.environ['HTTP_PROXY'] = PROXY_URL
            os.environ['HTTPS_PROXY'] = PROXY_URL
            os.environ['NO_PROXY'] = 'localhost,127.0.0.1'
        else:
            # Очищаем переменные прокси если они были установлены ранее
            os.environ.pop('HTTP_PROXY', None)
            os.environ.pop('HTTPS_PROXY', None)
            os.environ.pop('NO_PROXY', None)
        
    def get_connection(self, database: str = None) -> Optional[pymssql.Connection]:
        """Устанавливаем соединение с SQL Server"""
        try:
            conn = pymssql.connect(
                server=SQL_SERVER,
                port=SQL_PORT,
                user=SQL_USERNAME,
                password=SQL_PASSWORD,
                database=database or (self.database_name if self.database_name else 'master'),
                as_dict=True
            )
            return conn
        except pymssql.Error as e:
            print(f"Ошибка подключения к SQL Server: {e}")
            return None
    
    def find_correct_database(self) -> Optional[str]:
        """Находим базу данных с таблицей io_check_export"""
        conn = self.get_connection('master')
        if not conn:
            return None
        
        try:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT name 
            FROM sys.databases 
            WHERE state = 0 AND name NOT IN ('master', 'model', 'msdb', 'tempdb')
            ORDER BY name
            """)
            
            databases = [row['name'] for row in cursor.fetchall()]
            
            for db_name in databases:
                print(f"Проверяем базу данных: {db_name}...")
                test_conn = self.get_connection(db_name)
                if not test_conn:
                    continue
                
                try:
                    cursor_test = test_conn.cursor()
                    # Проверяем наличие обеих таблиц
                    cursor_test.execute("""
                    SELECT TABLE_NAME 
                    FROM INFORMATION_SCHEMA.TABLES 
                    WHERE TABLE_NAME IN ('io_check_export', 'to_ao') 
                      AND TABLE_TYPE = 'BASE TABLE'
                    """)
                    
                    tables = cursor_test.fetchall()
                    table_names = [t['TABLE_NAME'] for t in tables]
                    
                    if 'io_check_export' in table_names:
                        print(f"✓ Найдена таблица io_check_export в БД: {db_name}")
                        self.database_name = db_name
                        
                        if 'to_ao' in table_names:
                            print(f"✓ Найдена таблица to_ao в БД: {db_name}")
                        else:
                            print(f"Таблица to_ao не найдена в БД: {db_name}") 
                        
                        return db_name
                        
                except pymssql.Error:
                    continue
                finally:
                    test_conn.close()
                    
        except pymssql.Error as e:
            print(f"Ошибка поиска БД: {e}")
        finally:
            conn.close()
    
        print("!!! Таблица io_check_export не найдена ни в одной базе данных")
        return None
    
    def ensure_print_table_exists(self):
        """Проверяет существование таблицы io_check_print в transf_data"""
        try:
            conn = self.get_connection('transf_data')
            if conn:
                cursor = conn.cursor()
                cursor.execute("""
                IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'io_check_print')
                BEGIN
                    CREATE TABLE io_check_print (
                        id INT NOT NULL,
                        pay_id VARCHAR(20) NOT NULL,
                        name_cl VARCHAR(255) NOT NULL,
                        f_u CHAR(1) NOT NULL,
                        v_nds TINYINT NOT NULL,
                        bnds NUMERIC(18,2) NOT NULL,
                        snds NUMERIC(18,2) NOT NULL,
                        num_rs VARCHAR(20) NOT NULL,
                        num_doc VARCHAR(12) NOT NULL,
                        date_doc SMALLDATETIME NOT NULL,
                        date_pay SMALLDATETIME NOT NULL,
                        code1c VARCHAR(8) NOT NULL,
                        pack_id INT NOT NULL,
                        rec_id INT NOT NULL,
                        num_doc1c VARCHAR(11) NULL,
                        email VARCHAR(50) NOT NULL,
                        advance BIT NULL,
                        CONSTRAINT PK_io_check_print PRIMARY KEY (id)
                    )
                    PRINT 'Таблица io_check_print создана в transf_data'
                END
                """)
                conn.commit()
                conn.close()
                print("Таблица io_check_print доступна")
                return True
        except Exception as e:
            print(f"Ошибка при проверке таблицы io_check_print: {e}")
            return False
    
    def save_receipt_to_print_table(self, receipt_data: Dict, receipt_number: str = None, fiscal_doc_number: str = None) -> bool:
        """
        Сохраняет запись о чеке в таблицу transf_data.dbo.io_check_print
        receipt_number: номер чека за смену (НЕ ИСПОЛЬЗУЕТСЯ, оставлен для совместимости)
        fiscal_doc_number: СКВОЗНОЙ номер чека (СОХРАНЯЕМ В num_doc1c)
        """
        try:
            conn = self.get_connection('transf_data')
            if not conn:
                print("  Не удалось подключиться к базе transf_data")
                return False
            
            try:
                cursor = conn.cursor()
                original_id = receipt_data.get('id')
                
                # Проверяем существование записи
                check_exists = """
                SELECT COUNT(*) as cnt 
                FROM io_check_print 
                WHERE id = %s
                """
                cursor.execute(check_exists, (original_id,))
                result = cursor.fetchone()
                
                if result and result['cnt'] > 0:
                    print(f" Запись с оригинальным ID {original_id} уже существует в io_check_print")
                    return True
                
                cursor.execute("SET IDENTITY_INSERT io_check_print ON")
                
                insert_query = """
                INSERT INTO io_check_print (
                    id, pay_id, name_cl, f_u, v_nds, bnds, snds, num_rs, num_doc,
                    date_doc, date_pay, code1c, pack_id, rec_id, num_doc1c, email, advance
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """
                
                # ВАЖНО: Сохраняем СКВОЗНОЙ номер чека (fiscal_doc_number)
                # Если fiscal_doc_number передан - используем его
                # Если нет - пытаемся взять из receipt_data (но это не должно случаться)
                number_to_save = fiscal_doc_number or receipt_data.get('num_doc1c')
                
                # Если номер все еще None, логируем ошибку
                if not number_to_save:
                    print(f"ВНИМАНИЕ! Не получен СКВОЗНОЙ номер чека для ID {original_id}") 
                    print(f"     Будет сохранен порядковый номер: {receipt_number}")
                    number_to_save = receipt_number
                
                params = (
                    original_id,
                    receipt_data.get('pay_id'),
                    receipt_data.get('name_cl'),
                    receipt_data.get('f_u'),
                    receipt_data.get('v_nds'),
                    receipt_data.get('bnds'),
                    receipt_data.get('snds'),
                    receipt_data.get('num_rs'),
                    receipt_data.get('num_doc'),
                    receipt_data.get('date_doc'),
                    receipt_data.get('date_pay'),
                    receipt_data.get('code1c'),
                    receipt_data.get('pack_id'),
                    receipt_data.get('rec_id'),
                    str(number_to_save) if number_to_save else None,  # Сохраняем СКВОЗНОЙ номер
                    receipt_data.get('email'),
                    receipt_data.get('advance')
                )
                
                cursor.execute(insert_query, params)
                cursor.execute("SET IDENTITY_INSERT io_check_print OFF")
                conn.commit()
                
                print(f"  Запись с оригинальным ID {original_id} сохранена в io_check_print")
                print(f"  Сохранен СКВОЗНОЙ номер чека: {number_to_save}")
                return True
                        
            except Exception as e:
                print(f"  Ошибка при сохранении в io_check_print: {e}")
                try:
                    cursor.execute("SET IDENTITY_INSERT io_check_print OFF")
                    conn.commit()
                except:
                    pass
                conn.rollback()
                return False
            finally:
                conn.close()
                        
        except Exception as e:
            print(f"  Ошибка при сохранении в io_check_print: {e}")
            return False
    
    def save_receipts_batch_to_print_table(self, receipts_data: List[Dict], receipt_number: str = None, fiscal_doc_number: str = None) -> bool:
        """
        Сохраняет несколько записей о чеках в таблицу transf_data.dbo.io_check_print
        receipt_number - НЕ ИСПОЛЬЗУЕТСЯ (оставлен для совместимости)
        fiscal_doc_number - СКВОЗНОЙ номер чека (СОХРАНЯЕМ В num_doc1c)
        """
        try:
            conn = self.get_connection('transf_data')
            if not conn:
                print("  Не удалось подключиться к базе transf_data")
                return False
            
            try:
                cursor = conn.cursor()
                success_count = 0
                
                # Включаем IDENTITY_INSERT для всей транзакции
                cursor.execute("SET IDENTITY_INSERT io_check_print ON")
                
                for receipt_data in receipts_data:
                    try:
                        original_id = receipt_data.get('id')
                        
                        # Проверяем существование записи
                        check_exists = """
                        SELECT COUNT(*) as cnt 
                        FROM io_check_print 
                        WHERE id = %s
                        """
                        cursor.execute(check_exists, (original_id,))
                        result = cursor.fetchone()
                        
                        if result and result['cnt'] > 0:
                            print(f"   Запись с оригинальным ID {original_id} уже существует")
                            success_count += 1
                            continue
                        
                        # Вставляем запись
                        insert_query = """
                        INSERT INTO io_check_print (
                            id, pay_id, name_cl, f_u, v_nds, bnds, snds, num_rs, num_doc,
                            date_doc, date_pay, code1c, pack_id, rec_id, num_doc1c, email, advance
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                        )
                        """
                        
                        # ВАЖНО: Сохраняем СКВОЗНОЙ номер чека (fiscal_doc_number)
                        number_to_save = fiscal_doc_number or receipt_data.get('num_doc1c')
                        
                        # Если номер все еще None, логируем ошибку
                        if not number_to_save:
                            print(f"ВНИМАНИЕ! Не получен СКВОЗНОЙ номер чека для ID {original_id}") 
                            print(f"      Будет сохранен порядковый номер: {receipt_number}")
                            number_to_save = receipt_number
                        
                        params = (
                            original_id,
                            receipt_data.get('pay_id'),
                            receipt_data.get('name_cl'),
                            receipt_data.get('f_u'),
                            receipt_data.get('v_nds'),
                            receipt_data.get('bnds'),
                            receipt_data.get('snds'),
                            receipt_data.get('num_rs'),
                            receipt_data.get('num_doc'),
                            receipt_data.get('date_doc'),
                            receipt_data.get('date_pay'),
                            receipt_data.get('code1c'),
                            receipt_data.get('pack_id'),
                            receipt_data.get('rec_id'),
                            str(number_to_save) if number_to_save else None,  # Сохраняем СКВОЗНОЙ номер
                            receipt_data.get('email'),
                            receipt_data.get('advance')
                        )
                        
                        cursor.execute(insert_query, params)
                        success_count += 1
                        print(f"   Запись с оригинальным ID {original_id} сохранена (СКВОЗНОЙ номер: {number_to_save})")
                        
                    except Exception as e:
                        print(f"   Ошибка при сохранении ID {receipt_data.get('id')}: {e}")
                        continue
                
                # Выключаем IDENTITY_INSERT
                cursor.execute("SET IDENTITY_INSERT io_check_print OFF")
                conn.commit()
                
                print(f"  Сохранено {success_count} из {len(receipts_data)} записей в io_check_print")
                return success_count > 0
                    
            except Exception as e:
                print(f"  Ошибка при массовом сохранении: {e}")
                # Пытаемся выключить IDENTITY_INSERT в случае ошибки
                try:
                    cursor.execute("SET IDENTITY_INSERT io_check_print OFF")
                    conn.commit()
                except:
                    pass
                conn.rollback()
                return False
            finally:
                conn.close()
                    
        except Exception as e:
            print(f"  Ошибка при подключении к БД: {e}")
            return False
    
    def get_receipts_from_db(self, limit: int = None, receipt_id: int = None, 
                     start_date: datetime = None, end_date: datetime = None,
                     group_by_rec_id: bool = False,
                     only_empty_num_doc1c: bool = True,
                     sort_by_amount_desc: bool = True) -> Union[List[Dict], List[List[Dict]]]:
        """
        Получаем чеки из таблицы io_check_export с возможностью фильтрации по дате
        """
        if not self.database_name:
            if not self.find_correct_database():
                print("Не найдена подходящая база данных")
                return []
        
        if group_by_rec_id:
            return self.get_grouped_receipts(limit=limit, start_date=start_date, 
                                            end_date=end_date, only_empty_num_doc1c=only_empty_num_doc1c,
                                            sort_by_amount_desc=sort_by_amount_desc)
        
        conn = self.get_connection()
        if not conn:
            return []
        
        try:
            cursor = conn.cursor()
            
            query = """
            SELECT 
                id,
                pay_id,
                name_cl,
                f_u,
                v_nds,
                bnds,
                snds,
                num_rs,
                num_doc,
                date_doc,
                date_pay,
                code1c,
                pack_id,
                rec_id,
                num_doc1c,
                email,
                advance
            FROM io_check_export
            WHERE 1=1
            """
            
            params = []
            
            if receipt_id is not None:
                query += " AND id = %s"
                params.append(receipt_id)
            
            if start_date is not None and end_date is not None:
                query += " AND date_doc >= %s AND date_doc < %s"
                params.append(start_date)
                params.append(end_date)
            
            if only_empty_num_doc1c:
                query += " AND (num_doc1c IS NULL OR num_doc1c = '' OR num_doc1c = '0')"
                print(f"Фильтр: только записи с пустым num_doc1c")
            
            if receipt_id is not None:
                query += " ORDER BY id"
            else:
                if sort_by_amount_desc:
                    query += " ORDER BY bnds DESC, date_doc, id"
                    print(f"Сортировка: по убыванию суммы (сначала дорогие чеки)")
                else:
                    query += " ORDER BY date_doc, id"
            
            if limit is not None and receipt_id is None:
                query += " OFFSET 0 ROWS FETCH NEXT %s ROWS ONLY"
                params.append(limit)
            
            print(f"Выполняем запрос...")
            cursor.execute(query, tuple(params) if params else None)
            
            receipts = []
            for row in cursor.fetchall():
                receipt = {}
                for key, value in row.items():
                    if isinstance(value, Decimal):
                        receipt[key] = float(value)
                    elif isinstance(value, datetime):
                        receipt[key] = value.strftime("%Y-%m-%d %H:%M:%S")
                    elif isinstance(value, str):
                        # Применяем fix_encoding ко всем строковым полям
                        receipt[key] = self.fix_encoding(value)
                    else:
                        receipt[key] = value
                receipts.append(receipt)
            
            print(f"Получено записей: {len(receipts)}")
            if receipts and sort_by_amount_desc:
                amounts = [float(r.get('bnds', 0)) for r in receipts]
                if amounts:
                    print(f"Самый дорогой чек: {max(amounts):.2f} руб.")
                    print(f"Самый дешевый чек: {min(amounts):.2f} руб.")
            
            return receipts
            
        except pymssql.Error as e:
            print(f"Ошибка выполнения запроса: {e}")
            return []
        finally:
            if conn:
                conn.close()

    def get_service_name_by_code(self, code1c: str) -> Optional[str]:
        """Получаем название услуги из таблицы to_ao по коду code1c"""
        if not self.database_name:
            return None
        
        conn = self.get_connection()
        if not conn:
            return None
        
        try:
            cursor = conn.cursor()
            
            query = """
            SELECT name_check
            FROM to_ao 
            WHERE F1 = %s
            """
            
            cursor.execute(query, (code1c,))
            result = cursor.fetchone()
            
            if result and result.get('name_check'):  
                service_name = self.fix_encoding(result['name_check'])
                if service_name:  # Проверяем, что строка не пустая
                    print(f"Найдено название услуги для кода {code1c}: {service_name}")
                    return service_name
                
            print(f"Название услуги для кода {code1c} не найдено в таблице to_ao")
            return None
                
        except pymssql.Error as e:
            print(f"Ошибка поиска услуги по коду {code1c}: {e}")
            return None
        finally:
            if conn:
                conn.close()

    def get_all_service_names(self) -> Dict[str, str]:
        """Получаем все названия услуг из таблицы to_ao"""
        if not self.database_name:
            return {}
        
        conn = self.get_connection()
        if not conn:
            return {}
        
        try:
            cursor = conn.cursor()
            
            query = """
            SELECT F1 as code, name_check as service_name
            FROM to_ao 
            WHERE name_check IS NOT NULL AND name_check != ''
            """
            
            cursor.execute(query)
            results = cursor.fetchall()
            
            service_dict: Dict[str, str] = {}
            for row in results:
                code = str(row['code']).strip()
                service_name = self.fix_encoding(str(row['service_name']).strip())
                if code and service_name and isinstance(service_name, str):
                    service_dict[code] = service_name
            
            print(f"Загружено названий услуг: {len(service_dict)}")
            
            # Для отладки выводим несколько примеров
            sample_items = list(service_dict.items())[:3]
            for code, name in sample_items:
                print(f"  Пример: код {code} -> {name}")
                
            return service_dict
                
        except pymssql.Error as e:
            print(f"Ошибка получения списка услуг: {e}")
            return {}
        finally:
            if conn:
                conn.close()

    # ========== НОВЫЕ МЕТОДЫ ДЛЯ РАБОТЫ С ТИПАМИ ОПЛАТ ==========
    
    def get_payment_type_by_code(self, code1c: str) -> Optional[str]:
        """
        Получает название типа оплаты из таблицы to_ao по коду code1c
        """
        if not code1c or not self.database_name:
            return None
        
        conn = self.get_connection()
        if not conn:
            return None
        
        try:
            cursor = conn.cursor()
            
            query = """
            SELECT name_check 
            FROM to_ao 
            WHERE F1 = %s
            """
            
            cursor.execute(query, (code1c,))
            result = cursor.fetchone()
            
            if result and result.get('name_check'):
                payment_name = self.fix_encoding(result['name_check'].strip())
                if payment_name and isinstance(payment_name, str):
                    return payment_name
            return None
                    
        except pymssql.Error as e:
            print(f"Ошибка поиска типа оплаты по коду {code1c}: {e}")
            return None
        finally:
            if conn:
                conn.close()

    def get_all_payment_types(self) -> Dict[str, str]:
        """
        Получает все типы оплат из таблицы to_ao
        """
        if not self.database_name:
            return {}
        
        conn = self.get_connection()
        if not conn:
            return {}
        
        try:
            cursor = conn.cursor()
            
            query = """
            SELECT F1 as code, name_check as payment_name 
            FROM to_ao 
            WHERE name_check IS NOT NULL AND name_check != ''
            """
            
            cursor.execute(query)
            results = cursor.fetchall()
            
            payment_dict: Dict[str, str] = {}
            for row in results:
                code = str(row['code']).strip()
                payment_name = self.fix_encoding(str(row['payment_name']).strip())
                if code and payment_name and isinstance(payment_name, str):
                    payment_dict[code] = payment_name
            
            print(f"Загружено типов оплат: {len(payment_dict)}")
            
            # Для отладки выводим несколько примеров
            sample_items = list(payment_dict.items())[:3]
            for code, name in sample_items:
                print(f"  Пример: код {code} -> {name}")
                
            return payment_dict
                
        except pymssql.Error as e:
            print(f"Ошибка получения списка типов оплат: {e}")
            return {}
        finally:
            if conn:
                conn.close()

    def get_grouped_receipts(self, limit: int = None, start_date: datetime = None, 
                         end_date: datetime = None, only_empty_num_doc1c: bool = True,
                         sort_by_amount_desc: bool = True) -> List[List[Dict]]:
        """
        Получает чеки из БД и группирует их по полю rec_id.
        only_empty_num_doc1c: если True - возвращает только записи с пустым num_doc1c
        sort_by_amount_desc: если True - сортирует группы по максимальной сумме в группе
        Возвращает список групп, где каждая группа - список записей с одинаковым rec_id.
        """
        if not self.database_name:
            if not self.find_correct_database():
                print("Не найдена подходящая база данных")
                return []
        
        # Сначала получаем все записи с фильтром по пустому num_doc1c
        all_receipts = self.get_receipts_from_db(
            limit=None, 
            start_date=start_date, 
            end_date=end_date, 
            group_by_rec_id=False,
            only_empty_num_doc1c=only_empty_num_doc1c,
            sort_by_amount_desc=False  # Не сортируем здесь, так как будем группировать
        )
        
        if not all_receipts:
            print(f"\nНет записей для обработки за указанный период")
            return []
        
        print(f"\nГруппировка записей по rec_id...")
        print(f"Всего записей для группировки: {len(all_receipts)}")
        
        # Группируем записи по rec_id
        groups_dict = {}
        standalone_records = []
        
        for receipt in all_receipts:
            rec_id = receipt.get('rec_id')
            
            # Если rec_id пустой или None, добавляем в отдельные записи
            if not rec_id or rec_id == '' or rec_id == 'None' or rec_id == 'NULL':
                standalone_records.append([receipt])  # Каждая запись как отдельная группа
            else:
                # Приводим rec_id к строке для использования в качестве ключа
                rec_id_str = str(rec_id).strip()
                if rec_id_str not in groups_dict:
                    groups_dict[rec_id_str] = []
                groups_dict[rec_id_str].append(receipt)
        
        # Формируем итоговый список групп
        grouped_receipts = []
        
        # Добавляем группы из словаря
        for rec_id, group in groups_dict.items():
            if len(group) > 0:
                # Сортируем записи внутри группы по убыванию суммы
                group.sort(key=lambda x: float(x.get('bnds', 0)), reverse=True)
                grouped_receipts.append(group)
                group_sum = sum(float(r.get('bnds', 0)) for r in group)
                print(f"  Группа rec_id={rec_id}: {len(group)} записей, сумма: {group_sum:.2f} руб.")
        
        # Добавляем отдельные записи
        for record in standalone_records:
            grouped_receipts.append(record)
        
        print(f"Всего сформировано групп: {len(grouped_receipts)}")
        print(f"  - Групп с одинаковым rec_id: {len(groups_dict)}")
        print(f"  - Отдельных записей: {len(standalone_records)}")
        
        # Сортируем группы по максимальной сумме в группе (по убыванию)
        if sort_by_amount_desc and grouped_receipts:
            grouped_receipts.sort(key=lambda group: max(float(r.get('bnds', 0)) for r in group), reverse=True)
            print(f"Группы отсортированы по убыванию максимальной суммы в группе")
        
        # Применяем лимит к группам, если нужно
        if limit and limit > 0:
            grouped_receipts = grouped_receipts[:limit]
            print(f"Применен лимит: первые {limit} групп (самые дорогие)")
        
        return grouped_receipts


# ==============================================
# ПРЕОБРАЗОВАТЕЛИ ДАННЫХ
# ==============================================

class ReceiptConverter:
    """Класс для преобразования данных из БД в формат API Инитпро-Касса"""
    
    def __init__(self, db_manager: DatabaseManager = None):
        self.db_manager = db_manager
        self.service_names_cache = {}
        self.payment_types_cache = {}  # Кэш для типов оплат
        
        if db_manager:
            self.load_service_names()
            self.load_payment_types()  # Загружаем типы оплат

    def load_service_names(self):
        """Загружаем названия услуг из БД при инициализации"""
        if self.db_manager:
            print("Загрузка названий услуг из таблицы to_ao...")
            self.service_names_cache = self.db_manager.get_all_service_names()
            if self.service_names_cache:
                print(f"Загружено {len(self.service_names_cache)} названий услуг")
            else:
                print("Не удалось загрузить названия услуг")

    def load_payment_types(self):
        """Загружаем типы оплат из БД при инициализации"""
        if self.db_manager:
            print("Загрузка типов оплат из таблицы to_ao...")
            self.payment_types_cache = self.db_manager.get_all_payment_types()
            if self.payment_types_cache:
                print(f"Загружено {len(self.payment_types_cache)} типов оплат")
                # Выводим несколько примеров для проверки
                sample_items = list(self.payment_types_cache.items())[:5]
                for code, name in sample_items:
                    print(f"  - Код {code}: {name}")
            else:
                print("Не удалось загрузить типы оплат")
    
    def get_service_name(self, code1c: str) -> str:
        """Получаем название услуги по коду code1c"""
        if not code1c:
            return None
        
        code_str = str(code1c).strip()
        
        # Проверяем кэш
        if code_str in self.service_names_cache:
            return self.service_names_cache[code_str]
        
        # Если не в кэше, пытаемся получить из БД
        if self.db_manager:
            service_name = self.db_manager.get_service_name_by_code(code_str)
            if service_name:
                self.service_names_cache[code_str] = service_name
                return service_name
        
        return None

    def get_payment_type_name(self, code1c: str) -> str:
        """
        Получает название типа оплаты по коду code1c
        """
        if not code1c:
            return None
        
        code_str = str(code1c).strip()
        
        # Проверяем кэш
        if code_str in self.payment_types_cache:
            return self.payment_types_cache[code_str]
        
        # Если не в кэше, пытаемся получить из БД
        if self.db_manager:
            payment_name = self.db_manager.get_payment_type_by_code(code_str)
            if payment_name:
                self.payment_types_cache[code_str] = payment_name
                return payment_name
        
        return None
    
    @staticmethod
    def get_payment_method_name(payment_method: str) -> str:
        """Получаем человекочитаемое название типа оплаты"""
        payment_names = {
            "advance": "АВАНС",
            "full_payment": "ПОЛНЫЙ РАСЧЕТ", 
            "partial_payment": "ЧАСТИЧНЫЙ РАСЧЕТ И КРЕДИТ",
            "full_prepayment": "ПОЛНАЯ ПРЕДОПЛАТА",
            "prepayment": "ЧАСТИЧНАЯ ПРЕДОПЛАТА",
            "credit": "КРЕДИТ",
            "credit_payment": "ОПЛАТА КРЕДИТА"
        }
        return payment_names.get(payment_method, "НЕИЗВЕСТНЫЙ ТИП")
    
    @staticmethod
    def should_skip_receipt(receipt_data: Dict) -> Tuple[bool, str]:
        """Проверяет, нужно ли пропустить чек"""
        advance_value = receipt_data.get('advance')
        
        if advance_value is None:
            return True, "Значение advance отсутствует"
            
        if not isinstance(advance_value, (int, float)):
            return True, f"Некорректный тип значения advance: {type(advance_value)}"
            
        return False, ""
    
    def convert_db_to_api_v4(self, receipt_data: Dict, operation: str = "sell") -> Dict:
        # 1. Определение НДС - ВСЕГДА 22%, независимо от значения в БД
        original_vat_percent = receipt_data.get("v_nds", 22)
        vat_percent = 22
        total_sum = float(receipt_data.get("snds", 0))
        vat_sum = round(total_sum * (22 / 122), 2)
        vat_type = "vat22"
        
        # 2. Определение системы налогообложения
        f_u_value = str(receipt_data.get("f_u", "")).strip().lower()
        sno_type = "osn"
        
        if f_u_value == "ф" or f_u_value == "f" or f_u_value == "":
            sno_type = "osn"
        elif "упрощен" in f_u_value or "усн" in f_u_value:
            if "доход" in f_u_value and "расход" in f_u_value:
                sno_type = "usn_income_outcome"
            else:
                sno_type = "usn_income"
        elif "патент" in f_u_value:
            sno_type = "patent"
        elif "единый сельскохозяйственный" in f_u_value:
            sno_type = "esn"
        
        # 3. Внешний идентификатор
        pay_id = str(receipt_data.get('pay_id', '')).strip()
        if not pay_id:
            pay_id = str(receipt_data.get('id', ''))
        
        timestamp_suffix = datetime.now().strftime('%Y%m%d%H%M%S')
        external_id = f"{pay_id}_{timestamp_suffix}"[:128]
        
        # 4. Обработка даты
        timestamp = receipt_data.get('date_doc', datetime.now())
        
        if isinstance(timestamp, str):
            try:
                timestamp = timestamp.split('.')[0]
                for fmt in ["%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d"]:
                    try:
                        dt = datetime.strptime(timestamp, fmt)
                        if fmt == "%Y-%m-%d":
                            dt = dt.replace(hour=12, minute=0, second=0)
                        timestamp = dt.strftime("%d.%m.%Y %H:%M:%S")
                        break
                    except ValueError:
                        continue
                else:
                    timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            except:
                timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        elif isinstance(timestamp, datetime):
            timestamp = timestamp.strftime("%d.%m.%Y %H:%M:%S")
        else:
            timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        
        # 5. Определение типа оплаты и предмета расчета
        advance_value = receipt_data.get('advance')
        
        # ПОЛУЧАЕМ ТИП ОПЛАТЫ ИЗ code1c
        code1c = receipt_data.get("code1c", "")
        payment_type_name = self.get_payment_type_name(code1c)
        
        # Определяем payment_method и payment_object на основе advance и code1c
        if advance_value == 1:
            payment_method = "advance"
            payment_object = "payment"
        elif advance_value == 0:
            payment_method = "full_payment"
            payment_object = "commodity"
        elif advance_value == 2:
            payment_method = "partial_payment"
            payment_object = "commodity"
        elif advance_value == 3:
            payment_method = "credit_payment"
            payment_object = "commodity"
        else:
            payment_method = "full_payment"
            payment_object = "commodity"
        
        # 6. Данные клиента
        client_email = receipt_data.get("email", "").strip()
        if not client_email:
            client_email = "none"
        
        client_name = ""
        
        # 7. Определение названия товара/услуги
        item_name = None
        
        # Сначала пробуем получить название услуги
        if code1c:
            service_name = self.get_service_name(code1c)
            if service_name:
                item_name = service_name
                print(f"Найдено название услуги из to_ao: {item_name}")
        
        # Если название не найдено, используем тип оплаты
        if not item_name and payment_type_name:
            item_name = payment_type_name
            print(f"Найден тип оплаты из to_ao: {item_name}")
        
        # Если все еще нет названия, используем fallback
        if not item_name:
            if advance_value == 1:
                item_name = "Авансовый платеж"
                print("ℹ Используется стандартное название для аванса")
            else:
                num_doc = receipt_data.get("num_doc", "")
                if num_doc:
                    item_name = f"Товар/услуга по документу {num_doc}"
                else:
                    item_name = "Товар/услуга"
                print("ℹ Используется fallback название")
        
        # 8. Финансовые данные
        price_per_unit = total_sum
        
        # 9. Формирование чека
        api_data = {
            "timestamp": timestamp,
            "external_id": external_id,
            "service": {
                "callback_url": ""
            },
            "receipt": {
                "client": {
                    "email": client_email,
                    "name": client_name[:256],
                },
                "company": {
                    "email": COMPANY_CONFIG["email"],
                    "sno": sno_type,
                    "inn": COMPANY_CONFIG["inn"],
                    "payment_address": COMPANY_CONFIG["payment_address"]
                },
                "items": [
                    {
                        "name": item_name[:128],
                        "price": price_per_unit,
                        "quantity": 1.0,
                        "sum": total_sum,
                        "measurement_unit": "шт.",
                        "payment_method": payment_method,
                        "payment_object": payment_object,
                        "vat": {
                            "type": vat_type,
                            "sum": vat_sum
                        }
                    }
                ],
                "payments": [
                    {
                        "type": 1,
                        "sum": total_sum
                    }
                ],
                "total": total_sum
            }
        }
        
        # 10. Выводим информацию о типе оплаты
        print(f"\nИНФОРМАЦИЯ О ЧЕКЕ:")
        print(f"   ID записи: {receipt_data.get('id')}")
        print(f"   Код code1c: {code1c}")
        if payment_type_name:
            print(f"   Тип оплаты из БД: {payment_type_name}")
        else:
            print(f"   Тип оплаты не найден в БД")
        print(f"   Используемый метод оплаты: {payment_method}")
        print(f"   Сумма: {total_sum:.2f} руб.")
        
        # 11. Выводим информацию о НДС
        print(f"\nРАСЧЕТ НДС (ФИКСИРОВАННАЯ СТАВКА 22%):")
        print(f"   Общая сумма: {total_sum:.2f} руб.")
        print(f"   Ставка НДС: 22% (в БД было: {original_vat_percent}%)")
        print(f"   Сумма НДС: {vat_sum:.2f} руб.")
        print(f"   Сумма без НДС: {total_sum - vat_sum:.2f} руб.")
        
        # 12. Дополнительные поля
        num_doc = receipt_data.get("num_doc", "")
        if num_doc:
            api_data["receipt"]["additional_user_props"] = {
                "name": "Номер документа",
                "value": str(num_doc)[:256]
            }
        
        api_data["_calculated_vat"] = {
            "percent": 22,
            "original_percent": original_vat_percent,
            "amount": vat_sum,
            "total_without_vat": total_sum - vat_sum
        }
        
        api_data["_db_record_ids"] = [receipt_data.get('id')]
        
        return api_data
    
    def convert_group_to_api_v4(self, receipt_group: List[Dict], operation: str = "sell") -> Dict:
        if not receipt_group or len(receipt_group) == 0:
            return None
        
        # Берем первую запись для общих данных
        first_receipt = receipt_group[0]
        
        # 1. Определение НДС - ВСЕГДА 22%, независимо от значения в БД
        original_vat_percents = [r.get("v_nds", 22) for r in receipt_group]
        vat_percent = 22
        total_sum = sum(float(r.get("snds", 0)) for r in receipt_group)
        vat_sum = round(total_sum * (22 / 122), 2)
        vat_type = "vat22"
        
        # 2. Определение системы налогообложения
        f_u_value = str(first_receipt.get("f_u", "")).strip().lower()
        sno_type = "osn"
        
        if f_u_value == "ф" or f_u_value == "f" or f_u_value == "":
            sno_type = "osn"
        elif "упрощен" in f_u_value or "усн" in f_u_value:
            if "доход" in f_u_value and "расход" in f_u_value:
                sno_type = "usn_income_outcome"
            else:
                sno_type = "usn_income"
        elif "патент" in f_u_value:
            sno_type = "patent"
        elif "единый сельскохозяйственный" in f_u_value:
            sno_type = "esn"
        
        # 3. Внешний идентификатор
        rec_id = first_receipt.get('rec_id', '')
        if rec_id:
            external_id_base = f"rec_{str(rec_id).strip()}"
        else:
            pay_id = str(first_receipt.get('pay_id', '')).strip()
            external_id_base = pay_id if pay_id else str(first_receipt.get('id', ''))
        
        timestamp_suffix = datetime.now().strftime('%Y%m%d%H%M%S')
        external_id = f"{external_id_base}_{timestamp_suffix}"[:128]
        
        # 4. Обработка даты
        timestamp = first_receipt.get('date_doc', datetime.now())
        
        if isinstance(timestamp, str):
            try:
                timestamp = timestamp.split('.')[0]
                for fmt in ["%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d"]:
                    try:
                        dt = datetime.strptime(timestamp, fmt)
                        if fmt == "%Y-%m-%d":
                            dt = dt.replace(hour=12, minute=0, second=0)
                        timestamp = dt.strftime("%d.%m.%Y %H:%M:%S")
                        break
                    except ValueError:
                        continue
                else:
                    timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            except:
                timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        elif isinstance(timestamp, datetime):
            timestamp = timestamp.strftime("%d.%m.%Y %H:%M:%S")
        else:
            timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        
        # 5. Определение типа оплаты и предмета расчета
        advance_value = first_receipt.get('advance')
        
        # Получаем тип оплаты из code1c первой записи
        code1c = first_receipt.get("code1c", "")
        payment_type_name = self.get_payment_type_name(code1c)
        
        if advance_value == 1:
            payment_method = "advance"
            payment_object = "payment"
        elif advance_value == 0:
            payment_method = "full_payment"
            payment_object = "commodity"
        elif advance_value == 2:
            payment_method = "partial_payment"
            payment_object = "commodity"
        elif advance_value == 3:
            payment_method = "credit_payment"
            payment_object = "commodity"
        else:
            payment_method = "full_payment"
            payment_object = "commodity"
        
        # 6. Данные клиента
        client_email = first_receipt.get("email", "").strip()
        if not client_email:
            client_email = "none"
        
        client_name = ""
        
        # 7. Создание списка товаров/услуг
        items = []
        
        for i, receipt_item in enumerate(receipt_group):
            code1c_item = receipt_item.get("code1c", "")
            item_name = None
            
            if code1c_item:
                service_name = self.get_service_name(code1c_item)
                if service_name:
                    item_name = service_name
            
            if not item_name and payment_type_name:
                item_name = payment_type_name
            
            if not item_name:
                if advance_value == 1:
                    item_name = "Авансовый платеж"
                else:
                    num_doc = receipt_item.get("num_doc", "")
                    if num_doc:
                        item_name = f"Товар/услуга по документу {num_doc}"
                    else:
                        item_name = f"Товар/услуга {i+1}"
            
            item_sum = float(receipt_item.get("snds", 0))
            item_vat_sum = round(item_sum * (22 / 122), 2)
            
            items.append({
                "name": item_name[:128],
                "price": item_sum,
                "quantity": 1.0,
                "sum": item_sum,
                "measurement_unit": "шт.",
                "payment_method": payment_method,
                "payment_object": payment_object,
                "vat": {
                    "type": vat_type,
                    "sum": item_vat_sum
                }
            })
        
        # 8. Формирование чека
        api_data = {
            "timestamp": timestamp,
            "external_id": external_id,
            "service": {
                "callback_url": ""
            },
            "receipt": {
                "client": {
                    "email": client_email,
                    "name": client_name[:256],
                },
                "company": {
                    "email": COMPANY_CONFIG["email"],
                    "sno": sno_type,
                    "inn": COMPANY_CONFIG["inn"],
                    "payment_address": COMPANY_CONFIG["payment_address"]
                },
                "items": items,
                "payments": [
                    {
                        "type": 1,
                        "sum": total_sum
                    }
                ],
                "total": total_sum
            }
        }
        
        # 9. Добавляем информацию о группе
        api_data["_group_info"] = {
            "rec_id": rec_id if rec_id else "standalone",
            "record_count": len(receipt_group),
            "record_ids": [r.get('id') for r in receipt_group],
            "record_sums": [float(r.get('snds', 0)) for r in receipt_group]
        }
        
        api_data["_db_record_ids"] = [r.get('id') for r in receipt_group]
        api_data["_calculated_vat"] = {
            "percent": 22,
            "original_percents": original_vat_percents,
            "amount": vat_sum,
            "total_without_vat": total_sum - vat_sum
        }
        
        print(f"\n📦 ГРУППА ЧЕКОВ (rec_id={rec_id if rec_id else 'нет'}):")
        print(f"   Количество записей: {len(receipt_group)}")
        print(f"   Общая сумма: {total_sum:.2f} руб.")
        if payment_type_name:
            print(f"   Тип оплаты из БД: {payment_type_name}")
        print(f"   ID записей: {[r.get('id') for r in receipt_group]}")
        
        return api_data
    
    @staticmethod
    def create_test_receipt_v4(payment_type: str = "full_payment") -> Dict:
        """Создает тестовый чек для проверки API v4 с фиксированной ставкой 22%"""
        current_time = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        
        amount = 0.01
        vat_sum = round(amount * (22 / 122), 2)
        
        return {
            "timestamp": current_time,
            "external_id": f"test_{int(time.time())}",
            "service": {
                "callback_url": ""
            },
            "receipt": {
                "client": {
                    "email": "test@example.com",
                    "name": "Тестовый Клиент"
                },
                "company": {
                    "email": COMPANY_CONFIG["email"],
                    "sno": "osn",
                    "inn": COMPANY_CONFIG["inn"],
                    "payment_address": COMPANY_CONFIG["payment_address"]
                },
                "items": [
                    {
                        "name": f"Тестовый товар ({payment_type})",
                        "price": amount,
                        "quantity": 1.0,
                        "sum": amount,    
                        "measurement_unit": "шт.",
                        "payment_method": payment_type,
                        "payment_object": "commodity",
                        "vat": {
                            "type": "vat22",
                            "sum": vat_sum
                        }
                    }
                ],
                "payments": [
                    {
                        "type": 1,
                        "sum": amount  
                    }
                ],
                "total": amount  
            }
        }




def setup_directories():
    """Создаем необходимые директории (уже созданы при запуске)"""
    # Папки уже созданы в начале программы
    print(f"Рабочая директория: {BASE_DIR}")
    print(f"Логи будут сохраняться в: {LOG_DIR}")
    print(f"Результаты будут сохраняться в: {RESULTS_DIR}")
    return True

def log_message(message: str):
    """Запись сообщений в лог-файл"""
    log_dir = os.path.dirname(LOG_FILE)
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] {message}\n"
    
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_entry)
    
    print(message)

def save_results(results: List[Dict]):
    """Сохранение результатов обработки"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # RESULTS_DIR уже определен глобально
    if not os.path.exists(RESULTS_DIR):
        os.makedirs(RESULTS_DIR)
    
    filename = os.path.join(RESULTS_DIR, f"results_{timestamp}.json")
    
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    
    print(f"\nРезультаты сохранены в: {filename}")
    
    successful = sum(1 for r in results if r.get("success") and not r.get("skipped"))
    failed = sum(1 for r in results if not r.get("success") and not r.get("skipped"))
    skipped = sum(1 for r in results if r.get("skipped"))
    
    print(f"\nСТАТИСТИКА:")
    print(f"    Всего записей: {len(results)}")
    print(f"    Успешно отправлено: {successful}")
    print(f"    С ошибками отправки: {failed}")
    print(f"    Пропущено: {skipped}")



def test_authentication_only():
    """Тестирование только аутентификации"""
    print("\n" + "="*60)
    print("ТЕСТИРОВАНИЕ АУТЕНТИФИКАЦИИ")
    print("="*60)
    
    # Сначала попробуем производственную среду
    global INITPRO_API_BASE_URL
    environments = [
        ("ПРОД", INITPRO_API_BASE_URL_PRODUCTION),
        ("ТЕСТ", INITPRO_API_BASE_URL_TEST)
    ]
    
    for env_name, env_url in environments:
        print(f"\n\n{'-'*60}")
        print(f"Тестирование в среде: {env_name}")
        print(f"URL: {env_url}")
        print('-'*60)
        
        INITPRO_API_BASE_URL = env_url
        
        api = InitproKassaAPI(
            login=LOGIN,
            password=PASSWORD,
            group_code=GROUP_CODE,
            api_version="v4"
        )
        api.setup_proxy()
        
        print(f"\n1. Попытка получения токена методом GET...")
        token_get = api.get_auth_token(method="GET")
        
        if not token_get:
            print(f"\n2. Попытка получения токена методом POST...")
            token_post = api.get_auth_token(method="POST")
        
        if token_get or token_post:
            print(f"\n✓ УСПЕШНО! Аутентификация прошла в среде {env_name}")
            return True
        else:
            print(f"\n✗ НЕ УДАЛОСЬ: Аутентификация не прошла в среде {env_name}")
    
    print("\n" + "="*60)
    
    return False



def process_receipts_by_date_range(target_date: str = None):
    """
    Загрузка чеков из БД за определенный период дат (без группировки)
    target_date: строка с датой в формате ГГГГММДД (опционально)
    """
    global processing_active, processing_complete
    
    print("\n" + "="*60)
    print("ЗАГРУЗКА ЧЕКОВ ЗА ОПРЕДЕЛЕННЫЙ ПЕРИОД ДАТ")
    print("="*60)
    
    processing_active = True
    processing_complete = False
    
    try:
        if not test_authentication_only():
            print("\nНевозможно продолжить: аутентификация не прошла")
            return
        
        os.environ['HTTP_PROXY'] = PROXY_URL
        os.environ['HTTPS_PROXY'] = PROXY_URL
        
        db_manager = DatabaseManager()
        db_manager.setup_proxy()
        
        print("\n1. Поиск базы данных...")
        db_name = db_manager.find_correct_database()
        if not db_name:
            print("Не найдена подходящая база данных")
            return
        
        print(f"Найдена БД: {db_name}")
        
        # Проверяем существование таблицы для печати
        db_manager.ensure_print_table_exists()
        
        # Получаем доступный диапазон дат
        print("\n2. Получение доступного диапазона дат...")
        conn = db_manager.get_connection()
        if not conn:
            return
        
        try:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT MIN(date_doc) as min_date, MAX(date_doc) as max_date
            FROM io_check_export
            WHERE date_doc IS NOT NULL
            """)
            
            date_range = cursor.fetchone()
            if not date_range['min_date'] or not date_range['max_date']:
                print("Не удалось получить диапазон дат")
                return
            
            min_date_str = date_range['min_date'].strftime("%Y-%m-%d") if isinstance(date_range['min_date'], datetime) else str(date_range['min_date'])
            max_date_str = date_range['max_date'].strftime("%Y-%m-%d") if isinstance(date_range['max_date'], datetime) else str(date_range['max_date'])
            
            print(f"Доступный диапазон: с {min_date_str} по {max_date_str}")
            
        except Exception as e:
            print(f"Ошибка: {e}")
            return
        finally:
            conn.close()
        
        # Если дата передана как аргумент, используем её
        if target_date:
            print(f"\n3. Используется дата из аргумента командной строки: {target_date}")
            try:
                start_date, end_date_end = parse_date(target_date)
            except SystemExit:
                return
        else:
            # Ввод периода
            print("\n3. Введите период дат:")
            
            while True:
                start_date_input = input("Начальная дата (ГГГГ-ММ-ДД): ").strip()
                try:
                    start_date = datetime.strptime(start_date_input, "%Y-%m-%d")
                    break
                except ValueError:
                    print("Неверный формат")
            
            while True:
                end_date_input = input("Конечная дата (ГГГГ-ММ-ДД): ").strip()
                try:
                    end_date = datetime.strptime(end_date_input, "%Y-%m-%d")
                    end_date_end = end_date + timedelta(days=1)
                    break
                except ValueError:
                    print("Неверный формат")
        
        # Подсчет записей с пустым num_doc1c
        print("\n4. Подсчет записей с пустым num_doc1c за период...")
        conn = db_manager.get_connection()
        if not conn:
            return
        
        try:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT COUNT(*) as period_count 
            FROM io_check_export 
            WHERE date_doc >= %s AND date_doc < %s
            AND (num_doc1c IS NULL OR num_doc1c = '' OR num_doc1c = '0')
            """, (start_date, end_date_end))

            period_count = cursor.fetchone()['period_count']
            
            if period_count == 0:
                print(f"Нет записей с пустым num_doc1c за указанный период")
                return
            
            print(f"Найдено записей для обработки: {period_count}")
            
        except Exception as e:
            print(f"Ошибка: {e}")
            return
        finally:
            conn.close()
        
        # ФИКСИРОВАННАЯ ЗАДЕРЖКА 20 СЕКУНД (вместо выбора)
        timeout_seconds = 20
        print(f"\n5. Используется фиксированное время ожидания: {timeout_seconds} секунд")
        
        # Подтверждение
        print(f"\n6. Подтверждение:")
        print(f"Период: {start_date.strftime('%d.%m.%Y')} (весь день)")
        print(f"Записей с пустым num_doc1c для обработки: {period_count}")
        print(f"Время ожидания фискализации: {timeout_seconds} секунд")
        
        if not target_date:
            confirm = input(f"\nНачать обработку {period_count} записей? (y/n): ").strip().lower()
            if confirm != 'y':
                print("Операция отменена")
                return
        else:
            print(f"\nАвтоматический запуск обработки {period_count} записей...")
        
        # Получаем записи (только с пустым num_doc1c)
        print(f"\n7. Получение записей с пустым num_doc1c...")
        receipts = db_manager.get_receipts_from_db(
            start_date=start_date, 
            end_date=end_date_end, 
            group_by_rec_id=False,
            only_empty_num_doc1c=True  # Явно указываем фильтр
        )
        
        if not receipts:
            print("Не удалось получить записи")
            return
        
        print(f"Получено записей для обработки: {len(receipts)}")
        
        # Инициализация API
        api = InitproKassaAPI(
            login=LOGIN,
            password=PASSWORD,
            group_code=GROUP_CODE,
            api_version="v4"
        )
        
        print("\n8. Получение токена API...")
        token = api.get_auth_token(method="GET")
        if not token:
            token = api.get_auth_token(method="POST")
        
        if not token:
            print("Не удалось получить токен")
            return
        
        converter = ReceiptConverter(db_manager)
        
        # Создаем каталог для результатов
        session_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        date_range_str = f"{start_date.strftime('%Y%m%d')}"
        session_dir = os.path.join(RESULTS_DIR, f"date_{date_range_str}_{session_timestamp}")
        os.makedirs(session_dir, exist_ok=True)
        
        receipts_csv_file = os.path.join(session_dir, f"receipts_{date_range_str}.csv")
        with open(receipts_csv_file, "w", encoding="utf-8") as f:
            f.write("ID_БД;Дата;№_чека;ФПД;Сумма;Статус;Сохранено_в_БД\n")
        
        # Статистика
        processed_count = 0
        error_count = 0
        success_with_receipts = 0
        saved_to_db_count = 0
        
        print(f"\n9. НАЧАЛО ОБРАБОТКИ {len(receipts)} ЗАПИСЕЙ...")
        print("=" * 60)
        
        start_time = time.time()
        
        for i, receipt_data in enumerate(receipts, 1):
            # Проверяем, не нужно ли прервать выполнение
            if not should_continue():
                print("\n\nПРОГРАММА ПРЕРВАНА ПОЛЬЗОВАТЕЛЕМ") 
                print(f"Обработано {i-1} из {len(receipts)} записей")
                break
                
            print(f"\n[{i}/{len(receipts)}] Чек ID: {receipt_data.get('id')}")
            print(f"   Прогресс: {(i/len(receipts))*100:.1f}%")
            print("-" * 40)
            
            # Пропускаем если нужно
            skip, reason = converter.should_skip_receipt(receipt_data)
            if skip:
                print(f"   ПРОПУСК: {reason}")
                continue
            
            # Преобразуем и отправляем
            api_receipt = converter.convert_db_to_api_v4(receipt_data)
            success, result = api.register_receipt(
                api_receipt, 
                wait_for_result=True, 
                timeout_seconds=timeout_seconds,
                db_manager=db_manager
            )
            
            processed_count += 1
            
            receipt_number = None
            fiscal_doc_number = None
            saved_to_db = False
            
            if success and 'receipt_info' in result:
                receipt_info = result['receipt_info']
                receipt_number = receipt_info.get('fiscal_receipt_number')  # Порядковый номер
                fiscal_doc_number = receipt_info.get('fiscal_document_number')  # СКВОЗНОЙ номер
                
                if fiscal_doc_number:
                    success_with_receipts += 1
                    saved_to_db = True
                    saved_to_db_count += 1
                    print(f"   ✓ СКВОЗНОЙ № чека: {fiscal_doc_number} (сохранен в БД)")
                    
                    # Сохраняем в io_check_print - передаем СКВОЗНОЙ номер
                    print(f"   Сохранение данных в io_check_print...")
                    db_manager.save_receipt_to_print_table(
                        receipt_data, 
                        receipt_number,  # Оставляем для совместимости
                        fiscal_doc_number  # Передаем СКВОЗНОЙ номер
                    )
            else:
                error_count += 1
                error_msg = result.get('error', {}).get('text', str(result)) if not success else "Неизвестная ошибка"
                print(f"   ✗ Ошибка: {error_msg[:100]}")
            
            # Сохраняем в CSV
            with open(receipts_csv_file, "a", encoding="utf-8") as f:
                f.write(f"{receipt_data.get('id')};")
                f.write(f"{receipt_data.get('date_doc')};")
                f.write(f"{fiscal_doc_number if fiscal_doc_number else 'N/A'};")
                f.write(f"{result.get('receipt_info', {}).get('fiscal_document_attribute', 'N/A') if success else 'N/A'};")
                f.write(f"{receipt_data.get('snds')};")
                f.write(f"{'УСПЕШНО' if success else 'ОШИБКА'};")
                f.write(f"{'ДА' if saved_to_db else 'НЕТ'}\n")
            
            # Пауза между записями
            if i < len(receipts) and should_continue():
                time.sleep(0.5)
        
        # Завершение
        total_time = (time.time() - start_time) / 60
        
        print("\n" + "="*60)
        print("ОБРАБОТКА ЗАВЕРШЕНА!")
        print("="*60)
        print(f"Всего записей: {len(receipts)}")
        print(f"Успешно обработано: {processed_count - error_count}")
        print(f"С номерами чеков: {success_with_receipts}")
        print(f"Сохранено в БД: {saved_to_db_count}")
        print(f"Ошибки: {error_count}")
        print(f"Время: {total_time:.1f} минут")
        print("="*60)
        print(f"\nРезультаты в: {session_dir}")
        
    finally:
        processing_active = False
        processing_complete = True



def process_receipts_by_date_with_limit():
    """Загрузка чеков за период с указанием количества с группировкой по rec_id"""
    global processing_active, processing_complete
    
    print("\n" + "="*60)
    print("ЗАГРУЗКА ЧЕКОВ ЗА ПЕРИОД С УКАЗАНИЕМ КОЛИЧЕСТВА (С ГРУППИРОВКОЙ ПО rec_id)")
    print("="*60)
    print("Особенности:")
    print("1. Записи с одинаковым rec_id объединяются в ОДИН чек")
    print("2. Номер чека сохраняется для КАЖДОЙ записи в группе")
    print("3. Обрабатываются ТОЛЬКО записи с пустым полем num_doc1c")
    print("4. ЧЕКИ ЗАГРУЖАЮТСЯ ПО УБЫВАНИЮ СУММЫ (сначала самые дорогие)")
    print("="*60)
    
    processing_active = True
    processing_complete = False
    
    try:
        if not test_authentication_only():
            print("\nНевозможно продолжить")
            return
        
        os.environ['HTTP_PROXY'] = PROXY_URL
        os.environ['HTTPS_PROXY'] = PROXY_URL
        
        db_manager = DatabaseManager()
        db_manager.setup_proxy()
        
        print("\n1. Поиск базы данных...")
        db_name = db_manager.find_correct_database()
        if not db_name:
            print("Не найдена БД")
            return
        
        print(f"Найдена БД: {db_name}")
        
        # Проверяем существование таблицы для печати
        db_manager.ensure_print_table_exists()
        
        # Получаем диапазон дат
        print("\n2. Получение диапазона дат...")
        conn = db_manager.get_connection()
        if not conn:
            return
        
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT MIN(date_doc) as min_date, MAX(date_doc) as max_date FROM io_check_export WHERE date_doc IS NOT NULL")
            date_range = cursor.fetchone()
            if not date_range['min_date'] or not date_range['max_date']:
                print("Нет дат")
                return
            
            min_date_str = date_range['min_date'].strftime("%Y-%m-%d")
            max_date_str = date_range['max_date'].strftime("%Y-%m-%d")
            print(f"Диапазон: с {min_date_str} по {max_date_str}")
            
        except Exception as e:
            print(f"Ошибка: {e}")
            return
        finally:
            conn.close()
        
        # Ввод периода
        print("\n3. Введите период:")
        
        while True:
            start_date_input = input("Начальная дата: ").strip()
            try:
                start_date = datetime.strptime(start_date_input, "%Y-%m-%d")
                break
            except ValueError:
                print("Неверный формат")
        
        while True:
            end_date_input = input("Конечная дата: ").strip()
            try:
                end_date = datetime.strptime(end_date_input, "%Y-%m-%d")
                end_date_end = end_date + timedelta(days=1)
                break
            except ValueError:
                print("Неверный формат")
        
        # Подсчет записей с пустым num_doc1c
        print("\n4. Подсчет записей с пустым num_doc1c за период...")
        conn = db_manager.get_connection()
        if not conn:
            return
        
        try:
            cursor = conn.cursor()
            
            # Получаем статистику по суммам
            cursor.execute("""
                SELECT 
                    COUNT(*) as cnt,
                    MIN(bnds) as min_sum,
                    MAX(bnds) as max_sum,
                    AVG(bnds) as avg_sum
                FROM io_check_export 
                WHERE date_doc >= %s AND date_doc < %s
                AND (num_doc1c IS NULL OR num_doc1c = '' OR num_doc1c = '0')
            """, (start_date, end_date_end))
            
            stats = cursor.fetchone()
            period_count = stats['cnt'] if stats else 0
            
            if period_count == 0:
                print(f"Нет записей с пустым num_doc1c за указанный период")
                return
            
            print(f"Найдено записей для обработки: {period_count}")
            print(f"Диапазон сумм: от {float(stats['min_sum']):.2f} до {float(stats['max_sum']):.2f} руб.")
            print(f"Средняя сумма: {float(stats['avg_sum']):.2f} руб.")
            print(f"ЧЕКИ БУДУТ ЗАГРУЖЕНЫ ОТ САМЫХ ДОРОГИХ К САМЫМ ДЕШЕВЫМ")
            
        except Exception as e:
            print(f"Ошибка: {e}")
            return
        finally:
            conn.close()
        
        # Ввод количества групп
        print("\n5. Введите количество групп для обработки:")
        print("(Группа - это одна или несколько записей с одинаковым rec_id)")
        
        while True:
            try:
                limit_input = input("Сколько групп обработать? (или 'all'): ").strip().lower()
                if limit_input == 'all':
                    limit = None
                    break
                else:
                    limit = int(limit_input)
                    if limit <= 0:
                        print("Положительное число")
                        continue
                    break
            except ValueError:
                print("Введите число или 'all'")
        
        # ФИКСИРОВАННАЯ ЗАДЕРЖКА 20 СЕКУНД (вместо выбора)
        timeout_seconds = 20
        print(f"\n6. Используется фиксированное время ожидания: {timeout_seconds} секунд")
        
        # Получаем сгруппированные записи для подсчета количества групп
        temp_groups = db_manager.get_receipts_from_db(
            limit=None,  # Не ограничиваем для подсчета
            start_date=start_date, 
            end_date=end_date_end, 
            group_by_rec_id=True,
            only_empty_num_doc1c=True,
            sort_by_amount_desc=True
        )

        groups_count = len(temp_groups) if temp_groups else 0

        # Подтверждение
        print(f"\n7. Подтверждение:")
        print(f"Период: с {start_date.strftime('%d.%m.%Y')} по {end_date.strftime('%d.%m.%Y')}")
        print(f"Записей с пустым num_doc1c: {period_count}")
        print(f"ГРУПП для обработки: {groups_count}")
        print(f"Групп для обработки: {limit if limit else 'все'}")
        print(f"ПОРЯДОК ЗАГРУЗКИ: от самых дорогих к самым дешевым")
        print(f"Время ожидания фискализации: {timeout_seconds} секунд")
        
        confirm = input(f"\nНачать обработку? (y/n): ").strip().lower()
        if confirm != 'y':
            print("Отменено")
            return
        
        # Получаем сгруппированные записи (только с пустым num_doc1c) с сортировкой по убыванию суммы
        print(f"\n8. Получение записей с группировкой по rec_id (сортировка по убыванию суммы)...")
        grouped_receipts = db_manager.get_receipts_from_db(
            limit=limit, 
            start_date=start_date, 
            end_date=end_date_end, 
            group_by_rec_id=True,
            only_empty_num_doc1c=True,  # Важно! Только с пустым num_doc1c
            sort_by_amount_desc=True     # Сортировка по убыванию суммы
        )
        
        if not grouped_receipts:
            print("Не удалось получить записи")
            return
        
        print(f"Получено групп для обработки: {len(grouped_receipts)}")
        
        # Инициализация API
        api = InitproKassaAPI(
            login=LOGIN,
            password=PASSWORD,
            group_code=GROUP_CODE,
            api_version="v4"
        )
        
        print("\n9. Получение токена...")
        token = api.get_auth_token(method="GET")
        if not token:
            token = api.get_auth_token(method="POST")
        
        if not token:
            print("Не удалось получить токен")
            return
        
        converter = ReceiptConverter(db_manager)
        
        # Каталог для результатов
        session_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        date_range_str = f"{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}"
        session_dir = os.path.join(RESULTS_DIR, f"date_{date_range_str}_{session_timestamp}")
        os.makedirs(session_dir, exist_ok=True)
        
        receipts_csv_file = os.path.join(session_dir, f"grouped_receipts_{date_range_str}.csv")
        with open(receipts_csv_file, "w", encoding="utf-8") as f:
            f.write("ID_БД;rec_id;Группа;№_чека;№_ФД;ФПД;Дата_чека;Сумма_чека;Сумма_записи;Тип_оплаты;Клиент;Статус;UUID;Сохранено_в_БД;Сумма_bnds\n")
        
        # Статистика
        processed_groups = 0
        processed_records = 0
        error_groups = 0
        success_with_receipts = 0
        total_sum_success = 0.0
        saved_to_db_count = 0
        
        print(f"\n10. НАЧАЛО ОБРАБОТКИ {len(grouped_receipts)} ГРУПП (в порядке убывания суммы)...")
        print("=" * 60)
        
        start_time = time.time()
        
        for group_idx, group in enumerate(grouped_receipts, 1):
            # Проверяем, не нужно ли прервать выполнение
            if not should_continue():
                print("\n\nПРОГРАММА ПРЕРВАНА ПОЛЬЗОВАТЕЛЕМ") 
                print(f"Обработано {group_idx-1} из {len(grouped_receipts)} групп")
                break
                
            # Информация о группе
            if len(group) == 1:
                group_type = "одиночная запись"
                rec_id_display = group[0].get('rec_id', 'нет')
                group_sum = float(group[0].get('bnds', 0))
                max_in_group = group_sum
            else:
                group_type = f"группа из {len(group)} записей"
                rec_id_display = group[0].get('rec_id', 'неизвестно')
                group_sum = sum(float(r.get('bnds', 0)) for r in group)
                max_in_group = max(float(r.get('bnds', 0)) for r in group)
            
            print(f"\n[{group_idx}/{len(grouped_receipts)}] {group_type}")
            print(f"   rec_id: {rec_id_display}")
            print(f"   Сумма группы: {group_sum:.2f} руб. (макс в группе: {max_in_group:.2f})")
            print(f"   Прогресс: {(group_idx/len(grouped_receipts))*100:.1f}%")
            print("-" * 40)
            
            # Проверка первой записи
            skip, reason = converter.should_skip_receipt(group[0])
            if skip:
                print(f"   ПРОПУСК группы: {reason}")
                processed_records += len(group)
                continue
            
            # Преобразование
            try:
                if len(group) == 1:
                    api_receipt = converter.convert_db_to_api_v4(group[0])
                else:
                    api_receipt = converter.convert_group_to_api_v4(group)
            except Exception as e:
                print(f"   ОШИБКА преобразования: {e}")
                error_groups += 1
                processed_records += len(group)
                continue
            
            # Отправка
            print(f"   Отправка чека...")
            
            try:
                success, result = api.register_receipt(
                    api_receipt,
                    operation="sell",
                    wait_for_result=True,
                    timeout_seconds=timeout_seconds,
                    db_manager=db_manager
                )
                
                processed_groups += 1
                processed_records += len(group)
                
                if success:
                    print(f"   ✓ УСПЕШНО! UUID: {result.get('uuid')}")
                    
                    receipt_number = None
                    fd_number = None
                    fpd = None
                    receipt_date = None
                    receipt_total = None
                    saved_to_db = False
                    
                    if 'receipt_info' in result:
                        receipt_info = result['receipt_info']
                        receipt_number = receipt_info.get('fiscal_receipt_number')  # Порядковый номер
                        fd_number = receipt_info.get('fiscal_document_number')  # СКВОЗНОЙ номер
                        fpd = receipt_info.get('fiscal_document_attribute')
                        receipt_date = receipt_info.get('receipt_date')
                        receipt_total = receipt_info.get('total')
                        
                        if fd_number:
                            print(f"     СКВОЗНОЙ № чека: {fd_number}")
                            success_with_receipts += 1
                            if receipt_total:
                                total_sum_success += float(receipt_total)
                            saved_to_db = True
                            saved_to_db_count += len(group)
                            
                            # Сохраняем в io_check_print для всех записей в группе - передаем СКВОЗНОЙ номер
                            print(f"  Сохранение данных в io_check_print...")
                            db_manager.save_receipts_batch_to_print_table(
                                group, 
                                receipt_number,  # Оставляем для совместимости
                                fd_number  # Передаем СКВОЗНОЙ номер
                            )
                    
                    # Сохраняем номер чека для КАЖДОЙ записи в группе
                    for record in group:
                        record_id = record.get('id')
                        record_sum = float(record.get('snds', 0))
                        record_bnds = float(record.get('bnds', 0))
                        record_client = record.get('name_cl', '')
                        
                        with open(receipts_csv_file, "a", encoding="utf-8") as f:
                            f.write(f"{record_id};")
                            f.write(f"{rec_id_display};")
                            f.write(f"{group_idx};")
                            f.write(f"{receipt_number if receipt_number else 'N/A'};")
                            f.write(f"{fd_number if fd_number else 'N/A'};")
                            f.write(f"{fpd if fpd else 'N/A'};")
                            f.write(f"{receipt_date if receipt_date else 'N/A'};")
                            f.write(f"{receipt_total if receipt_total else group_sum:.2f};")
                            f.write(f"{record_sum:.2f};")
                            f.write(f"{'АВАНС' if group[0].get('advance') == 1 else 'ПОЛНЫЙ РАСЧЕТ'};")
                            f.write(f"{record_client.replace(';', ',')};")
                            f.write(f"{'УСПЕШНО' if fd_number else 'ОТПРАВЛЕНО'};")
                            f.write(f"{result.get('uuid', 'N/A')};")
                            f.write(f"{'ДА' if saved_to_db and fd_number else 'НЕТ'};")
                            f.write(f"{record_bnds:.2f}\n")
                    
                else:
                    error_msg = result.get('error', {}).get('text', str(result))
                    print(f"     ✗ ОШИБКА: {error_msg[:100]}")
                    error_groups += 1
                    
                    for record in group:
                        record_id = record.get('id')
                        record_sum = float(record.get('snds', 0))
                        record_bnds = float(record.get('bnds', 0))
                        record_client = record.get('name_cl', '')
                        
                        with open(receipts_csv_file, "a", encoding="utf-8") as f:
                            f.write(f"{record_id};")
                            f.write(f"{rec_id_display};")
                            f.write(f"{group_idx};")
                            f.write(f"N/A;N/A;N/A;N/A;")
                            f.write(f"{group_sum:.2f};")
                            f.write(f"{record_sum:.2f};")
                            f.write(f"{'АВАНС' if group[0].get('advance') == 1 else 'ПОЛНЫЙ РАСЧЕТ'};")
                            f.write(f"{record_client.replace(';', ',')};")
                            f.write(f"ОШИБКА: {error_msg[:50]};")
                            f.write(f"{result.get('uuid', 'N/A')};")
                            f.write(f"НЕТ;")
                            f.write(f"{record_bnds:.2f}\n")
            
            except Exception as e:
                print(f"   ✗ КРИТИЧЕСКАЯ ОШИБКА: {e}")
                error_groups += 1
                processed_records += len(group)
            
            # Пауза между группами
            if group_idx < len(grouped_receipts) and should_continue():
                time.sleep(0.5)
        
        # Завершение
        total_time = (time.time() - start_time) / 60
        
        print("\n" + "="*60)
        print("ОБРАБОТКА ЗАВЕРШЕНА!")
        print("="*60)
        print(f"Всего групп: {len(grouped_receipts)}")
        print(f"Всего записей: {processed_records}")
        print(f"Успешно групп: {processed_groups - error_groups}")
        print(f"С номерами чеков: {success_with_receipts}")
        print(f"С ошибками: {error_groups}")
        print(f"Сохранено в БД: {saved_to_db_count} записей")
        print(f"Общая сумма: {total_sum_success:.2f} руб.")
        print(f"Время: {total_time:.1f} минут")
        print("="*60)
        print(f"\nРезультаты в: {session_dir}")
        
    finally:
        processing_active = False
        processing_complete = True



def main():
    """Главная функция программы"""
    global program_running, close_requested
    
    # Устанавливаем кодировку консоли для Windows
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    
    print("="*60)
    print("ПРОГРАММА ЗАГРУЗКИ ЧЕКОВ В ИНИТПРО-КАССА")
    print("="*60)
    print(f"Режим работы: {'ЧЕРЕЗ ПРОКСИ' if USE_PROXY else 'ПРЯМОЕ СОЕДИНЕНИЕ'}")
    print("="*60)
    print("\nСОВЕТ: При попытке закрыть окно программы") 
    print("   появится диалог подтверждения. Программа")
    print("   продолжит работу до вашего решения.\n")
    
    # Парсим аргументы командной строки
    date_arg = parse_arguments()
    
    setup_directories()
    
    # Создаем экземпляр DatabaseManager для проверки таблицы
    temp_db = DatabaseManager()
    temp_db.setup_proxy()
    db_name = temp_db.find_correct_database()
    if db_name:
        temp_db.ensure_print_table_exists()
    
    # Запускаем основную функцию обработки
    try:
        process_receipts_by_date_range(target_date=date_arg)
    except KeyboardInterrupt:
        print("\n\nПрограмма прервана пользователем (Ctrl+C)") 
        program_running = False
    except Exception as e:
        print(f"\n\nКритическая ошибка: {e}") 
        import traceback
        traceback.print_exc()
        program_running = False
    
    # Завершение работы
    print("\n" + "="*60)
    print("РАБОТА ПРОГРАММЫ ЗАВЕРШЕНА")
    print("="*60)
    
    # Ожидание ввода с проверкой закрытия окна
    print("\nНажмите Enter для выхода...")
    
    # Простой способ ожидания Enter без select
    try:
        # Используем обычный input, но с обработкой сигналов
        input()
    except KeyboardInterrupt:
        print("\n\nВыход по запросу пользователя...")
    except Exception as e:
        print(f"\nОшибка при ожидании ввода: {e}")
        print("Программа будет закрыта через 3 секунды...")
        time.sleep(3)

if __name__ == "__main__":
    main()

#в данной программе мне нужно чтобы была реализована следующая штука: при попытке любым способом закрыть окно консоли в момент когда запущена данная программа в виде exe файла то окно консоли просто так не должно ни в коем случае закрыться сначала выводится окно подтверждения с двумя кнопками да или нет закрыть окно или нет, при нажатии на нет консоль должна работать дальше и не закрываться а при нажатии на да процесс должен быть убит и консоль закрыта