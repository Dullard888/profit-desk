Русский · [English](README.en.md)

# Профит

Калькулятор цены и журнал продаж для товаров и услуг. Можно найти цену для заданной прибыли или маржи, записать фактическую продажу, учесть отдельные расходы и выгрузить журнал в CSV.

При себестоимости 1 000 ₽ и комиссии 5% для прибыли 500 ₽ нужна цена 1 578,95 ₽. Если покупатель заплатил 1 600 ₽, запишите эту сумму в журнал. Прибыль составит 520 ₽.

## С чего начать

На странице репозитория нажмите **Code → Download ZIP**. Распакуйте архив целиком. В Windows откройте папку с файлом `run.py`, введите `powershell` в адресной строке Проводника и нажмите Enter. Команда `Get-ChildItem` должна показать этот файл. Если видите только одну папку, откройте её и повторите шаг.

Выполняйте команды по порядку. При ошибке остановитесь и проверьте раздел с решениями внизу. Команды PowerShell предназначены для Windows, блоки Bash — для терминала Linux.

Установите [Python для Windows](https://www.python.org/downloads/windows/) и заново откройте PowerShell. Проверьте версию.

```powershell
py -3 --version
```

Ожидается Python 3.11 или новее. Папка `.venv` изолирует зависимости проекта. Активировать её вручную не потребуется.

## Локальный запуск

Установите Python 3.11 или новее. В Windows запустите `START.bat` или выполните команды в PowerShell из корня проекта.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Для Linux и macOS используйте терминал.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

После запуска откройте адрес из терминала. Система сама выберет свободный локальный порт. При следующем запуске достаточно последней команды. Для остановки нажмите Ctrl+C.

## Настройки и данные

Ключи и регистрация не нужны. База по умолчанию хранится в `data/profit.sqlite3`. Для смены пути скопируйте [.env.example](.env.example) в `.env`, задайте `PROFIT_DB` и перезапустите приложение. Относительные пути отсчитываются от корня проекта. Новый путь к пустому файлу создаст отдельный журнал.

Для резервной копии остановите приложение и скопируйте базу. CSV предназначен для таблиц. Расчёты выполняются через Decimal, суммы хранятся в копейках. Маржа показывает долю прибыли в выручке. Дополнительные затраты вводятся вручную.

## Проверка

В PowerShell выполните `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`. В Linux замените путь к Python на .venv/bin/python. Ожидается 15 успешных тестов.

## Ubuntu 24.04 LTS

Для чистой установки нужен пользователь с правами `sudo`. Откройте терминал или подключитесь по SSH. Скопируйте HTTPS-адрес из **Code → HTTPS** на GitHub. Введите его после команды `read`. Для закрытого репозитория используйте аккаунт с доступом и настроенный Git или перенесите распакованный архив и пропустите клонирование.

```bash
cat /etc/os-release
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
cd ~
read -rp "GitHub HTTPS URL: " REPO_URL
git clone "$REPO_URL" profit-desk
cd profit-desk
ls -a
```

Проверьте, что в списке есть `README.md` и `.env.example`. При повторном запуске клонировать проект заново не нужно.

### Локальный запуск на Ubuntu Desktop

На Ubuntu Server без рабочего стола перейдите к разделу Docker ниже. Для компьютера с браузером продолжайте здесь.

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Дождитесь запуска приложения и откройте адрес из терминала на том же компьютере. Чтобы завершить работу, нажмите Ctrl+C.

## Публикация на Ubuntu Server 24.04 LTS

Начните в папке проекта после клонирования по инструкции выше. Нужны отдельный домен или поддомен, его DNS-запись A с публичным IPv4 сервера и доступ извне по HTTP и HTTPS. Если есть запись AAAA, она тоже должна вести на этот сервер. Ниже используется новый сайт Nginx. На машине с готовой конфигурацией не перезаписывайте существующий сайт.

### 1. Docker и база данных

Для чистой Ubuntu установите Docker из [официального репозитория](https://docs.docker.com/engine/install/ubuntu/). Если Docker и Compose уже работают, пропустите установку.

```bash
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker compose version
```

Журнал общий для всех допущенных пользователей. Контейнер использует Unix-сокет и не публикует TCP-порты. Скопируйте только файлы приложения. Создайте пароль для входа в браузере. Для изменения пароля позже уберите `-c`, чтобы сохранить остальные записи.

```bash
sudo apt install -y nginx apache2-utils curl
sudo mkdir -p /srv/profit-desk
sudo cp -R app static templates Dockerfile compose.yaml .dockerignore requirements.txt deploy.nginx /srv/profit-desk/
cd /srv/profit-desk
sudo install -d -o 10001 -g 10001 -m 700 data
sudo install -d -o 10001 -g 10001 -m 755 runtime
sudo htpasswd -c /etc/nginx/profit.htpasswd owner
sudo chown root:www-data /etc/nginx/profit.htpasswd
sudo chmod 640 /etc/nginx/profit.htpasswd
sudo docker compose up -d --build
sudo docker compose ps
sudo curl --unix-socket runtime/app.sock http://localhost/api/operations
```

Дождитесь ответа JSON с полями `items` и `summary`. При первом старте повторите последнюю команду через несколько секунд. База хранится в `/srv/profit-desk/data/profit.sqlite3` независимо от локального .env.

### 2. Настройте домен и HTTPS

Введите своё доменное имя без протокола и пути. Выполните блоки в одном сеансе Bash. Сначала Nginx покажет временную страницу. После подтверждения домена Certbot установит сертификат.

```bash
sudo apt install -y certbot python3-certbot-nginx
read -rp "Domain: " DOMAIN
getent hosts "$DOMAIN"
sudo mkdir -p /var/www/profit-desk-setup
echo "Setup OK" | sudo tee /var/www/profit-desk-setup/index.html
CONF=/etc/nginx/sites-available/profit-desk
sudo tee "$CONF" >/dev/null <<EOF
server {
    server_name $DOMAIN;
    root /var/www/profit-desk-setup;
    index index.html;
}
EOF
sudo ln -s "$CONF" /etc/nginx/sites-enabled/profit-desk
sudo nginx -t && sudo systemctl reload nginx
curl "http://$DOMAIN/"
```

Ожидается `Setup OK`. Если видите другой сайт, проверьте DNS и имя домена. Продолжайте только после успешной проверки. Укажите почту для сертификата и ответьте на вопросы Certbot.

```bash
sudo certbot --nginx --redirect -d "$DOMAIN"
sudo nano "$CONF"
```

В блоке `server` с сертификатом найдите строку `root /var/www/profit-desk-setup;`. Замените только её следующей строкой. Оставьте перенаправление HTTP и параметры сертификата без изменений.

```nginx
include /srv/profit-desk/deploy.nginx;
```

В nano нажмите Ctrl+O, Enter, затем Ctrl+X. Проверьте конфигурацию перед перезагрузкой.

```bash
sudo nginx -t && sudo systemctl reload nginx
curl -I "https://$DOMAIN/"
sudo certbot renew --dry-run
```

Без пароля ожидается **401**. Откройте HTTPS-адрес в браузере, введите `owner` и созданный пароль. Если журнал виден без пароля, закройте доступ и проверьте [конфигурацию](deploy.nginx).

## Обновление и устранение ошибок

В каталоге `/srv/profit-desk` выполните команды ниже. Они остановят контейнер и сохранят копию базы вне папки проекта. Если копирование завершилось ошибкой, не обновляйте приложение.

```bash
sudo docker compose down
sudo install -m 600 data/profit.sqlite3 "/root/profit-$(date +%Y%m%d-%H%M%S).sqlite3"
```

В исходной папке выполните `git pull --ff-only` и повторите копирование файлов приложения из шага 1. Вернитесь в `/srv/profit-desk` и выполните `sudo docker compose up -d --build`. Сохраните существующие папки data и runtime и файл паролей.

| Проблема | Решение |
| --- | --- |
| Нет модуля dotenv | Повторите установку зависимостей через Python из .venv |
| Журнал пуст | Проверьте путь PROFIT_DB и выбранные фильтры |
| 502 от Nginx | Выполните `sudo docker compose logs --tail 50` и проверьте доступ к runtime/app.sock |
| 401 после входа | Проверьте имя owner и смените пароль через `sudo htpasswd /etc/nginx/profit.htpasswd owner` |
