# analysis — версия 1.0.0
Независимый FastAPI-сервис. Контракт: /openapi.json, /docs. Проверки: /healthz и /readyz.
Запуск из корня: `uvicorn services.analysis.main:app --port 8001` (назначайте каждому сервису свой порт).
Зависимости: requirements.txt. В Compose зависимости изолированы по контейнерам.
media: WebM/MP4 → WAV PCM16 16 кГц моно; до 200 МБ, до 300 секунд; FFmpeg/ffprobe.
speech: WAV → transcript-v1; OPENROUTER_API_KEY; Whisper Large V3 Turbo, русский.
analysis: текст + доверенная инструкция + JSON Schema → проверенный JSON; OPENROUTER_API_KEY, LLM_MODEL (по умолчанию deepseek/deepseek-v4.1-flash-1017).
Коды ошибок: 400/413/415/422 вход или результат, 503 провайдер, 504 таймаут.
Сервисы не сохраняют результаты и не читают чужие хранилища. Ключи и содержимое не логируются.
API-провайдеры оплачиваются балансом OpenRouter. Автопополнение приложение не включает.
