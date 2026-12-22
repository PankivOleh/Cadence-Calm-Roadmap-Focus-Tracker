"""Pre-populated Python Backend / FastAPI -> ML roadmap seed data."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TopicSeed:
    slug: str
    title: str
    is_mini_project: bool = False
    is_bonus: bool = False


@dataclass(frozen=True)
class StageSeed:
    code: str
    title: str
    is_job_ready_stage: bool = False
    badge: str = ""
    topics: tuple[TopicSeed, ...] = field(default_factory=tuple)


ROADMAP_SEED: tuple[StageSeed, ...] = (
    StageSeed(
        code="0",
        title="Етап 0. Фундамент Python та інженерні основи",
        is_job_ready_stage=True,
        topics=(
            TopicSeed("s0_data_types", "Типи даних (int, float, str, bool, None)"),
            TopicSeed("s0_conditions_loops", "Умови та цикли"),
            TopicSeed("s0_functions_scope", "Функції та область видимості"),
            TopicSeed(
                "s0_data_structures_algos",
                "Структури даних (list, dict, set, tuple) та базові алгоритми (оптимізація, бінарний пошук)",
            ),
            TopicSeed(
                "s0_oop",
                "ООП (класи, об'єкти, інкапсуляція, гібридна модель Python)",
            ),
            TopicSeed(
                "s0_type_hints",
                "Типізація (type hints, PEP 484: str, int, Optional, List)",
            ),
            TopicSeed("s0_async_basics", "Основи асинхронності (async / await)"),
            TopicSeed(
                "s0_env_tools",
                "Середовище та інструменти (venv, pip, CLI, Git)",
            ),
            TopicSeed(
                "s0_config_security",
                "Безпека конфігурації (змінні середовища, файл .env)",
            ),
            TopicSeed(
                "s0_bonus_files_exceptions",
                "Робота з файлами, JSON, виключення (try/except/finally) та менеджер контексту (with)",
                is_bonus=True,
            ),
            TopicSeed(
                "s0_bonus_code_quality",
                "Якість коду та форматування (ruff, black, pyproject.toml)",
                is_bonus=True,
            ),
        ),
    ),
    StageSeed(
        code="0.5",
        title="Етап 0.5. Основи бекенду, HTTP та REST",
        is_job_ready_stage=True,
        topics=(
            TopicSeed(
                "s05_client_server",
                "Клієнт-серверна архітектура та життєвий цикл запиту (JSON / HTML)",
            ),
            TopicSeed(
                "s05_http_methods_codes",
                "HTTP-методи (GET, POST, PUT, DELETE) та статус-коди відповідей",
            ),
            TopicSeed(
                "s05_rest_principles",
                "Принципи RESTful API, обробка помилок та API management",
            ),
            TopicSeed(
                "s05_backend_arch",
                "Архітектура бекенду (фреймворк, СКБД, ORM/SQL, авторизація, деплой)",
            ),
            TopicSeed(
                "s05_frameworks_microservices",
                "Порівняння FastAPI, Django та Flask; базові принципи мікросервісів",
            ),
            TopicSeed(
                "s05_bonus_headers_https_dns",
                "HTTP-заголовки, cookies, query-рядки та базове розуміння HTTPS / TLS і DNS",
                is_bonus=True,
            ),
        ),
    ),
    StageSeed(
        code="1",
        title="Етап 1. Основи FastAPI",
        is_job_ready_stage=True,
        topics=(
            TopicSeed(
                "s1_app_uvicorn",
                "Створення застосунку та запуск через ASGI-сервер Uvicorn (розуміння ролі Gunicorn + Nginx у продакшені)",
            ),
            TopicSeed(
                "s1_routing",
                "Маршрутизація (@app.get, @app.post, @app.put, @app.delete)",
            ),
            TopicSeed(
                "s1_path_query",
                "Path-параметри та Query-параметри",
            ),
            TopicSeed(
                "s1_pydantic_response",
                "Приймання даних через Pydantic BaseModel, response_model та статус-коди",
            ),
            TopicSeed(
                "s1_coercion_validation",
                "Автоматичне приведення типів (type coercion), помилки валідації, опціональні поля та значення за замовчуванням",
            ),
            TopicSeed(
                "s1_openapi_docs",
                "Автоматична OpenAPI-документація (/docs Swagger UI та /redoc)",
            ),
            TopicSeed(
                "s1_api_router",
                "Модульна структура через APIRouter, теги та метадані",
            ),
            TopicSeed(
                "s1_bonus_di_basics",
                "Dependency Injection (Depends) — базові залежності та перевикористання логіки",
                is_bonus=True,
            ),
            TopicSeed(
                "s1_mini_products_crud",
                "[Мініпроєкт] Products CRUD API у пам’яті",
                is_mini_project=True,
            ),
        ),
    ),
    StageSeed(
        code="2",
        title="Етап 2. Pydantic та просунута валідація даних",
        is_job_ready_stage=True,
        topics=(
            TopicSeed(
                "s2_nested_models",
                "Вкладені моделі Pydantic та розділення схем запиту й відповіді",
            ),
            TopicSeed(
                "s2_custom_validators",
                "Кастомні валідатори (@field_validator та @model_validator)",
            ),
            TopicSeed(
                "s2_complex_types",
                "Складні типи (Enum, Union, Optional, List, Dict)",
            ),
            TopicSeed(
                "s2_model_config",
                "Конфігурація моделей (model_config, alias, populate_by_name) та кастомна JSON-серіалізація",
            ),
            TopicSeed(
                "s2_forms_uploads",
                "Робота з формами (Form data) та завантаження файлів (UploadFile)",
            ),
            TopicSeed(
                "s2_bonus_pydantic_settings",
                "Конфігурація застосунку через pydantic-settings (BaseSettings + .env)",
                is_bonus=True,
            ),
            TopicSeed(
                "s2_mini_user_registration",
                "[Мініпроєкт] User Registration API із завантаженням аватара",
                is_mini_project=True,
            ),
        ),
    ),
    StageSeed(
        code="3",
        title="Етап 3. Бази даних, SQLAlchemy 2.0 та Alembic",
        is_job_ready_stage=True,
        badge="MIN. JOB READY",
        topics=(
            TopicSeed(
                "s3_sql_sqlite_pg",
                "Основи SQL-запитів; робота з SQLite та перехід на PostgreSQL",
            ),
            TopicSeed(
                "s3_async_sqlalchemy",
                "Асинхронний SQLAlchemy 2.0 (async engine, async session, драйвер asyncpg, connection pooling)",
            ),
            TopicSeed(
                "s3_orm_mapped",
                "ORM-моделі з Mapped та mapped_column",
            ),
            TopicSeed(
                "s3_async_crud_depends",
                "Асинхронні CRUD-операції та ін’єкція сесії БД через Depends()",
            ),
            TopicSeed(
                "s3_relationships_eager",
                "Зв’язки між таблицями (one-to-many, many-to-many) та жадібне завантаження (selectinload, joinedload)",
            ),
            TopicSeed(
                "s3_soft_delete",
                "Патерн м’якого видалення (is_deleted)",
            ),
            TopicSeed(
                "s3_alembic",
                "Міграції в Alembic (init, генерація, upgrade/downgrade, безпечне додавання колонок з обробкою NULL)",
            ),
            TopicSeed(
                "s3_bonus_indexes_explain",
                "Індекси в PostgreSQL, EXPLAIN ANALYZE та уникнення проблеми N+1",
                is_bonus=True,
            ),
            TopicSeed(
                "s3_bonus_transactions",
                "Транзакції, рівні ізоляції та обробка конфліктів цілісності (IntegrityError)",
                is_bonus=True,
            ),
            TopicSeed(
                "s3_mini_blog_api",
                "[Мініпроєкт] Blog API на PostgreSQL у Docker Compose",
                is_mini_project=True,
            ),
        ),
    ),
    StageSeed(
        code="4",
        title="Етап 4. Автентифікація, авторизація та безпека",
        is_job_ready_stage=False,
        topics=(
            TopicSeed(
                "s4_oauth2_jwt",
                "OAuth2PasswordBearer та генерація/перевірка JWT-токенів (python-jose)",
            ),
            TopicSeed(
                "s4_refresh_rotation",
                "Refresh-токени та ротація токенів",
            ),
            TopicSeed(
                "s4_password_hashing",
                "Хешування паролів (passlib / bcrypt)",
            ),
            TopicSeed(
                "s4_get_current_user_rbac",
                "Залежність get_current_user та рольовий доступ (RBAC)",
            ),
            TopicSeed(
                "s4_api_key_auth",
                "Автентифікація за API-ключем (Header / Query)",
            ),
            TopicSeed(
                "s4_rate_limit_cors",
                "Rate limiting (slowapi), налаштування CORS middleware",
            ),
            TopicSeed(
                "s4_exceptions_handlers",
                "HTTPException та кастомні обробники помилок",
            ),
            TopicSeed(
                "s4_bonus_owasp_api",
                "Базові вразливості OWASP API Security (SQL-ін’єкції, IDOR/BOLA, керування секретами)",
                is_bonus=True,
            ),
            TopicSeed(
                "s4_mini_task_api",
                "[Мініпроєкт] Захищений Task API із правами user/admin",
                is_mini_project=True,
            ),
        ),
    ),
    StageSeed(
        code="5",
        title="Етап 5. Тестування, інфраструктура та продакшн",
        is_job_ready_stage=False,
        topics=(
            TopicSeed(
                "s5_async_pytest_httpx",
                "Асинхронні юніт- та інтеграційні тести (pytest + httpx.AsyncClient)",
            ),
            TopicSeed(
                "s5_fixtures_override",
                "Фікстури (fixtures) та підміна тестової БД через override_dependency",
            ),
            TopicSeed(
                "s5_background_tasks",
                "Легкі фонові задачі (BackgroundTasks)",
            ),
            TopicSeed(
                "s5_celery_redis",
                "Черги задач та кешування (Celery + Redis, rate limiting через Redis)",
            ),
            TopicSeed(
                "s5_lifespan_middleware",
                "Lifespan events (startup/shutdown) та власні middleware",
            ),
            TopicSeed(
                "s5_logging_sentry_health",
                "Структуроване логування (structlog / loguru), Sentry та health check ендпоінт",
            ),
            TopicSeed(
                "s5_docker",
                "Написання Dockerfile та docker-compose",
            ),
            TopicSeed(
                "s5_cloud_deploy",
                "Деплой у хмарі (наприклад, AWS Lambda + Mangum або ECS / Railway / Fly.io)",
            ),
            TopicSeed(
                "s5_bonus_github_actions",
                "CI/CD пайплайн на GitHub Actions (автозапуск pytest та лінтера при push/PR)",
                is_bonus=True,
            ),
            TopicSeed(
                "s5_bonus_mini_prod_deploy",
                "[Мініпроєкт] Продакшн-деплой FastAPI-сервісу з тестами, CI та логуванням",
                is_mini_project=True,
                is_bonus=True,
            ),
        ),
    ),
    StageSeed(
        code="6",
        title="Етап 6. Місток у ML (після закріплення бекенду)",
        is_job_ready_stage=False,
        topics=(
            TopicSeed(
                "s6_e2e_supervised",
                "Побудова повної end-to-end моделі з учителем (baseline, оцінка помилок, спільний препроцесинг, версіонування)",
            ),
            TopicSeed(
                "s6_applied_math",
                "Прикладна математика для ML (вектори, матриці, градієнти, ймовірність, крос-ентропія, регуляризація, distribution shift)",
            ),
            TopicSeed(
                "s6_ml_ecosystem",
                "Екосистема ML-бібліотек (Pandas, NumPy, scikit-learn, PyTorch, TensorFlow)",
            ),
            TopicSeed(
                "s6_data_contracts",
                "Контракти даних (дані як версіонована залежність)",
            ),
            TopicSeed(
                "s6_ml_serving_fastapi",
                "Продакшн-сервінг ML-моделей через FastAPI (латентність, таймаути, фолбеки, моніторинг якості)",
            ),
            TopicSeed(
                "s6_bonus_mini_ml_api",
                "[Мініпроєкт] ML Inference API на FastAPI (валідація фіч, версія моделі, healthcheck)",
                is_mini_project=True,
                is_bonus=True,
            ),
        ),
    ),
)
