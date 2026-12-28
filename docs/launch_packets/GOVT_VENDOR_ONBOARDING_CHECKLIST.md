# External Government & Vendor Onboarding Checklist (`H-2` / `CMP-18` / `CMP-22` / `CMP-23`)

> Fill real credentials ONLY into `/etc/autoca/autoca.env` (`chmod 0600`) on the OCI VM — **never commit them to Git**.

| Order | Provider / Portal | Env Vars to Fill | Flag to Flip (ONLY after sandbox+live verify) |
| --- | --- | --- | --- |
| 1 | **OCI Vault / AWS KMS / GCP KMS** | `KMS_PROVIDER`, `KMS_KEY_URI`, `AUTOCA_KEK_HEX` | `CLOUD_KMS_ENABLED=true` |
| 2 | **SMTP Provider (SES / Postmark / etc.)** | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | `SMTP_ENABLED=true` |
| 3 | **Razorpay / Payment Gateway KYC** | `PG_PROVIDER`, `PG_KEY_ID`, `PG_KEY_SECRET`, `PG_WEBHOOK_SECRET` | `LIVE_PAYMENTS_ENABLED=true` |
| 4 | **Meta WhatsApp Business (WABA)** | `WABA_PHONE_NUMBER_ID`, `WABA_TOKEN`, `WABA_TEMPLATE_LANG` | `WHATSAPP_ENABLED=true` |
| 5 | **Host Tesseract OCR (`FUTURE-09`)** | Install `tesseract-ocr` + run scanned PDF accuracy suite | N/A |
| 6 | **CBDT ERI Registration & `Schema.zip`** | `CBDT_ERI_LICENSE_ID`, `CBDT_ERI_API_BASE_URL`, `CBDT_ERI_CERT_PATH` | `LIVE_FILING_ENABLED=true` |
| 7 | **GSTN / GSP Sandbox & Prod** | `GSP_PROVIDER`, `GSP_CLIENT_ID`, `GSP_CLIENT_SECRET`, `GSP_BASE_URL` | `LIVE_GST_FILING_ENABLED=true` |
| 8 | **TRACES / Protean FVU** | `TRACES_TAN`, `TRACES_USER`, `TRACES_API_KEY` | `LIVE_TDS_FILING_ENABLED=true` |

## Verify After Adding Credentials
```bash
python3 -I -B autoca/deploy/external_launch_readiness.py /etc/autoca/autoca.env
./autoca/deploy/oci_preflight_and_boot.sh /etc/autoca/autoca.env
```
