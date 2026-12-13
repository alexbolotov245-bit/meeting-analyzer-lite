# AI-анализатор встреч Lite
Запуск: `docker compose up -d --build`, затем http://localhost:8088.
Ключ OPENROUTER_API_KEY задаётся в .env. Образец: .env.example.
Принимает WebM/MP4 до 5 минут и 200 МБ. Анализ начинается автоматически.
FFmpeg локально извлекает звук. Только аудио и транскрипт идут в OpenRouter: Whisper Large V3 Turbo и DeepSeek V4.1 Flash 1017.
История сохраняется в local-data/meetings, доступна после обновления страницы и перезапуска контейнеров.
Остановка: `docker compose down`. Незавершённая задача после перезапуска получает ошибку; загрузите запись повторно.
Сервисы независимо запускаются через uvicorn services.media.main:app, services.speech.main:app, services.analysis.main:app с разными портами. Зависимости: requirements.txt. FFmpeg нужен MS-001. Speech и analysis требуют OPENROUTER_API_KEY. Оркестратор: app.main:app, переменные MEDIA_URL/SPEECH_URL/ANALYSIS_URL/DATA_DIR.
Каждый сервис: /healthz, /readyz, /openapi.json и /docs. В Compose только web опубликован на 127.0.0.1:8088.
Одна активная задача; автоматических повторов платных вызовов приложения нет. Приложение не включает автопополнение OpenRouter.
При невалидном AI-ответе или неподтверждённых цитатах показывается ошибка. Смысловая точность AI требует ручной проверки. Учебные записи синтетические; определение личности отсутствует.
Тесты: docker compose run --rm -v ./tests:/workspace/tests:ro web python -m pytest -q tests
Не включать в сдачу .env, local-data, пользовательские видео, аудио и транскрипты. .gitignore исключает их из Git, но OneDrive может синхронизировать их.

Удаление: кнопка корзины в истории с подтверждением удаляет встречу, её транскрипт и конспект. Активную запись сначала необходимо дождаться. Исходное видео пользователя не удаляется.
