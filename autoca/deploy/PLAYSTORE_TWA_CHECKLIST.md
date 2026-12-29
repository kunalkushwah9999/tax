# ReduceTaxPe — Oracle Cloud, Google Search & Play Store (TWA) Owner Playbook

> **Status:** `DRAFT_NOT_LAUNCHED` / `GATE_CLOSED`. Do **NOT** flip `LAUNCH_ENABLED=true`, `LIVE_FILING_ENABLED=true`, or `noindex` until external blockers (`H-1`–`H-7`, `H-15` IP check) are cleared.

## 1. Oracle Cloud (OCI) Production Deployment (2–4 days)

1. Provision OCI VM (Ubuntu 24.04 ARM Ampere or x86), attach Firewall/Security List allowing **only** `80/tcp`, `443/tcp`, and restricted SSH `22/tcp`. Keep `8795` / `8796` loopback-only.
2. Copy template and fill real credentials (never commit to Git):
   ```bash
   sudo mkdir -p /etc/autoca
   sudo cp autoca/deploy/.env.example /etc/autoca/autoca.env
   sudo chmod 0600 /etc/autoca/autoca.env
   ```
3. Run the fail-closed env preflight before starting:
   ```bash
   python3 -I -B autoca/deploy/env_check.py /etc/autoca/autoca.env
   ```
4. Generate PWA PNG icons during build (not stored as binaries in Git):
   ```bash
   python3 -I -B autoca/deploy/generate_pwa_icons.py --out-dir autoca/web
   ```
5. Start the hardened non-root container using the zero-edit prod overlay (or run `./autoca/deploy/oci_preflight_and_boot.sh /etc/autoca/autoca.env` which runs steps 3–5 + smoke checks automatically):
   ```bash
   AUTOCA_ENV_FILE=/etc/autoca/autoca.env docker compose -f autoca/deploy/docker-compose.yml -f autoca/deploy/docker-compose.prod.yml up -d --build
   ```
6. Install Nginx TLS terminator using `autoca/deploy/nginx.conf.example` (Let's Encrypt cert + HSTS + `proxy_set_header Host` matching `AUTOCA_ALLOWED_HOSTS`).
7. Configure automated daily encrypted backups (`autoca/deploy/backup.sh`) + monthly restore drill (`autoca/deploy/restore.sh`).
8. Run target-VM load benchmark (`ops/loadtest/load_runner.py`) to replace `NOT_REPRESENTATIVE` sandbox timings.

## 2. Google Search / SEO Activation (Only After Launch Gates Pass)

1. In `autoca/web/index.html`, change `<meta name="robots" content="noindex, nofollow">` → `index, follow`.
2. Replace `https://tax.example.invalid` in `autoca/web/robots.txt` and `autoca/web/sitemap.xml` with your real HTTPS domain.
3. Verify domain ownership in **Google Search Console** (DNS TXT record) and submit `https://<your-domain>/sitemap.xml`.
4. Confirm `/api/`, `/metrics`, `/ready`, `/vault`, `/firm`, and `/admin` stay blocked in `robots.txt`.

## 3. Google Play Store Release via Trusted Web Activity (TWA)

> Note: Google Play API level requirements (e.g., Target SDK 36) apply at upload time; build with the latest Bubblewrap / Android SDK available on your release machine.

1. Generate icons (`generate_pwa_icons.py`) and verify HTTPS `/manifest.webmanifest` + `/sw.js` in Chrome Lighthouse.
2. Fill `autoca/web/.well-known/assetlinks.json.template`, publish at `https://<your-domain>/.well-known/assetlinks.json` (served as `application/json`), replacing package name and **Google Play App Signing** SHA-256 fingerprint.
3. Wrap with `@bubblewrap/cli` (`bubblewrap init --manifest https://<your-domain>/manifest.webmanifest && bubblewrap build`) → upload signed `.aab` to **Play Console Internal Testing → Closed Testing → Production**.
4. **Data Safety Form (honest mapping):** zero third-party ad/analytics SDKs, zero browser-storage PII, encrypted-at-rest PAN/vault (once KMS configured), user export & account erasure available in-app (`DPDP Export` / `Erase Account`).
5. **Financial/Tax App Disclaimer:** clearly state draft preparation status until CBDT ERI (`CMP-18`) and practicing CA sign-off (`CMP-17`) are genuinely active.
