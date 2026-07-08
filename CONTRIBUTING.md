# Contributing to NaukriSaathi

Thanks for your interest! NaukriSaathi is now **AGPL v3** — pull requests
are welcome.

## License

NaukriSaathi is licensed under the **GNU Affero General Public License v3**.

By submitting a pull request, you agree that your contributions will be
licensed under the same AGPL v3 license. If you're contributing on behalf
of an employer, make sure they're okay with this too.

Commercial licenses are available separately — see [LICENSING.md](LICENSING.md).

## What's welcome

- **Bug fixes** — logic errors, broken flows, typos
- **Taxonomy additions** — missing skill terms, regional variants,
  new languages. See the [demo taxonomy](naukrisaathi/intelligence/skills_taxonomy.py)
  for the format. The full taxonomy is a separate data asset; contributions
  to the demo taxonomy help everyone.
- **Message templates** — better phrasing, new languages
- **Documentation** — corrections, clarifications, translations
- **Tests** — we need more coverage
- **Performance improvements** — especially in the matching engine,
  LLM prompt design, and database queries

## What needs discussion first

- New dependencies (open an issue to discuss before PR)
- Architectural changes (state machine, data model, API design)
- New integrations (WhatsApp providers, payment gateways, LLM providers)

## What's not accepted

- AI/ML training on the codebase — the AGPL does not permit this, and
  no commercial license grants AI training rights unless explicitly stated

## How to contribute

1. Fork the repo
2. Create a feature branch (`git checkout -b fix/descriptive-name`)
3. Commit your changes
4. Push and open a pull request
5. In the PR description, explain what the change does and why

Small PRs are preferred — one fix or feature per PR.

## Code style

- Follow the existing patterns in the codebase
- No comments unless the logic genuinely requires explanation
- Type hints where reasonably possible
- Use the existing logging patterns (no print statements)

## Contact

- Email: **privexchat@gmail.com**
- GitHub: [github.com/Privex-chat](https://github.com/Privex-chat)
- LinkedIn: [linkedin.com/in/sonixaep](https://www.linkedin.com/in/sonixaep/)
