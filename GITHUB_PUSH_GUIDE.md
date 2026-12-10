# GitHub update — exact steps (founder pushes; the Team Lead never pushes)

**What goes to GitHub:** only the **v1_8** code (TaxDesk 5.5.0). Each delivered zip v1_3 … v1_8 was a cumulative snapshot, and a file-by-file comparison found **nothing in v1_3 … v1_7 that v1_8 lacks**. So you do NOT push six zips; you push one clean tree:

- `taxdesk/` — v1_8 exactly as delivered (740 files, byte-identical to the zip),
- `legacy/` — the 11 `statutory_review` files that only the old repository had, plus a short README,
- `rulepacks/`, `contrib/`, `team/` — the places where the developers' accepted work and the team summary live; the first accepted developer work is already in: `rulepacks/_contracts/ICI_0_1/` (the Income Components Interface 0.1.0 by DEV-04),
- the new root documents: `README.md`, `HANDOFF.md`, `GITHUB_PUSH_GUIDE.md`, `INTEGRATION_LOG.md`, `MASTER_MANIFEST.json`, `.gitattributes`, `.gitignore`.

The old flat 3.0.0 files stay in git history (nothing is lost; `git log` still shows them).

**This repository is public.** It holds synthetic data only. Never add real client data, passwords, tokens or keys.

You need: Git installed (Windows: "Git for Windows", which includes **Git Bash**), and a way to log in to GitHub for the push (easiest: install GitHub CLI and run `gh auth login`; or use a Personal Access Token with *Contents: read and write* for `kunalkushwah9999/tax` when Git asks for a password).

## Method A — bundle (recommended: one command, keeps history)

You downloaded **`taxdesk_github_update_r1.bundle`** from the chat. Put it in your Downloads folder.

**Git Bash / macOS / Linux terminal**

```sh
cd ~/Documents                      # any folder where you keep projects
git clone https://github.com/kunalkushwah9999/tax.git
cd tax
git bundle verify ~/Downloads/taxdesk_github_update_r1.bundle
git pull --ff-only ~/Downloads/taxdesk_github_update_r1.bundle main
git log --oneline -6
git status
git push origin main
```

**Windows PowerShell** (same, with Windows paths)

```powershell
cd $HOME\Documents
git clone https://github.com/kunalkushwah9999/tax.git
cd tax
git bundle verify "$HOME\Downloads\taxdesk_github_update_r1.bundle"
git pull --ff-only "$HOME\Downloads\taxdesk_github_update_r1.bundle" main
git log --oneline -6
git status
git push origin main
```

If you already applied an earlier bundle (last commit `ed08301`), skip the `git clone` and run the `git bundle verify`, `git pull --ff-only` and `git push` lines inside your existing `tax` folder; the result is the same.

What you should see:

- `git bundle verify` prints a line ending in "is okay" and says the bundle requires commit `c596276…` (which is what your fresh clone has).
- `git pull` lists the new folders (`taxdesk/`, `legacy/`, `team/` …) and ends without conflicts.
- `git log --oneline -6` shows **five new commits** authored "Claude (team lead)" on top of `c596276`. The newest one starts with the commit id that the Team Lead gave you in the chat — compare the first 7 characters.
- `git status` says "Your branch is ahead of 'origin/main' by 5 commits" and "nothing to commit, working tree clean".
- `git push` ends with `main -> main`. Then open https://github.com/kunalkushwah9999/tax and check that `taxdesk`, `legacy`, `team` and `README.md` are there.

## Method B — if Method A fails (replace the tree with one new commit)

Use the zip **`TAXDESK_MASTER_20261210_r1.zip`** (the Team Lead keeps it on Drive and gives it to you only if Method A fails). Unzip it somewhere, then:

```sh
git clone https://github.com/kunalkushwah9999/tax.git
cd tax
git rm -r -q .                                   # empties the working tree; keeps .git
cp -a /PATH/TO/UNZIPPED/TAXDESK_MASTER_20261210_r1/. .      # Windows: copy the folder's contents, including the hidden .gitattributes
git config user.name "Your Name"; git config user.email "you@example.com"
git add -A -f                       # -f is REQUIRED: the sealed package has a folder with its own .gitignore that would otherwise drop 8 files
git ls-files | wc -l                # must print 816 for this round; if it prints 808 you forgot -f
git commit -m "TaxDesk 5.5.0 baseline, legacy reference, team documents"
git push origin main
```

(In PowerShell use `(git ls-files | Measure-Object).Count` instead of `git ls-files | wc -l`.) For a stronger check, `git write-tree` (run after `git add -A -f`, before the commit) prints a tree id; the Team Lead gives you the expected one in the chat.

## Typical problems

| Message | Meaning / fix |
|---|---|
| `fatal: not a git repository` | you are not inside the `tax` folder: `cd tax` |
| `Authentication failed` / `403` | log in: `gh auth login`, or use a Personal Access Token as the password (the token needs write access to this repo) |
| `bundle requires these refs` / `not possible to fast-forward` | your clone is not at the commit the bundle expects (origin/main moved). Do not force anything: tell the Team Lead the output of `git log --oneline -3` and `git status` |
| `Updates were rejected` on push | someone pushed first: run `git pull --rebase origin main`, then push again; tell the Team Lead if conflicts appear |
| Windows changes line endings | not an issue here: the repo's `.gitattributes` keeps every byte as committed (`* -text`) |
| The file count in Method B is wrong | you forgot `-f`, or the copy missed the hidden files: run `git add -A -f` again and recount |

Never use `git push --force`. After a successful push tell the Team Lead ("pushed"), so the next master zip is built on top of what GitHub has.

## Later rounds

After each review round the Team Lead prepares `TAXDESK_MASTER_<date>_r<N>.zip` and a new bundle with the same instructions (`git pull --ff-only <new bundle> main`, then `git push origin main`).
