# Pharmacy Web

Простой веб-сервис для аптеки на Python, Flask и SQLite.

## Возможности
- **Склад:** список лекарств, поиск, продажа и приёмка.
- **Продажи:** отчёт за сегодня, неделю, месяц, год и всё время, отмена последней продажи, выгрузка в CSV.
- **Заканчивается:** лекарства с остатком меньше 5 шт.
- **Новое лекарство:** добавление позиции (остаток пополняется на странице «Склад»).
- Светлая и тёмная тема.

## Требования
Python 3.10 или новее.

## Установка и запуск
    python -m venv venv
    source venv/bin/activate      # Windows: venv\Scripts\activate
    pip install -r requirements.txt
    python pharmweb.py

На этом компьютере откройте http://127.0.0.1:5000.

## Доступ по локальной сети
1. Узнайте IP компьютера: `ipconfig` (Windows), `ip a` (Linux), `ipconfig getifaddr en0` (Mac, Wi-Fi).
2. С другого устройства в той же сети откройте `http://IP-компьютера:5000`.
3. Если не открывается, разрешите Python в брандмауэре для частных сетей и проверьте, что сеть не гостевая.

## Структура
    pharmweb/
    ├── pharmweb.py                 сервер и API
    ├── pharmweb.db                 база (создаётся при первом запуске)
    ├── requirements.txt
    ├── README.md
    └── templates/
        ├── pharmweb_base.html      общий каркас, меню и стили
        ├── pharmweb.html           склад
        ├── pharmweb_sales.html     продажи
        ├── pharmweb_low.html       заканчивается
        └── pharmweb_add.html       новое лекарство

## API
| Метод | Адрес | Параметры |
|---|---|---|
| GET | /api/stock | q |
| POST | /api/medicines | name, price |
| POST | /api/supplies | medicine_id, qty |
| POST | /api/sales | medicine_id, qty |
| POST | /api/sales/undo | пустой JSON `{}` |
| GET | /api/reports/low-stock | |
| GET | /api/reports/sales | period: day, week, month, year, all |
| GET | /api/reports/sales.csv | period |

Пример продажи (Linux и Mac):

    curl -X POST http://127.0.0.1:5000/api/sales -H "Content-Type: application/json" -d '{"medicine_id":1,"qty":2}'

## Данные
Все данные лежат в `pharmweb.db`. Для резервной копии остановите сервер и скопируйте этот файл. Если его удалить, при запуске появится новая база с примерами.

## Ограничения
Авторизации нет, используется встроенный сервер Flask. Не открывайте сервис в интернет.
