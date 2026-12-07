# Start TaxDesk 5.5.0

Synthetic preparation only. Paid production launch is unfinished; independent
statutory approvals remain 0/30 golden cases and 0/12 ITR-form reviewer cases.
Read STARTUP_RELEASE_V5_5_0.md (what is new, what is verified, what is pending),
startup_app/CAPACITY_BASELINE.md (what one small machine can and cannot carry) and
TAXDESK_FINAL_HANDOFF.md before deployment. Behind a reverse proxy, use the shipped
Nginx templates: they set `X-Real-IP`, which the server needs (since 5.3.1) to tell visitors apart.
5.4.0 limits anonymous sessions (500) and signed-in sessions (1,000) separately, so a flood of page views cannot lock out new visitors.
5.5.0 keeps the request counters in four separate tables that forget the oldest identity instead of refusing newcomers, so a flood of
addresses can no longer lock out new sign-ins, and the server writes a numbers-only availability line to its log (see startup_app/README.md).

Install Java 17+ and Python 3.10+. From this extracted directory:

```sh
python3 manage.py doctor
python3 manage.py start
```

Open http://127.0.0.1:8788 and create a sample customer account. On Windows use
`python` if that is the installed command. No ChatGPT subscription or paid AI API
is required to run the downloaded application. Do not enter real documents/PAN.

See STARTUP_RELEASE_V5_5_0.md (current), STARTUP_RELEASE_V5_4_0.md, STARTUP_RELEASE_V5_3.md, STARTUP_RELEASE_V5_2.md and STARTUP_RELEASE_V5_1.md for tested changes and remaining work;
startup_app/ACCOUNT_PRIVACY.md for customer deletion; release/README.md for the
installable web layer, Android source and cloud configuration. No signed Android
binary or actual cloud/Play publication is supplied. Original golden expected
outputs stay blank; internal tests are not independent tax approval.


## Release commands outside ChatGPT

See `RELEASE_OPERATIONS.md`. New `release/verify_site.py` checks the deployed
HTTPS public contract without real customer/payment/filing actions;
`release/android_build.py` checks SDK/Gradle prerequisites and runs an unsigned
lint/bundle build on the owner's machine. The tools passed 13 local TLS/Java/CLI
contract groups. No actual public deployment, SDK build, signing or external
approval was executed. Release-tool evidence in this paragraph describes 5.1.0; see STARTUP_RELEASE_V5_5_0.md for the 5.5.0 re-run. Approvals stay 0/30.
The downloaded application/tools do not require a ChatGPT subscription to run.
