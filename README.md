# Hackathon App

Стек приложения: Java 21, Maven, Spring Boot 3.2.4 и Thymeleaf. База — **Redis**, согласно уточнению. Python вынесен в отдельный процесс. Версия Spring Boot сохранена из исходного проекта.

Подготовлена только инфраструктура: страницы, маршруты, HTTP-клиент Python-сервиса, настройки Redis и точки расширения. Бизнес-логика, статистические расчёты, предикционная модель, выполнение скриптов и операции хранения данных **не реализованы**. Игровая логика, бот, комментарии, рейтинги, пользователи, старые тесты и игровые ресурсы не перенесены. PostgreSQL, JPA и встроенные учётные данные удалены из каркаса. Исходный архив не изменялся.

## Архитектура

```text
Браузер → Java / Spring Boot :8080
             ├── Thymeleaf: главная, статистика, прогнозирование
             ├── Redis :6379 (подключение настроено, операций с данными пока нет)
             └── AnalyticsGateway → HTTP → Python :8001
                                            └── ScriptService.run(...) [заглушка]
                                                  ├── scripts/statistics.py
                                                  └── scripts/prediction.py
```

Python-сервис не обращается к Redis: будущие данные для вычислений передаёт Java-приложение. Прямое подключение Python к базе можно добавить, когда появятся требования к данным.

## Структура

```text
pom.xml                           Java-приложение
compose.yaml                      Локальный Redis с постоянным томом
src/main/java/com/hackathon/app/
  Application.java                Единая точка входа
  config/                         Настройки HTTP-клиента
  server/controller/              Страницы Thymeleaf
  server/webservice/              API и обработка ошибок Python-сервиса
  analytics/                      Контракт и HTTP-адаптер Python-сервиса
  domain/                         Место для будущих сущностей
  repository/                     Место для работы с Redis
  service/                        Место для бизнес-сценариев
src/main/resources/
  application.properties          Порты, Redis, адрес Python и таймауты
  templates/                      Пустая оболочка интерфейса и общие фрагменты
  static/css/                     Базовые стили
services/python-analytics/
  analytics_service/api.py         HTTP-маршруты
  analytics_service/service.py     Граница будущего вызова скриптов
  scripts/                        Заглушки статистики и модели
  tests/                          Проверки маршрутов и контракта
```

Основной Java-пакет — `com.hackathon.app`, Maven-координаты — `com.hackathon:hackathon-app`. Пустые слои обозначены через `package-info.java`.

## Запуск

Нужны JDK 21, Maven 3.6.3+ и Python 3.10+. Docker нужен только для удобного запуска локального Redis. Сторонних зависимостей у Python-сервиса пока нет.

Из корня проекта:

```powershell
docker compose up -d redis
```

В отдельном терминале, из корня проекта:

```powershell
cd services/python-analytics
python -m analytics_service
```

В другом терминале, из корня проекта:

```powershell
mvn spring-boot:run
```

Открыть <http://localhost:8080>. Проверки доступности: `GET http://localhost:8080/api/health` и `GET http://127.0.0.1:8001/health`.

Проверки доступности подтверждают работу процессов, а не подключение к Redis и не готовность модели. Оболочка Java запускается и без работающих Redis/Python: соединения понадобятся при будущих операциях. Встроенный WSGI-сервер Python предназначен для локальной разработки.

## Настройки

Переменные окружения читаются процессами напрямую; файл `.env` автоматически не загружается.

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `APP_PORT` | `8080` | Порт Java-приложения |
| `ANALYTICS_BASE_URL` | `http://127.0.0.1:8001` | Адрес Python для Java |
| `ANALYTICS_HOST` | `127.0.0.1` | Адрес привязки Python |
| `ANALYTICS_PORT` | `8001` | Порт Python |
| `REDIS_HOST` | `127.0.0.1` | Адрес Redis |
| `REDIS_PORT` | `6379` | Порт Redis |
| `REDIS_DATABASE` | `0` | Номер базы |
| `REDIS_USERNAME` | пусто | Имя пользователя Redis, если требуется |
| `REDIS_PASSWORD` | пусто | Пароль Redis, если требуется |

Redis в `compose.yaml` публикуется только на loopback и сохраняет данные в том `redis-data`. Spring Boot создаёт `StringRedisTemplate`; собственных репозиториев пока нет, их автоматическое сканирование отключено. Схемы ключей, TTL и формат значений определяются при реализации предметной области.

## Контракт аналитики

| Java API | Python API | Результат сейчас |
| --- | --- | --- |
| `POST /api/statistics` | `POST /v1/statistics` | `501 NOT_IMPLEMENTED` |
| `POST /api/predictions` | `POST /v1/predictions` | `501 NOT_IMPLEMENTED` |

Временный JSON-конверт одинаков для двух операций:

```json
{"data": {}}
```

`data` обязателен и должен быть объектом. Состав полей и формат успешного результата ещё не определены. Java возвращает `503 ANALYTICS_UNAVAILABLE`, если Python недоступен, и `502 ANALYTICS_ERROR` при другом ошибочном ответе Python. Таймауты соединения/ответа — 2/5 секунд.

Проверить заглушку из PowerShell:

```powershell
Invoke-WebRequest -Method Post -Uri http://localhost:8080/api/statistics -ContentType application/json -Body '{"data":{}}'
```

Ожидается HTTP 501; PowerShell может показать его как ошибку запроса. Это предусмотренное поведение заглушки. Скрипты сейчас не импортируются и не запускаются. В API отсутствуют параметры для передачи произвольного имени скрипта или команды.

## Проверки

Из корня проекта:

```powershell
mvn test
```

Из `services/python-analytics`:

```powershell
python -m unittest discover -s tests -v
```

Java-тесты проверяют запуск контекста с Redis-конфигурацией, страницы, передачу запроса HTTP-клиентом и обработку отсутствующего Python; внешний HTTP-сервис в них подменён. Python-тесты проверяют HTTP-контракт и явные заглушки. Живое чтение/запись Redis и качество модели не проверяются: такой функциональности ещё нет.

## Следующие точки реализации

1. Определить предметную область и поля запросов/ответов.
2. Задать ключи и структуры данных Redis, добавить репозитории.
3. Реализовать статистику в `scripts/statistics.py`.
4. Подключить модель в `scripts/prediction.py`.
5. Заменить заглушку `ScriptService.run` фиксированным выбором скрипта, ограничением времени исполнения и обработкой ошибок.
6. Подключить ввод данных и отображение результатов к подготовленным страницам.
