# CETECH PIM

One place for what CETECH knows about its products: words, pictures, sizes, specifications and translations, checked by a second person and then given, exactly as approved, to every shop. A Frappe app that stands beside ERPNext.

It is one of three repositories. **Everything the project knows is found from the [project knowledge index](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/PROJECT_KNOWLEDGE_INDEX.md).**

**This repository is public.** No addresses, keys, names of staff or business figures.

## What it does

| Part | In short |
|---|---|
| Simple pages | A home page that shows each person what waits for them, and one page for each product (D36) |
| Start from photos | Photos of the goods, read by AI into suggestions a person accepts or refuses. Voice notes too (D37, D47, D48) |
| Start from stock Items | Draft products from Items ERPNext already has (D39), or from a sheet |
| Families and attributes | Which questions a kind of product must answer, with units and choices |
| Pictures and media | Roles, a set for each shop, pictures for each colour, drawings from measured sizes, white backgrounds (D41 to D46), pictures refined by AI beside their photo (D78, off to start with) |
| Words for each shop and place | Languages, and other words and search phrases for one shop, country or city (D37, D74) |
| Review | Someone else must approve. Then the content is sealed as a copy that never changes |
| Places of sale | Where a product may be sold: we say yes, a shop can only say no (D33) |
| The ERPNext Item | Can be made by the PIM: identity only, never stock or cost (D14, D35) |
| Lowest prices | A module of its own: works out each price from the landed cost, the markup and the tax, and asks for an approval below the lowest price (D34, D71) |

Everything that reaches outside, spends money or changes ERPNext's behaviour starts switched off. [All switches](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/reference/SWITCHES.md).

## What it never does

It names no shop and sends nothing to one: that is the [Commerce Bridge](https://github.com/WB-DevWorld/cetech_commerce_bridge). It writes no stock, cost or ledger record: that is ERPNext. Tests hold both rules.

## Status

The version is in [`cetech_pim/__init__.py`](cetech_pim/__init__.py) and what each one changed is in the [changelog](CHANGELOG.md). Which version runs on staging and production is in the [release manifests](https://github.com/WB-DevWorld/CETECH-ERPNext/tree/main/release/manifests).

## Requirements

Frappe 16.60.2, ERPNext 16.60.0, Python 3.14, Node 24, MariaDB 11.8 and Redis 8.6: the versions CI tests ([`ci.yml`](.github/workflows/ci.yml)). No Python or JavaScript package beyond what Frappe brings. HRMS is not needed.

## Local development setup

The quickest is the [laptop stack in Docker](dev/laptop/README.md). Without Docker, in a folder of your own:

```bash
bench init --frappe-branch v16.60.2 frappe-bench
cd frappe-bench
bench get-app erpnext --branch v16.60.0
bench get-app https://github.com/WB-DevWorld/cetech_pim --branch main
bench new-site cetech.localhost
bench --site cetech.localhost install-app erpnext
bench --site cetech.localhost install-app cetech_pim
bench --site cetech.localhost set-config developer_mode 1
bench --site cetech.localhost set-config allow_tests true
```

ERPNext must be installed first; the PIM refuses otherwise. On installation it adds its roles, read-only rights for them on a few ERPNext records, and indexes ([what exactly](docs/HOW_IT_WORKS.md#what-installing-makes)).

## Testing

```bash
bench --site cetech.localhost run-tests --app cetech_pim
node --test cetech_pim/tests/js/*.js
ruff check . && ruff format --check .
python3 scripts/check_public_safe.py
```

Look at each new screen as an Editor, a Reviewer and a Manager, on a phone size.

## Documents

| Document | Answers |
|---|---|
| [AGENTS.md](AGENTS.md) | The rules, for people and agents |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Product decisions, D1 and up, and the standing rules |
| [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) | Every part in detail: records, readiness, approval, sealed copies, rights |
| [docs/PILOT_STAFF_GUIDE.md](docs/PILOT_STAFF_GUIDE.md) | What staff are told |
| [docs/WORDING.md](docs/WORDING.md) | How we write on screen |
| [docs/DELIVERY.md](docs/DELIVERY.md) | How a change reaches staging and production |
| [docs/quality/](docs/quality/STANDARD.md) | The standard, the [gate](docs/quality/QUALITY-GATE.md) and the [audit](docs/quality/EXPERIENCE-AUDIT.md) |
| [docs/FORM_GUIDANCE_UX_2026-11-02.md](docs/FORM_GUIDANCE_UX_2026-11-02.md) | The first review of the forms (history) |
| [docs/history/](docs/history) | Old logs, kept as they were |
| [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) | How to take part; how to report a weakness |

## License

MIT. See [`license.txt`](license.txt).
