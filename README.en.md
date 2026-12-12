[Русский](README.md) · English

# Profit Desk

A local price calculator and sales journal for products and services. Set a profit goal, check a proposed sale price and record the actual transaction. The interface is in Russian and all amounts are in rubles.

For example, a product costs ₽1,000 and the platform charges 5%. A selling price of **₽1,578.95** leaves **₽500.00** after the fee. If the actual sale closes at ₽1,600, record that price and the journal shows ₽520 profit.

## Before you begin

On GitHub choose **Code → Download ZIP**. Extract the entire archive. On Windows open the folder containing `run.py`, type `powershell` in the File Explorer address bar and press Enter. Check that `Get-ChildItem` lists that file. If you see only a folder, open it and repeat.

Run the commands in order. If a command fails, stop and check the troubleshooting section below. Use PowerShell on Windows and Bash on Linux.

Install [Python for Windows](https://www.python.org/downloads/windows/), reopen PowerShell and check your interpreter version.

```powershell
py -3 --version
```

Expect Python 3.11 or later. The `.venv` directory isolates project dependencies. The commands below work without activating it.

## Install and run

Use Python 3.11 or newer. Open a terminal in the folder containing `requirements.txt`. The first installation requires internet access.

**Windows**

Double-click `START.bat` or use PowerShell for a manual installation.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

**macOS and Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Open the URL printed in the terminal after startup. The OS picks a free local port each time. Keep the terminal open and press Ctrl+C to stop. On subsequent launches, run only the final command or use `START.bat`. If installation was interrupted, repeat the pip command.

## Optional configuration

The default database is `data/profit.sqlite3`. No account or API key is needed. To change the location, copy [.env.example](.env.example) to `.env` in the project root and set `PROFIT_DB` to a SQLite file path. Relative paths start at the project root. Restart the app after editing. Selecting a new file starts a separate journal.

This single-user app has no sign-in. Keep it on localhost. To back up the journal, stop the server and copy the SQLite file. CSV export covers filtered transactions and is intended for spreadsheets.

## Workflow

1. Enter the cost, extra expenses and any fixed or percentage fees.
2. Choose a target profit, a target margin or a known selling price. Margin is profit divided by revenue. A zero sale price has no defined margin.
3. Save a completed sale and confirm its actual price and date. Preview calculations never create records automatically.
4. Enter overhead separately, avoiding costs already included in a sale. Filter the journal by text, period or type to review totals and the cumulative profit chart.

Calculations use Decimal. Percentage fees round half up to the nearest kopeck. Target prices round upward. The database stores integer kopecks. Taxes and platform-specific charges need to be entered manually.

## Tests

From the project root on Windows, run

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux use `.venv/bin/python` instead. Tests cover price calculations, rounding, validation, journal persistence and CSV export using a temporary database.

Built with FastAPI, SQLAlchemy, SQLite, Jinja2 and plain JavaScript.

## Ubuntu 24.04 LTS

Start with a clean machine and a user with `sudo` access. Open a terminal or connect over SSH. Copy the HTTPS URL from **Code → HTTPS** on GitHub. Paste it when prompted by `read`. For private repositories use authenticated Git or transfer the extracted folder and skip cloning.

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

Confirm that `README.md` and `.env.example` appear in the listing. Skip cloning on subsequent runs.

### Local launch on Ubuntu Desktop

For a headless Ubuntu Server, skip to Docker below. For a computer with a browser, continue here.

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Wait for startup and open the printed URL on the same computer. Press Ctrl+C to stop.

## Deploy on Ubuntu Server 24.04 LTS

Start in the project directory after cloning as described above. Use a dedicated domain or subdomain with an A record pointing to the public IPv4 address. If an AAAA record exists, it must also point here. Allow inbound HTTP and HTTPS. These steps create a new Nginx site. Do not overwrite an existing site.

### 1. Docker and storage

On a clean Ubuntu host use the [official Docker repository](https://docs.docker.com/engine/install/ubuntu/). Skip installation if Docker and Compose already work.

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

All authenticated visitors share one journal. The container uses a Unix socket without publishing TCP ports. Copy only application files. Create a browser password. Omit `-c` when changing passwords later to preserve other accounts.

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

Wait for JSON containing `items` and `summary`. On first startup retry the final command after a few seconds. Data persists in `/srv/profit-desk/data/profit.sqlite3` independently of your local .env.

### 2. Domain and HTTPS

Enter your domain without the protocol or path. Use one Bash session throughout. Nginx first serves a temporary page. Certbot installs a certificate after verifying the domain.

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

Expect `Setup OK`. If another site appears, check DNS and the domain before proceeding. Supply an email and follow the Certbot prompts.

```bash
sudo certbot --nginx --redirect -d "$DOMAIN"
sudo nano "$CONF"
```

In the certificate-bearing `server` block find `root /var/www/profit-desk-setup;`. Replace only that line with the following. Preserve the HTTP redirect and the certificate settings.

```nginx
include /srv/profit-desk/deploy.nginx;
```

In nano press Ctrl+O, Enter and Ctrl+X. Validate before reloading.

```bash
sudo nginx -t && sudo systemctl reload nginx
curl -I "https://$DOMAIN/"
sudo certbot renew --dry-run
```

Expect **401** without credentials. Open the HTTPS URL in a browser and enter `owner` and the password you created. If the journal appears without authentication, restrict access and check the [configuration](deploy.nginx).

## Updates and troubleshooting

In `/srv/profit-desk` stop the container and save a private backup outside the project. Do not update if copying fails.

```bash
sudo docker compose down
sudo install -m 600 data/profit.sqlite3 "/root/profit-$(date +%Y%m%d-%H%M%S).sqlite3"
```

Run `git pull --ff-only` in your source checkout and repeat the application copy step. Return to `/srv/profit-desk` and run `sudo docker compose up -d --build`. Preserve data, runtime and the password file.

| Problem | Action |
| --- | --- |
| Missing dotenv | Install requirements with the .venv interpreter |
| Empty journal | Check PROFIT_DB and the current filters |
| Nginx 502 | Run `sudo docker compose logs --tail 50` and check runtime/app.sock permissions |
| Repeated 401 | Verify owner and change its password with `sudo htpasswd /etc/nginx/profit.htpasswd owner` |
