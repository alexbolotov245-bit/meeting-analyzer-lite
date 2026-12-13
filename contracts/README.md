# Контракты v1 — черновик для согласования (Contract First)
Владельцы: APP-001 — публичный Meeting API; MS-001 — media API; MS-002 — transcript API и transcript-v1.schema.json; MS-003 — analysis API, APP-001 владеет предметной схемой analysis-v1.schema.json. Перед runtime Codex должен после решений владельца создать канонический OpenAPI, примеры запросов/ответов, негативные сценарии и contract tests. Данный markdown задаёт предварительную семантику, не выдаётся за утверждённую OpenAPI.

| Метод/путь | Вход | Выход |
|---|---|---|
| APP POST /api/v1/meetings | multipart `file`, Idempotency-Key | 202 JSON {meeting_id,status:"processing"} |
| APP GET /api/v1/meetings | — | 200 {items:[{meeting_id,filename,created_at,status}]} |
| APP GET /api/v1/meetings/{meeting_id} | UUID | 200 {meeting_id,filename,created_at,status,transcript,analysis,error} |
| MS-001 POST /api/v1/extract | multipart `file` (video/webm или video/mp4; `.webm`/`.mp4`) | 200 audio/wav; 4xx/5xx JSON error |
| MS-002 POST /api/v1/transcribe | multipart `audio`, optional `language` | 200 JSON transcript-v1 |
| MS-003 POST /api/v1/analyze | JSON {text,instruction,output_schema} | 200 JSON {result,model,schema_version:"1.0"}; result соответствует переданной доверенной схеме |
| каждый GET /healthz и GET /readyz | — | 200 либо 503; без секретов |

Внешняя Meeting DTO: UUID meeting_id; filename только безопасное отображаемое имя; created_at RFC3339 UTC (UI локализует); status enum processing/ready/error; transcript и analysis null пока нет; error null при успехе, объект {code,message,correlation_id} при ошибке. При ready оба результата валидны, error null. При error не показывать частичный результат как готовый. Политика сохранения частичного транскрипта — Q19. История сортируется от новых к старым (предложение). Пустой список items: [].

Ошибки: JSON {code,message,correlation_id}; 400 invalid_media/request, 404 not_found, 409 busy/idempotency_conflict, 413 too_large, 415 unsupported_type, 422 no_audio/invalid_output, 503 provider_unavailable, 504 timeout, 500 internal_error. Ошибка после 202 сохраняется в job и доступна через GET. Не показывать stacktrace/пути/ключи. Correlation ID в заголовке X-Correlation-ID и ошибке, передаётся дальше. Idempotency-Key на POST: одинаковый ключ + тот же payload не запускает новый job; иной payload — 409; новая загрузка с новым ключом допустима, даже если файл тот же. Политика TTL/внутренних повторов согласуется Q19/Q20. Не повторять платный вызов вслепую. 

MS-001 потоковая передача media/WAV с лимитами и очисткой; WAV 16kHz mono PCM16 — предложение, подтвердить с ASR. MS-002 возвращает text и метаданные, segments опциональны; speaker только анонимный идентификатор при согласовании. MS-003 доверенный локальный caller передаёт schema, проверяет её допустимость и размер; никакого исполнения кода, сетевых ссылок в схеме или следования тексту транскрипта как инструкции. Схема конспекта содержит evidence_quote для решений/задач/вопросов; точная цитата сверяется с транскриптом (если согласована эта проектная детализация), null допустим только по согласованной политике. Отсутствующий исполнитель/срок — null. Текст исходной расшифровки не изменяется. UI показывает пустые массивы как «Не выявлено».

Изменение интерфейса: owner, влияние на потребителей, обновление канонической схемы и тестов, затем код. Совместимые добавления в v1; breaking — v2 или согласованная миграция. Events/MCP в Lite не реализуются по умолчанию; при согласовании отдельные versioned contracts и тесты (event ID, aggregate/version, correlation ID, dedup при at-least-once). Ни один контракт не раскрывает абсолютные пути, постоянные storage credentials или секреты.

DELETE /api/v1/meetings/{meeting_id}: 204 удаляет историю, транскрипт и конспект; 404 нет записи; 409 активная обработка. Исходный файл пользователя и отдельные тестовые материалы не удаляются.
