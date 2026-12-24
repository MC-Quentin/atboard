# Atboard

Atboard is a self-hosted dashboard for putting coding agents (Claude Code, Codex, Vibe, Antigravity) to work
on a git repository.

Its rule: **one task = one conversation = one worktree = one branch**, and a pull request only when the work calls for one. You write an instruction on a web page;
Atboard opens a worktree of your repository and starts the agent of the account you picked: Claude, ChatGPT,
Mistral or Gemini. You follow the
conversation from your phone or your computer, answer the agent's questions, look at its pull request and its CI,
and you are the one who merges.

It is free software (MIT licence), written in Python with the standard library only.

**The interface and the documentation are in French.** This page is a summary; the reference is
[README.md](README.md).

## Status

This is version 0.1, published early.

- The test suite passes: more than 700 tests, `python3 -m unittest discover -s tests -t .`, one to two minutes.
- The page service has been run for real on a trial installation: page served, password login, data, logout.
- A task has been carried out for real by Claude Code and by Codex. **Vibe (Mistral) and Antigravity (Gemini) have only been
  tried against fake programs**, written from their documentation.
- The installer (`install.sh`: systemd, nginx) has only been run **in dry-run mode** and by the tests. The first
  real installation is still to be done: expect defects, and please report them.

Atboard was extracted from an internal tool in daily use by its first user.

## How it works, honestly

Atboard is not an agent. It starts the **official** program of each connector in a hidden terminal (tmux), with the
account **you** logged in yourself, and talks to GitHub through `gh`. Claude Code is driven through its terminal and its
logs; Codex, Vibe and Antigravity are run one message at a time, in their headless mode.

This first version drives Claude Code **through its terminal**, so it is tied to specific versions, listed in
`installation/COMPATIBILITE` (Claude Code 2.1.353, Codex CLI 0.177.4, tmux 3.3a, git 2.39, gh 2.108). The installer
warns when your versions differ and blocks nothing. **A Claude Code update can break Atboard.** The planned next
step goes through Claude Code's documented interface instead.

## Accounts and terms of use

Atboard is not a product of Anthropic, OpenAI, Mistral AI or Google, and is not affiliated with any of them.

- **It reads, stores and transmits no credential of your accounts** (Claude, ChatGPT, Mistral, Gemini, GitHub). You log
  in yourself, in the official programs: `claude` then `/login`; `codex login`; `vibe --setup`; `agy login`; `gh auth login`. The only secret it
  reads is optional: the Discord bot token, if you put one on the machine yourself.
- **One installation serves one person and their own accounts.** Do not lend your subscription: anyone else who
  wants to use Atboard installs their own instance, with their own accounts.
- **You remain bound by the terms of your subscription.** For Claude Code, Anthropic states them on this page.
  Read it before installing: <https://code.claude.com/docs/en/legal-and-compliance>

## Security

This page starts agents that **run code on your machine**.

- **Never open it to the whole Internet.** nginx only serves it to the networks listed in `[page] reseaux`. The
  default is the address ranges of a private network (Tailscale's) and the machine itself. A private network is
  recommended.
- **Data and actions require a session**: a password chosen on the machine with `atboard acces` (only its hash is
  kept), or your project's own session (`[acces] mode = "delegue"`).
- **The service checks every action**: its origin, its session, and that it comes from the owner. Reading data
  requires a session too.
- **Prefer a dedicated machine. Version 0.1 runs as root**, agents included: an agent can read and change anything
  on the machine, and act on GitHub with the account you logged in through `gh`.
- **Readable without a session**, from the allowed networks only: the page itself, its display settings
  (`js/installation.js`: project name, account names and their subscription labels, what is plugged in), and what
  is running on the machine (`/traitements.json`: task names and titles, memory, processor and memory load over the last
  24 hours; agent sessions of other projects on the same machine appear there by name). Apart from that, a page never
  lists or links to a project that has its own address.

Report a vulnerability privately: [SECURITY.md](SECURITY.md).

## Requirements

- A **Linux machine with systemd**, where you are root.
- **Python 3.11** or later at `/usr/bin/python3`; no Python package to install.
- **git**, **tmux**, the **GitHub CLI** (`gh`) and **nginx**.
- **Claude Code**, and a Claude subscription you log in to yourself. Optionally the **Codex CLI** (ChatGPT), **Vibe**
  (Mistral) and **Antigravity** (Gemini), as many accounts of each as you own.
- **Your project**: a repository hosted on GitHub, cloned on the machine, whose main branch is called `main`.
- **A domain name**. The page is always served at `https://dev.<domain>`: its DNS record and its TLS certificate
  are yours to provide, and the certificate must exist before you install with `--nginx`.

## Install

Everything runs as root in 0.1, so work in a root shell (`sudo -i`). First log in to the programs yourself:
`claude` then `/login`, and `gh auth login` (the installer stops if `gh` is not logged in). Then, five commands:

```bash
git clone <this repository's address> atboard && cd atboard
mkdir -p /etc/atboard && cp installation/reglages.exemple.toml /etc/atboard/my-project.toml
./install.sh --config /etc/atboard/my-project.toml --nginx --a-blanc    # dry run: changes nothing
./install.sh --config /etc/atboard/my-project.toml --nginx
atboard acces                                                          # choose the page password
```

Between the second and the third, edit the settings file: only the beginning has to be filled in (`[projet]`: `nom`,
`depot`, `domaine`). Then open `https://dev.<domain>` from a device on one of your allowed networks.

## Limits of 0.1

Linux with systemd and nginx only; everything runs as root; GitHub only, with a main branch called `main`; Claude
Code is driven through its terminal; Vibe and Antigravity have never been run for real; the interface is in French; there is no generic preview of
a commit and no generic screenshots yet (a module written for your project provides them).

Planned, with no date: a driver through Claude Code's documented interface, a generic
preview and screenshots, running without root.

## Where to read next

All in French:

- [README.md](README.md): the full presentation, the installation step by step, the map of the code;
- [MODE_EMPLOI.md](MODE_EMPLOI.md): daily use, gesture by gesture;
- [docs/reglages.md](docs/reglages.md): every setting;
- [docs/modules.md](docs/modules.md): writing a module for your project;
- [docs/fonctionnement.md](docs/fonctionnement.md): what runs, what is written, what is read from Claude Code.

## Licence

MIT: see [LICENSE](LICENSE).
