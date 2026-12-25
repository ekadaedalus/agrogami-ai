# Deployment guide: the demo on an Azure VM

Status: the team checked on 2026-12-24 that the site runs on the Azure VM with Docker and PostgreSQL. On 2026-12-25
https://agrogami.jmmn.tech served the new web app and the public demo at `/demo`, and `/ready` reported the risk model as
loaded.

This guide sets up the same thing on a new VM. The VM runs web, API, Prism, worker and PostgreSQL in Docker. Cloudflare
reaches them through the same tunnel the PC used, so the address stays `agrogami.jmmn.tech` and DNS does not change.
Visitors see no change until step 7.

Commands marked **PC** run in PowerShell in the project folder. Commands marked **VM** run after `ssh azureuser@VM-ADDRESS`.
Replace the words in CAPITALS. GitHub is not needed for any step.

## 1. Create the VM

In the [Azure portal](https://portal.azure.com), choose *Create a resource*, then *Virtual machine*:

| Setting | Choose |
|---|---|
| Image | Ubuntu Server 24.04 LTS, x64 |
| Region | Southeast Asia, or the nearest one your subscription allows |
| Size | 2 CPUs and 4 GB memory or more, for example `Standard_B2s` |
| Authentication | SSH public key, user name `azureuser`, *Generate new key pair* |
| Public inbound ports | SSH (22) only |
| OS disk | 30 GB or more |
| Auto-shutdown (*Management* tab) | Off |

Download the key file when Azure offers it. After the VM is created:

- Under *Networking*, change the SSH rule so that its source is *My IP address*. If your internet address changes later,
  update the rule. Do not open 3000, 8000 or 5432. Visitors come through the tunnel, which needs no open port.
- Copy the *Public IP address*. It is VM-ADDRESS below.

**PC:** move the key out of Downloads and let only your account read it, then sign in:

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.ssh"
Move-Item "$env:USERPROFILE\Downloads\KEY-NAME.pem" "$env:USERPROFILE\.ssh\agrogami.pem"
icacls "$env:USERPROFILE\.ssh\agrogami.pem" /inheritance:r /grant:r "$($env:USERNAME):(R)"
Add-Content "$env:USERPROFILE\.ssh\config" "`nHost VM-ADDRESS`n  User azureuser`n  IdentityFile ~/.ssh/agrogami.pem"
ssh azureuser@VM-ADDRESS
```

**VM:** install updates, and add swap space because building the web app may need more than 4 GB of memory:

```bash
sudo apt-get update && sudo apt-get upgrade -y
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
df -h /                 # free disk: aim for 15 GB or more
```

## 2. Install Docker

**VM:**

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
sudo systemctl enable docker
sudo reboot
```

Wait a minute, log in again, then check: `docker compose version`.

## 3. Copy the code from the PC

The first command packs only the files and folders it names, so `.env`, `private_data` and `.venv` are never included.
`node_modules` and other built files are left out by the `--exclude` options.

**PC:**

```powershell
tar -czf "$env:TEMP\agrogami-code.tgz" --exclude=node_modules --exclude=.next --exclude=test-results --exclude=__pycache__ --exclude=*.egg-info --exclude=*.tsbuildinfo --exclude=.env* Dockerfile docker-compose.yml .dockerignore pyproject.toml README.md constraints-tested.txt src docs data/evaluation deploy scripts/run_telegram.py frontend
tar -tzf "$env:TEMP\agrogami-code.tgz" | Select-String '(^|/)(\.env|private_data|\.venv|node_modules)'
```

The second command must print **nothing**. If it prints a name, stop and do not copy the file. Otherwise:

```powershell
scp "$env:TEMP\agrogami-code.tgz" azureuser@VM-ADDRESS:
```

**VM:**

```bash
mkdir -p agrogami-ai && tar -xzf agrogami-code.tgz -C agrogami-ai
cd agrogami-ai
mkdir -p private_data/cloudflared private_data/published
```

## 4. Copy the synthetic demo data

**PC.** Copy the `demo` folder only. Never copy another folder from `private_data`, except the two files named in steps 7
and 9.

```powershell
scp -r private_data\demo azureuser@VM-ADDRESS:agrogami-ai/private_data/
```

**VM:** `chmod -R a+rX private_data/demo`

The import refuses the whole folder if any record is not marked synthetic.

## 5. Settings

**VM:**

```bash
cp deploy/env.example .env && chmod 600 .env
openssl rand -hex 32                          # use this as POSTGRES_PASSWORD
openssl rand -base64 32 | tr '+/' '-_'        # use this as AGROGAMI_LENDING_PASSPORT_KEY
nano .env
```

- **The access code.** There is one code, and its role is `admin`. Write the code you already chose, in this form:
  `AGROGAMI_DEMO_TOKENS={"YOUR-ADMIN-CODE":"admin"}`. Do not add the older viewer or reviewer codes. The code opens every
  page, so use at least 20 letters and digits, and no `$`.
- PostgreSQL keeps the password it first starts with, so do not change it later.
- If you replace the passport key later, passports made before that show "changed".
- `AGROGAMI_CHAT_API_KEY` is a Google Gemini API key for the officer chat. Without it, the chat shows matching records and
  says that there is no AI answer. `AGROGAMI_CHAT_PROVIDER` and `AGROGAMI_CHAT_MODEL` can stay empty.
- `AGROGAMI_CHANNELS_TELEGRAM_TOKEN` is for the Telegram bot in step 10. Leave a setting empty to keep its part off.

## 6. Start and check, before any visitor arrives

**VM:**

```bash
docker compose build
docker compose up -d
docker compose logs setup       # "Imported the synthetic demo into postgresql"
docker compose ps               # postgres, api, prism, web and worker: "healthy" after a minute or two
curl http://127.0.0.1:8000/ready
```

`/ready` must contain `"risk":true`. If it says `false`, the risk model was not imported and scores are withheld.

Without the code, the server must refuse. This must print 401:

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/api/v1/operations/status
```

Look at the site from the **PC**, on ports that do not clash with the test site:

```powershell
ssh -L 3300:127.0.0.1:3000 azureuser@VM-ADDRESS
```

Open http://127.0.0.1:3300 while that window is open. Sign in on `/system` and `/lender` with the admin code. The lender
desk shows no open case until a record is shared on `/share`.

Check that each part starts again by itself. This crashes the API on purpose:

```bash
docker compose exec -u root api sh -c 'kill -INT 1'
sleep 60; docker compose ps     # api is healthy again
```

Then `sudo reboot`, wait two minutes, log in, and run `cd agrogami-ai && docker compose ps`. All five must be healthy.

## 7. Move visitors from the PC to the VM

The PC and the VM must never run the tunnel together. Cloudflare would send some visitors to each, and they would see two
different sites.

**PC:** find the tunnel ID (the name of the `.json` file) and copy that file:

```powershell
dir $env:USERPROFILE\.cloudflared\*.json
scp $env:USERPROFILE\.cloudflared\TUNNEL-ID.json azureuser@VM-ADDRESS:agrogami-ai/private_data/cloudflared/
```

This file can run your tunnel. Treat it like a password.

**VM:** (65532 is the user inside the Cloudflare container)

```bash
sed 's/<TUNNEL-ID>/TUNNEL-ID/' deploy/cloudflared.example.yml > private_data/cloudflared/config.yml
sudo chown -R 65532:65532 private_data/cloudflared
sudo chmod 700 private_data/cloudflared && sudo sh -c 'chmod 600 private_data/cloudflared/*'
```

**PC: stop its connector.** Close the cloudflared window, or:

```powershell
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process
Get-Process cloudflared -ErrorAction SilentlyContinue      # must print nothing
Get-Service cloudflared -ErrorAction SilentlyContinue      # must print nothing
```

If the last line does print a service, it would start again with Windows. In PowerShell as administrator:
`Stop-Service cloudflared; Set-Service cloudflared -StartupType Disabled`

From now on, do not use `-WithTunnel` with `run.ps1` or `run_public.ps1` on the PC, except for the rollback.

**VM: start the new connector.** The site is offline between these two steps.

```bash
docker compose --profile tunnel up -d
docker compose logs cloudflared     # "Registered tunnel connection"
```

**Check:** on the PC, `cloudflared tunnel info agrogami` must list one connector. Then open these, preferably on a phone
using mobile data:

- https://agrogami.jmmn.tech/ shows the new web app
- https://agrogami.jmmn.tech/system asks for the access code, then shows the details
- https://agrogami.jmmn.tech/api/docs and https://agrogami.jmmn.tech/docs
- https://agrogami.jmmn.tech/health and https://agrogami.jmmn.tech/ready

## 8. Run the load test

**VM:**

```bash
docker compose exec -T api python deploy/load_test.py --json > deploy/results/load-test.json
```

It takes 30 seconds, uses the code in `.env`, and stays inside the VM. It changes no evidence, but each read is added to
the access log. `/system` then shows the real result. Before this it says
"not run".

## 9. Real records of the consenting co-owner (optional)

This page is off until you do this. Only the masked file goes to the VM, never the ledger, the messages or the PDFs.

**PC:** make the file. LEDGER.db is the local ledger that holds the real records. If the program cannot find the original
messages beside it, add `--private-dir` with the folder that contains `objects`.

```powershell
.\.venv\Scripts\python.exe -m scripts.mask_real_records LEDGER.db private_data\published\real-records.json --consent-confirmed
Select-String -Path private_data\published\real-records.json -Pattern '01\d{9}', 'CO-OWNER-NAME'
```

The second command must print **nothing**. Then look at the page on the PC before anyone else can: start the API with
`$env:AGROGAMI_TRUST_REAL_RECORDS_PATH = 'private_data\published\real-records.json'` set in the same window, open
`/real-records` and sign in with the admin code. Ask the co-owner to look too. Only then:

```powershell
scp private_data\published\real-records.json azureuser@VM-ADDRESS:agrogami-ai/private_data/published/
```

**VM:** in `.env`, set `AGROGAMI_TRUST_REAL_RECORDS_PATH=/app/published/real-records.json`, then:

```bash
chmod a+r private_data/published/real-records.json
docker compose up -d api
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/api/v1/trust/real-records     # must print 401
```

**To take the records down:** empty that line in `.env`, run `docker compose up -d api`, and delete the file.

## 10. The Telegram bot (optional)

Put the token from Telegram's @BotFather in `.env` as `AGROGAMI_CHANNELS_TELEGRAM_TOKEN`. Run one copy only. **VM:**

```bash
docker compose --profile telegram up -d
docker compose logs telegram     # "The Telegram bot is running"
```

To stop it: `docker compose --profile telegram stop telegram`. It has not been tried with the real Telegram yet.

## Rollback A: send visitors back to the PC

Use this if the new site is broken. Nothing on the VM is deleted.

1. **VM:** `docker compose --profile tunnel stop cloudflared`
2. **PC:** first make sure nothing else uses ports 8000 and 8501. The tunnel publishes whatever is on them, and the local
   test site needs no login. Then: `.\scripts\run.ps1 -Mode public -WithTunnel`
3. Open https://agrogami.jmmn.tech. The old Streamlit site is back. It uses the codes in `private_data\deploy\deploy.env`
   on the PC, not the admin code on the VM.

The PC still has its own tunnel settings, so there is nothing to change in Cloudflare. Records added on the VM stay there.
To return to the VM, stop the PC connector as in step 7, then run `docker compose --profile tunnel up -d` on the VM.

## Update, and rollback B: go back to the previous version

**PC:** pack and copy the code again, with the three PC commands in step 3.

**VM:** back up, keep the working version, then replace the code. `.env` and `private_data` are not touched.

```bash
docker compose exec -T postgres pg_dump -U agrogami -Fc agrogami > ~/agrogami-$(date +%F-%H%M).dump
docker run --rm -v agrogami_evidence:/from:ro -v ~:/to postgres:18.7 tar czf /to/agrogami-files.tgz -C /from .
docker tag agrogami-app:latest agrogami-app:previous
docker tag agrogami-web:latest agrogami-web:previous
rm -rf src docs data frontend
tar -xzf ~/agrogami-code.tgz -C .
docker compose --profile tunnel build
docker compose --profile tunnel up -d
```

If the new version is broken, go back:

```bash
AGROGAMI_IMAGE_TAG=previous docker compose --profile tunnel up -d --no-build
```

Only if the data itself is damaged, restore the backup. This replaces everything saved since:

```bash
docker compose stop api worker
docker compose exec -T postgres pg_restore -U agrogami -d agrogami --clean --if-exists < ~/BACKUP-FILE.dump
docker compose start api worker
```

## When something goes wrong

| You see | Do this |
|---|---|
| A part is not healthy | `docker compose logs --tail 50 NAME` |
| A part is "unhealthy" but still running | Docker restarts crashes, not hangs: `docker compose restart NAME` |
| Cloudflare error 1033 or 530 | The connector is off: `docker compose --profile tunnel up -d` |
| Cloudflare error 502 | The tunnel works but the web app or API does not: `docker compose ps` |
| "Too many wrong codes" at sign-in | Wait 15 minutes, or run `docker compose restart api` |
| `setup` says FAIL | Read its message. Nothing was imported, so fix it and run `docker compose up -d` again |

`docker compose down` keeps the data. `docker compose down -v` **deletes the database**. Use `-v` only to import a new demo
folder, after a backup.

Prism starts with the rest, where only the API can reach it. The officer chat needs it: if the chat says that the records
could not be read, look at `docker compose logs prism`.
